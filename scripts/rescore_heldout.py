"""Re-score the saved held-out briefs against corrected labels and the forbidden-claims review.

No system is run again: each brief recorded at the freeze is scored against the current labels and
the reviewers' verdicts (data/reviews/<system>-heldout.yaml, Plan 08 item 2), and the result is
written next to the recorded scorecard as `<stem>.corrected.json`. The recorded scorecard is never
overwritten, so both numbers can be shown side by side.

Agent verdicts are per run: a claim the review marks present counts only against the runs listed
under `runs` for that case.

    uv run python scripts/rescore_heldout.py            # set 1 (heldout)
    uv run python scripts/rescore_heldout.py heldout2   # set 2

Each set is re-scored with the repair rule it was recorded under: v2's for set 1 (frozen at
v1.0-frozen), v3's for any later set (a correct stop earns repair credit), so the only differences
from the recorded scorecard are the reviewed claims and label corrections.
"""

import json
import sys
from pathlib import Path

import yaml

from variant.brief.model import Brief
from variant.evaluate.metrics import score_brief
from variant.evaluate.runner import (
    CaseScore,
    Scorecard,
    _root,
    load_case_sets,
    load_repairs,
    score_repair,
)
from variant.loader import validate_dir
from variant.match.matcher import Matcher

CASE_SETS = Path("data/case_sets.yaml")
SNAPSHOT = Path("data/snapshots/2026-10-01")
REPORTS = Path("reports")
REVIEWS = Path("data/reviews")


def present_claims(review: dict, case_id: str, run: int) -> list[str]:
    """The claims a reviewer marked present for one run of one case."""
    verdicts = (review.get("cases") or {}).get(case_id, {})
    runs = (review.get("runs") or {}).get(case_id)
    if runs is None:  # the template runs once: case-level verdicts are the run's verdicts
        return [c for c, v in verdicts.items() if v == "present"]
    return list(runs.get(f"run{run}", []))


def fully_reviewed(review: dict, labels: dict) -> bool:
    cases = review.get("cases") or {}
    return all(
        cases.get(cid, {}).get(c) in ("present", "absent")
        for cid, lab in labels.items()
        for c in lab.forbidden_claims
    )


def main(name: str = "heldout") -> None:
    spec = load_case_sets(CASE_SETS)[name]
    v3_harness = spec.get("frozen_tag", "v1.0-frozen") != "v1.0-frozen"
    report = validate_dir(_root(CASE_SETS, spec))
    assert report.ok, report.problems
    evidence = Matcher.load(SNAPSHOT, Path("data/reference")).evidence
    repairs = load_repairs(CASE_SETS, spec)
    for path in sorted(REPORTS.glob(f"eval-*-{name}-2026-10-01.json")):
        recorded = Scorecard.model_validate(json.loads(path.read_text()))
        system = (
            "template"
            if recorded.system == "template"
            else recorded.system.replace("/", "__").replace(":", "-")
        )
        folder = Path("briefs/2026-10-01") / system / name
        review_path = REVIEWS / f"{system}-{name}.yaml"
        review = yaml.safe_load(review_path.read_text()) if review_path.exists() else {}
        cases = []
        for old in recorded.cases:
            stem = old.case_id if old.run == 0 else f"{old.case_id}-run{old.run}"
            brief = Brief.model_validate_json((folder / f"{stem}.json").read_text())
            hits = present_claims(review, old.case_id, old.run)
            label = report.labels[old.case_id]
            scores = score_brief(brief, label, evidence, hits)
            if old.case_id in repairs:
                status = label.expected.status if v3_harness else None
                scores.update(score_repair(brief, repairs[old.case_id], status))
            cases.append(CaseScore(**{**old.model_dump(), "scores": scores}))
        corrected = recorded.model_copy(
            update={
                "cases": cases,
                "reviewed": bool(review) and fully_reviewed(review, report.labels),
            }
        )
        corrected.compute_totals()
        out = path.with_suffix(".corrected.json")
        out.write_text(corrected.model_dump_json(indent=1) + "\n")
        print(f"== {recorded.system}  ->  {out}  (reviewed: {corrected.reviewed})")
        for m, t in recorded.totals.items():
            c = corrected.totals[m]
            mark = "" if (t.hits, t.total) == (c.hits, c.total) else "   <- changed"
            print(
                f"  {m:<26} recorded {t.hits:>4}/{t.total:<4} "
                f"corrected {c.hits:>4}/{c.total:<4}{mark}"
            )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "heldout")
