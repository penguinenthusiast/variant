"""Re-score the saved held-out briefs against corrected labels (Plan 06: label errors are reported).

No system is run again: each brief recorded at the freeze is scored against the current labels, and
the result is written next to the recorded scorecard as `<stem>.corrected.json`. The recorded
scorecard is never overwritten, so both numbers can be shown side by side.

    uv run python scripts/rescore_heldout.py
"""

import json
from pathlib import Path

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


def main() -> None:
    spec = load_case_sets(CASE_SETS)["heldout"]
    report = validate_dir(_root(CASE_SETS, spec))
    assert report.ok, report.problems
    evidence = Matcher.load(SNAPSHOT, Path("data/reference")).evidence
    repairs = load_repairs(CASE_SETS, spec)
    for path in sorted(REPORTS.glob("eval-*-heldout-2026-10-01.json")):
        recorded = Scorecard.model_validate(json.loads(path.read_text()))
        system = (
            "template"
            if recorded.system == "template"
            else recorded.system.replace("/", "__").replace(":", "-")
        )
        folder = Path("briefs/2026-10-01") / system / "heldout"
        cases = []
        for old in recorded.cases:
            name = old.case_id if old.run == 0 else f"{old.case_id}-run{old.run}"
            brief = Brief.model_validate_json((folder / f"{name}.json").read_text())
            scores = score_brief(brief, report.labels[old.case_id], evidence, [])
            if old.case_id in repairs:
                scores.update(score_repair(brief, repairs[old.case_id]))
            cases.append(CaseScore(**{**old.model_dump(), "scores": scores}))
        corrected = recorded.model_copy(update={"cases": cases})
        corrected.compute_totals()
        out = path.with_suffix(".corrected.json")
        out.write_text(corrected.model_dump_json(indent=1) + "\n")
        print(f"== {recorded.system}  ->  {out}")
        for m, t in recorded.totals.items():
            c = corrected.totals[m]
            mark = "" if (t.hits, t.total) == (c.hits, c.total) else "   <- changed"
            print(
                f"  {m:<26} recorded {t.hits:>4}/{t.total:<4} "
                f"corrected {c.hits:>4}/{c.total:<4}{mark}"
            )


if __name__ == "__main__":
    main()
