"""AgentAnswer (the model's decisions) and the assembler that turns it into a Brief (Plan 05, D1).

The assembler never corrects the agent: its stated level, significance and direction are kept, so
the evaluator's citation check can catch a misquote. It does refuse citations of EIDs the agent
never received from a tool, which is how invented evidence is stopped.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from variant.brief.build import _digest, _therapy_rows
from variant.brief.model import (
    Brief,
    CaseSummary,
    ConflictStatement,
    EvidenceEntry,
    Provenance,
    RecordOutcome,
    SectionHeadline,
)
from variant.cases import CaseFile
from variant.labels import ConflictKind, Flag, Headline, MatchClass, Status
from variant.match.result import ConflictOut, FlagOut
from variant.snapshot.records import (
    Direction,
    DiseaseContext,
    EvidenceRecord,
    EvidenceType,
    Level,
    Significance,
)

_EID = re.compile(r"\bEID[s]?\s+((?:\d+(?:,\s*|\s+and\s+)?)+)")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NormalizedUsed(_Model):
    gene: str
    text: str = Field(description="the exact text you passed to match_case")


class Presented(_Model):
    eid: int
    match_class: MatchClass
    section: Literal["predictive", "prognostic"]
    level: Level = Field(description="the CIViC level as the tool reported it")
    significance: Significance
    direction: Direction


class HeadlineOut(_Model):
    headline: Headline
    sentence: str = Field(description="one plain sentence; cite records as 'EID 1234'")


class ConflictIn(_Model):
    kind: ConflictKind
    eids: list[int]
    sentence: str


class FlagIn(_Model):
    flag: Flag
    detail: str | None = None


class AgentAnswer(_Model):
    status: Status = Field(
        description="'brief' only when the case could be matched; otherwise the stop reason"
    )
    message: str | None = Field(
        None, description="when not 'brief': what is missing, phrased as a question"
    )
    normalized_alterations: list[NormalizedUsed]
    normalized_cancer: str | None
    presented: list[Presented] = Field(
        description="every record you show as evidence, exactly as the tools reported it"
    )
    predictive: HeadlineOut | None = None
    prognostic: HeadlineOut | None = None
    conflicts: list[ConflictIn] = Field(default_factory=list)
    flags: list[FlagIn] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)


class AssemblyError(ValueError):
    pass


def inline_schema(model: type[BaseModel]) -> dict:
    """The model's JSON schema with every $ref inlined, for providers that don't resolve $defs."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(defs[node["$ref"].split("/")[-1]])
            return {k: resolve(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


def cited_eids(text: str) -> list[int]:
    return [int(n) for match in _EID.finditer(text) for n in re.findall(r"\d+", match.group(1))]


_VARIANT_SPECIFIC = re.compile(r"variant[- ]specific", re.IGNORECASE)
_SPAN_END = re.compile(r";|\bwhile\b|\bwhereas\b|\bbut\b|\bcategory\b|\bbroader\b", re.IGNORECASE)


def misnamed_specific(sentence: str, classes: dict[int, MatchClass]) -> list[int]:
    """EIDs a sentence calls "variant-specific" although they are not presented as exact (Plan 08).

    The span after each "variant-specific" runs to the next contrast word ("while", "but",
    "category", "broader"), so the generic "variant-specific and category evidence disagree" is
    allowed and "the variant-specific ALK I1171 record reports RESISTANCE (EID 1287" is not.
    """
    bad = []
    for m in _VARIANT_SPECIFIC.finditer(sentence):
        rest = sentence[m.end() :]
        end = _SPAN_END.search(rest)
        span = rest[: end.start()] if end else rest
        bad += [e for e in cited_eids(span) if e in classes and classes[e] is not MatchClass.EXACT]
    return sorted(set(bad))


def assemble(
    answer: AgentAnswer,
    case: CaseFile,
    seen_eids: set[int],
    last_match,
    evidence: dict[int, EvidenceRecord],
    manifest: dict,
    system: str,
) -> Brief:
    sentences = [h.sentence for h in (answer.predictive, answer.prognostic) if h]
    sentences += (
        [c.sentence for c in answer.conflicts]
        + answer.unknowns
        + ([answer.message] if answer.message else [])
    )
    cited = [p.eid for p in answer.presented] + [e for c in answer.conflicts for e in c.eids]
    cited += [e for s in sentences for e in cited_eids(s)]
    unseen = sorted({e for e in cited if e not in seen_eids})
    if unseen:
        raise AssemblyError(
            f"cites EID {', '.join(map(str, unseen))}, which no tool returned in this run"
        )
    classes = {p.eid: p.match_class for p in answer.presented}
    for s in sentences:
        if bad := misnamed_specific(s, classes):
            raise AssemblyError(
                f"calls EID {', '.join(map(str, bad))} variant-specific, but it is presented as "
                "broader; describe it as broader or category evidence"
            )

    notes = {r.eid: r.notes for r in last_match.records} if last_match else {}
    entries = [
        EvidenceEntry(
            eid=p.eid,
            match_class=p.match_class,
            evidence_type=EvidenceType.PREDICTIVE
            if p.section == "predictive"
            else EvidenceType.PROGNOSTIC,
            significance=p.significance,
            direction=p.direction,
            level=p.level,
            rating=evidence[p.eid].rating,
            disease=evidence[p.eid].disease,
            profile=evidence[p.eid].profile_name,
            notes=list(notes.get(p.eid, [])),
        )
        for p in answer.presented
    ]
    predictive = [e for e in entries if e.evidence_type is EvidenceType.PREDICTIVE]
    prognostic = [e for e in entries if e.evidence_type is EvidenceType.PROGNOSTIC]
    conflicts_out = [
        ConflictOut(
            kind=c.kind,
            eids=sorted(c.eids),
            about="agent",
            therapy=", ".join(evidence[c.eids[0]].therapies)
            if c.eids and c.eids[0] in evidence
            else "",
        )
        for c in answer.conflicts
    ]

    presented_ids = {p.eid for p in answer.presented}
    records, remaining = [], None
    if last_match is not None:
        for r in last_match.records:
            if r.eid in presented_ids:
                cls = next(p.match_class for p in answer.presented if p.eid == r.eid)
                records.append(
                    RecordOutcome(eid=r.eid, outcome=cls, reason="presented by the agent")
                )
            else:
                outcome = r.outcome if not isinstance(r.outcome, MatchClass) else r.outcome
                records.append(RecordOutcome(eid=r.eid, outcome=outcome, reason=r.reason))
        hidden = [r for r in last_match.records if r.eid not in presented_ids and not r.shown]
        remaining = last_match.model_copy(update={"records": hidden})
    alterations = last_match.alterations if last_match else []
    summary = CaseSummary(
        question=case.question,
        cancer=case.context.cancer,
        disease=last_match.disease if last_match else None,
        stage=case.context.stage,
        specimen=case.context.specimen,
        alterations=alterations,
        progressed_therapies=[
            p.therapy for p in case.context.prior_therapies if p.outcome.value == "progressed"
        ],
    )
    names = (
        ", ".join(a.canonical for a in alterations)
        or ", ".join(f"{n.gene} {n.text}" for n in answer.normalized_alterations)
        or ", ".join(f"{a.gene} {a.reported}" for a in case.alterations)
    )
    disease = (
        summary.disease
        or answer.normalized_cancer
        or case.context.cancer
        or "an unspecified cancer"
    )
    title = (
        f"{names} in {disease}"
        if answer.status is Status.BRIEF
        else f"{names} · {answer.status.value.replace('_', ' ')}"
    )

    def head(h: HeadlineOut | None) -> SectionHeadline | None:
        return (
            SectionHeadline(headline=h.headline, sentence=h.sentence, eids=cited_eids(h.sentence))
            if h
            else None
        )

    case_context = {DiseaseContext.NSCLC, DiseaseContext.NSCLC_SUBTYPE}
    return Brief(
        case_id=case.id,
        system=system,
        status=answer.status,
        title=title,
        message=answer.message,
        summary=summary,
        predictive=head(answer.predictive) if answer.status is Status.BRIEF else None,
        prognostic=head(answer.prognostic) if answer.status is Status.BRIEF else None,
        therapy_rows=_therapy_rows(predictive, evidence, conflicts_out),
        outcome_rows=prognostic,
        conflicts=[
            ConflictStatement(kind=c.kind, therapy=o.therapy, eids=o.eids, sentence=c.sentence)
            for c, o in zip(answer.conflicts, conflicts_out, strict=True)
        ],
        not_applicable=_digest(remaining, evidence, case_context) if remaining else [],
        unknowns=answer.unknowns,
        flags=[FlagOut(flag=f.flag, detail=f.detail) for f in answer.flags],
        records=records,
        text=[title, *sentences],
        provenance=Provenance(
            snapshot=last_match.snapshot if last_match else manifest.get("release_date", ""),
            release=manifest["release"],
            evidence_sha256={n: m["sha256"] for n, m in sorted(manifest["files"].items())},
        ),
    )
