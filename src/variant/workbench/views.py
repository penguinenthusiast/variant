"""What the API sends the React app: one Pydantic model per screen (Plan 07, D4).

The live reading of the intake also lives here: it asks the normalizer and the matcher, so every
hint the page shows is the same verdict the brief would reach.
"""

import re
from typing import Literal

from pydantic import BaseModel

from variant.brief.model import Brief
from variant.cases import CaseFile
from variant.labels import MatchClass, Status
from variant.match.matcher import Matcher
from variant.normalize.case import V1_GENES, Stop, normalize_alteration, normalize_cancer
from variant.normalize.hgvs import HgvsError, parse
from variant.snapshot.records import DiseaseContext
from variant.workbench.explain import AMINO, EvidenceMap, Explanation

_PROTEIN = re.compile(
    r"(?:p\.)?\(?((?:[A-Z][a-z]{2}|[A-Z])\d{1,4}(?:[A-Z][a-z]{2}|[A-Z]))\)?(?![a-z0-9])"
)


class Residue(BaseModel):
    n: int
    aa: str
    at: bool


class CancerReading(BaseModel):
    kind: Literal["same", "broad", "other", "unrecognised", "unknown"]
    level: int  # 0 any cancer, 1 lung, 2 NSCLC, 3 an NSCLC subtype; -1 not placed
    disease: str | None
    message: str


class Reading(BaseModel):
    status: Literal["ok", "agent", "mismatch", "unread", "unsupported", "scope", "empty"]
    message: str
    gene: str
    canonical: str | None = None
    containing: list[str] = []
    ref: str | None = None
    pos: int | None = None
    alt: str | None = None
    ref_name: str | None = None
    alt_name: str | None = None
    reference_at_pos: str | None = None
    window: list[Residue] = []
    cancer: CancerReading


class Preview(BaseModel):
    status: str
    message: str | None
    exact: int
    broader: int
    set_aside: int


def _window(matcher: Matcher, gene: str, pos: int, alt: str | None, span: int = 6) -> list[Residue]:
    protein = matcher.proteins.get(gene)
    if protein is None:
        return []
    out = []
    for n in range(pos - span, pos + span + 1):
        try:
            aa = protein.residue(n)
        except (IndexError, KeyError, ValueError):
            continue
        out.append(Residue(n=n, aa=alt if n == pos and alt else aa, at=n == pos))
    return out


def read_cancer(text: str, matcher: Matcher) -> CancerReading:
    if not text.strip():
        return CancerReading(
            kind="unknown",
            level=-1,
            disease=None,
            message="No tumor type. Evidence differs by cancer, so Variant will stop and ask.",
        )
    result = normalize_cancer(text, matcher.cancers)
    if isinstance(result, Stop):
        if result.status is Status.OUTSIDE_SCOPE:
            return CancerReading(
                kind="other",
                level=0,
                disease=None,
                message="Not NSCLC. Variant covers non-small cell lung cancer today, so the brief will say so.",
            )
        return CancerReading(kind="unrecognised", level=-1, disease=None, message=result.message)
    disease, context = result
    level = {
        DiseaseContext.NSCLC_SUBTYPE: 3,
        DiseaseContext.NSCLC: 2,
        DiseaseContext.BROADER: 1,
    }.get(context, 0)
    kind = (
        "same"
        if context in (DiseaseContext.NSCLC, DiseaseContext.NSCLC_SUBTYPE)
        else "broad"
        if level == 1
        else "other"
    )
    message = {
        3: f"{disease} is an NSCLC subtype. Records filed under NSCLC count as the same context.",
        2: "NSCLC itself. Records for its subtypes count as the same context.",
        1: f"{disease} is wider than NSCLC; records there are labelled broader.",
    }.get(level, f"{disease} is not NSCLC.")
    return CancerReading(kind=kind, level=level, disease=disease, message=message)


def read_case(gene: str, text: str, cancer: str, matcher: Matcher) -> Reading:
    """What the intake shows while typing: the normalizer's verdict, laid out as tiles."""
    gene, text = gene.strip().upper(), text.strip()
    c = read_cancer(cancer, matcher)
    if not text:
        return Reading(
            status="empty",
            gene=gene,
            cancer=c,
            message="Type the alteration as the report gives it.",
        )
    if gene not in V1_GENES:
        return Reading(
            status="scope",
            gene=gene,
            cancer=c,
            message=f"{gene} is outside the four genes Variant covers today. The brief will say so rather than guess.",
        )
    result = normalize_alteration(gene, text, matcher.catalog, matcher.proteins)
    if not isinstance(result, Stop):
        ch = result.allele.change
        out = Reading(
            status="ok",
            gene=gene,
            cancer=c,
            canonical=result.canonical,
            containing=list(result.containing),
            message=f"Read as {result.canonical}.",
        )
        if ch is not None and ch.start == ch.end and len(ch.alt) == 1:
            out.ref, out.pos, out.alt = ch.ref_start, ch.start, ch.alt
            out.ref_name, out.alt_name = AMINO.get(ch.ref_start), AMINO.get(ch.alt)
            out.reference_at_pos = ch.ref_start
            out.window = _window(matcher, gene, ch.start, ch.alt)
            out.message = (
                f"{gene} position {ch.start} is {ch.ref_start} on the reference protein, as reported. "
                f"Read as {result.canonical}."
            )
        return out
    found = _PROTEIN.search(text)
    change = None
    if found:
        try:
            change = parse(found.group(1))
        except HgvsError:
            change = None
    if change is not None and change.start == change.end and len(change.alt) == 1:
        protein = matcher.proteins.get(gene)
        problem = protein.check(change) if protein else None
        out = Reading(
            status="mismatch" if problem else "agent",
            gene=gene,
            cancer=c,
            message=result.message,
            ref=change.ref_start,
            pos=change.start,
            alt=change.alt,
            ref_name=AMINO.get(change.ref_start),
            alt_name=AMINO.get(change.alt),
            reference_at_pos=protein.residue(change.start) if protein else None,
            window=_window(matcher, gene, change.start, None if problem else change.alt),
        )
        if not problem:
            out.message = f"The rules stop here ({result.message.split(': ', 1)[-1]}). The agent can read {change.canonical} from it."
        return out
    status = "unsupported" if result.status is Status.NOT_SUPPORTED else "unread"
    return Reading(status=status, gene=gene, cancer=c, message=result.message)


def preview(gene: str, text: str, cancer: str, negatives: list[dict], matcher: Matcher) -> Preview:
    """Lane counts for the case as typed, from a real (rules) match."""
    case = CaseFile.model_validate(
        {
            "schema_version": 1,
            "id": "W000-preview",
            "question": "preview",
            "context": {
                "cancer": cancer.strip() or None,
                "stage": None,
                "specimen": None,
                "prior_therapies": [],
            },
            "alterations": [{"gene": gene.strip().upper(), "reported": text.strip()}],
            "negative_findings": negatives,
        }
    )
    result = matcher.match(case)
    exact = sum(1 for r in result.records if r.outcome == MatchClass.EXACT)
    shown = sum(1 for r in result.records if isinstance(r.outcome, MatchClass))
    return Preview(
        status=result.status.value,
        message=result.message,
        exact=exact,
        broader=shown - exact,
        set_aside=len(result.records) - shown,
    )


def question_fact(brief: Brief, mp: EvidenceMap) -> str | None:
    """A fact from the brief that answers what the question names (D7); never free prose."""
    question = brief.summary.question.upper()
    for lane in mp.lanes:
        for chip in lane.chips:
            if not chip.key.startswith("group:") or lane.key != "set_aside":
                continue
            profile = chip.key.split(":", 1)[1]
            short = profile.split(" ", 1)[-1].upper()
            if len(short) > 2 and short in question:
                ex = mp.explanations[chip.key]
                return f"All {chip.count} {profile} records are set aside ({ex.verdict.lower()}). {ex.why.split('.')[0]}."
    return None


class ReviewEvent(BaseModel):
    at: str
    action: str
    actor: str
    note: str | None


class BriefView(BaseModel):
    run_id: int
    case_id: str
    system: str
    review_state: str
    brief: Brief
    evidence_map: EvidenceMap | None
    question_fact: str | None
    audit: list[ReviewEvent]
    trace: list[dict] | None


class RunRow(BaseModel):
    run_id: int
    case_id: str
    title: str
    status: str
    system: str
    review_state: str
    created: str
    cost_usd: float


class Meta(BaseModel):
    snapshot: str
    agent: bool
    model: str
    pending: int


class SceneChip(BaseModel):
    eid: int
    label: str


class Scene(BaseModel):
    typed: str
    canonical: str
    window: list[Residue]
    counts: dict[str, int]
    exact: list[SceneChip]
    conflict: list[SceneChip]
    spotlight: SceneChip | None
    spotlight_explanation: Explanation | None
    conflict_explanation: Explanation | None


class Results(BaseModel):
    agent_status: tuple[int, int]
    template_status: tuple[int, int]
    traps: tuple[int, int]
    unsafe_repairs: tuple[int, int]
    cost_per_run: float
    median_seconds: float


class Home(BaseModel):
    scene: Scene | None
    results: Results | None
