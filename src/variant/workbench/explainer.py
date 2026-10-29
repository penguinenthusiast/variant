"""Data for the How it works and Architecture pages (Plan 08, item 4, decision D8).

Every fact the two pages state comes from here. The EGFR S768I case is matched fresh from the
snapshot at start-up, the build counts come from the snapshot's manifest, the metric names from the
evaluator, and the example agent run from a stored trace (held-out B07, run 0), so the pages can't
drift from the code. What the pages draw around these facts (the helix, the ribosome) is design.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from variant.brief.build import build_brief
from variant.cases import CaseFile
from variant.evaluate.metrics import HIGHER_IS_BETTER, LOWER_IS_BETTER
from variant.match.matcher import Matcher
from variant.snapshot.records import Direction, Significance
from variant.workbench.explain import build_map
from variant.workbench.views import Residue, TraceStep, _window, trace_steps

REPORTED = "c.2303G>T (p.S768I)"
TRACE = Path(
    "runs/traces/agent-deepseek__deepseek-v4.1-flash-1017@v2/heldout/B07-egfr-s768i-messy-run0.jsonl"
)


class XRecord(BaseModel):
    eid: int
    level: str
    label: str


class XGroup(BaseModel):
    label: str
    count: int


class XTherapy(BaseModel):
    name: str
    level: str  # the best level among the exact records that name it
    finding: str  # response, resistance or conflicting
    eids: list[int]


class XConflict(BaseModel):
    therapy: str
    response: list[int]
    resistance: list[int]
    no_support: list[int]


class XProfile(BaseModel):
    eid: int
    name: str  # e.g. "EGFR S768I OR EGFR G719A OR EGFR L861Q"


class XSnapshot(BaseModel):
    release: str
    release_date: str
    total: int
    in_scope: int
    dropped: int
    dropped_by: dict[str, int]
    by_gene: dict[str, int]


class Explainer(BaseModel):
    reported: str
    canonical: str
    disease: str
    window: list[Residue]
    counts: dict[str, int]
    exact: list[XRecord]
    named: list[XGroup]
    therapies: list[XTherapy]
    conflict: XConflict | None
    or_profile: XProfile | None  # an exact record whose profile is a logic tree, to draw one
    snapshot: XSnapshot
    metrics_good: list[str]
    metrics_zero: list[str]
    trace: list[TraceStep]
    trace_calls: int


def _finding(record) -> str:
    if record.direction is Direction.DOES_NOT_SUPPORT:
        return "no_support"
    return "resistance" if record.significance is Significance.RESISTANCE else "response"


def build_explainer(repo: Path, matcher: Matcher, manifest: dict) -> Explainer:
    case = CaseFile.model_validate(
        {
            "schema_version": 1,
            "id": "W000-how-it-works",
            "question": "What evidence applies to this EGFR variant?",
            "context": {
                "cancer": "lung adenocarcinoma",
                "stage": None,
                "specimen": None,
                "prior_therapies": [],
            },
            "alterations": [{"gene": "EGFR", "reported": REPORTED}],
            "negative_findings": [],
        }
    )
    brief = build_brief(case, matcher.match(case), matcher.evidence, manifest)
    mp = build_map(brief, matcher.evidence)
    ev = matcher.evidence
    alt = brief.summary.alterations[0]
    lanes = {lane.key: lane for lane in mp.lanes}
    exact = sorted(
        (r for r in brief.records if r.outcome.value == "exact"),
        key=lambda r: (ev[r.eid].level.value, r.eid),
    )
    named = sorted(
        (c for c in lanes["set_aside"].chips if c.key.startswith("group:") and " " in c.key[6:]),
        key=lambda c: -c.count,
    )[:2]

    conflict = None
    for c in brief.conflicts:
        if c.kind.value == "same_profile":
            sides = {"response": [], "resistance": [], "no_support": []}
            for eid in c.eids:
                sides[_finding(ev[eid])].append(eid)
            conflict = XConflict(therapy=c.therapy, **sides)
            break
    therapies = []
    for row in brief.therapy_rows:
        if not row.exact:
            continue
        name = " + ".join(row.therapies)
        findings = {_finding(ev[e.eid]) for e in row.exact}
        conflicting = conflict is not None and conflict.therapy == name
        therapies.append(
            XTherapy(
                name=name,
                level=min(e.level.value for e in row.exact),
                finding="conflicting" if conflicting or len(findings) > 1 else findings.pop(),
                eids=[e.eid for e in row.exact],
            )
        )

    build = manifest["build"]
    trace_path = repo / TRACE
    steps: list[TraceStep] = []
    calls = 0
    if trace_path.exists():
        lines = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
        tools = [s for s in lines if s.get("kind") == "tool"]
        steps, calls = trace_steps(tools), len(tools) + 1  # + submit_answer

    pos = alt.canonical.split()[-1]
    return Explainer(
        reported=REPORTED,
        canonical=alt.canonical,
        disease=brief.summary.disease or "",
        window=_window(matcher, "EGFR", int(pos[1:-1]), pos[-1], span=4),
        counts={lane.key: lane.count for lane in mp.lanes},
        exact=[
            XRecord(
                eid=r.eid,
                level=ev[r.eid].level.value,
                label=f"EID {r.eid} · {ev[r.eid].level.value}",
            )
            for r in exact
        ],
        named=[XGroup(label=c.label.split(" · ")[0], count=c.count) for c in named],
        therapies=therapies,
        conflict=conflict,
        or_profile=next(
            (
                XProfile(eid=r.eid, name=ev[r.eid].profile_name)
                for r in exact
                if " OR " in ev[r.eid].profile_name
            ),
            None,
        ),
        snapshot=XSnapshot(
            release=manifest["release"],
            release_date=manifest["release_date"],
            total=build["total_records"],
            in_scope=build["in_scope"],
            dropped=sum(build["dropped"].values()),
            dropped_by=build["dropped"],
            by_gene=build["in_scope_by_gene"],
        ),
        metrics_good=HIGHER_IS_BETTER,
        metrics_zero=LOWER_IS_BETTER,
        trace=steps,
        trace_calls=calls,
    )
