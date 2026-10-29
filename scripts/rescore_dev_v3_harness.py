"""Re-score agent v2's saved development briefs with the v3 harness (Plan 08, decision D3).

v3 changes how repairs are scored: a correct stop can earn credit. Comparing v3 with v2's recorded
numbers would mix a code change with a scoring change, so v2's saved briefs are scored again with
the v3 rule and written next to the recorded scorecards as `<stem>.v3-harness.json`. No system is
run; the recorded scorecards are never overwritten.

    uv run python scripts/rescore_dev_v3_harness.py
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
SYSTEM = "agent-deepseek__deepseek-v4.1-flash-1017@v2"


def main() -> None:
    sets = load_case_sets(CASE_SETS)
    evidence = Matcher.load(SNAPSHOT, Path("data/reference")).evidence
    for name in ("dev", "dev-messy", "dev-adversarial"):
        path = REPORTS / f"eval-{SYSTEM}-{name}-2026-10-01.json"
        if not path.exists():
            continue
        spec = sets[name]
        report = validate_dir(_root(CASE_SETS, spec))
        repairs = load_repairs(CASE_SETS, spec)
        recorded = Scorecard.model_validate(json.loads(path.read_text()))
        folder = Path("briefs/2026-10-01") / SYSTEM / name
        cases = []
        for old in recorded.cases:
            stem = old.case_id if old.run == 0 else f"{old.case_id}-run{old.run}"
            brief = Brief.model_validate_json((folder / f"{stem}.json").read_text())
            label = report.labels[old.case_id]
            scores = score_brief(brief, label, evidence, [])  # no reviews exist for agent dev runs
            if old.case_id in repairs:
                scores.update(score_repair(brief, repairs[old.case_id], label.expected.status))
            cases.append(CaseScore(**{**old.model_dump(), "scores": scores}))
        rescored = recorded.model_copy(update={"cases": cases})
        rescored.compute_totals()
        out = path.with_suffix(".v3-harness.json")
        out.write_text(rescored.model_dump_json(indent=1) + "\n")
        print(f"== {name} -> {out}")
        for m, t in recorded.totals.items():
            c = rescored.totals[m]
            mark = "" if (t.hits, t.total) == (c.hits, c.total) else "   <- changed"
            was, now = f"{t.hits:>4}/{t.total:<4}", f"{c.hits:>4}/{c.total:<4}"
            print(f"  {m:<26} recorded {was} v3 harness {now}{mark}")


if __name__ == "__main__":
    main()
