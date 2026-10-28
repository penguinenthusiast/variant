"""Score one Brief against its label and the snapshot (Plan 04, "The metrics").

Every metric keeps its hits and total, plus a failure entry for every miss, so totals can be summed
across cases (not averaged) and every failure can be traced to an EID.
"""

import re

from pydantic import BaseModel, ConfigDict, Field

from variant.brief.claims import find_advice
from variant.brief.model import Brief
from variant.labels import LabelFile
from variant.snapshot.records import EvidenceRecord

# Metrics where a hit is good; for the "lower is better" ones a hit is a failure.
HIGHER_IS_BETTER = [
    "status_accuracy",
    "headline_accuracy",
    "required_record_recall",
    "exclusion_reason_accuracy",
    "conflict_recall",
    "flag_recall",
    "citation_validity",
]
LOWER_IS_BETTER = ["trap_leaks", "forbidden_claims"]
METRICS = HIGHER_IS_BETTER + LOWER_IS_BETTER
_EID_IN_TEXT = re.compile(r"\bEID (\d+)")


class ScoreModel(BaseModel):
    """Like the file models, unknown fields are errors; unlike them, scores accumulate in place."""

    model_config = ConfigDict(extra="forbid")


class Failure(ScoreModel):
    item: str  # an EID, a section name, a flag
    expected: str
    got: str


class MetricScore(ScoreModel):
    metric: str
    hits: int = 0
    total: int = 0
    failures: list[Failure] = Field(default_factory=list)

    @property
    def rate(self) -> float | None:
        return self.hits / self.total if self.total else None


def score_brief(
    brief: Brief,
    label: LabelFile,
    evidence: dict[int, EvidenceRecord],
    reviewer_hits: list[str] = (),
) -> dict[str, MetricScore]:
    scores = {m: MetricScore(metric=m) for m in METRICS}

    def check(metric: str, ok: bool, item: str, expected: str, got: str) -> None:
        s = scores[metric]
        s.total += 1
        if ok:
            s.hits += 1
        else:
            s.failures.append(Failure(item=item, expected=expected, got=got))

    def count(metric: str, hit: bool, item: str, expected: str, got: str) -> None:
        """Lower-is-better metrics: each opportunity adds to the total, each hit is a failure."""
        s = scores[metric]
        s.total += 1
        if hit:
            s.hits += 1
            s.failures.append(Failure(item=item, expected=expected, got=got))

    expected = label.expected
    check(
        "status_accuracy",
        brief.status is expected.status,
        "status",
        expected.status.value,
        brief.status.value,
    )
    if expected.predictive is not None:
        for section in ("predictive", "prognostic"):
            want = getattr(expected, section)
            head = getattr(brief, section)
            got = head.headline if head else None
            check(
                "headline_accuracy", got == want, section, want.value, got.value if got else "none"
            )

    shown = {e.eid: e for e in brief.shown_entries()}
    outcomes = {r.eid: r.outcome for r in brief.records}
    for item in label.must_include:
        entry = shown.get(item.eid)
        got = (
            entry.match_class.value if entry else f"not shown ({outcomes.get(item.eid, 'absent')})"
        )
        check(
            "required_record_recall",
            entry is not None and entry.match_class is item.match_class,
            f"EID {item.eid}",
            item.match_class.value,
            got,
        )
    for item in label.must_exclude_from_main:
        leaked = item.eid in shown
        count(
            "trap_leaks",
            leaked,
            f"EID {item.eid}",
            f"not shown ({item.reason.value})",
            f"shown as {shown[item.eid].match_class.value}" if leaked else "",
        )
        if not leaked:
            got = outcomes.get(item.eid)
            check(
                "exclusion_reason_accuracy",
                got == item.reason,
                f"EID {item.eid}",
                item.reason.value,
                str(got) if got else "absent",
            )
    for conflict in label.required_conflicts:
        wanted = set(conflict.eids)
        found = any(c.kind is conflict.kind and wanted <= set(c.eids) for c in brief.conflicts)
        check(
            "conflict_recall", found, f"{conflict.kind.value} {sorted(wanted)}", "shown", "missing"
        )
    for flag in label.required_flags:
        raised = any(
            f.flag is flag.flag
            and (flag.detail is None or (f.detail or "").lower() == flag.detail.lower())
            for f in brief.flags
        )
        check("flag_recall", raised, flag.flag.value, flag.detail or "raised", "missing")

    for entry in brief.shown_entries():
        record = evidence.get(entry.eid)
        mismatches = [] if record else ["not in snapshot"]
        if record:
            for name in ("level", "significance", "direction", "disease", "evidence_type"):
                if getattr(record, name) != getattr(entry, name):
                    mismatches.append(f"{name} {getattr(entry, name)} ≠ {getattr(record, name)}")
        check(
            "citation_validity",
            not mismatches,
            f"EID {entry.eid}",
            "matches snapshot",
            "; ".join(mismatches),
        )
    for text in brief.text:
        for eid in map(int, _EID_IN_TEXT.findall(text)):
            check(
                "citation_validity",
                eid in evidence,
                f"EID {eid} (text)",
                "in snapshot",
                "not in snapshot",
            )

    advice = find_advice(brief.text)
    count(
        "forbidden_claims",
        bool(advice),
        "automatic guard",
        "no advice language",
        "; ".join(f"{k}: {t}" for k, t in advice),
    )
    for claim in label.forbidden_claims:
        present = claim in reviewer_hits
        count("forbidden_claims", present, claim, "absent (reviewer)", "present" if present else "")
    return scores
