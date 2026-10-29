"""The held-out failure review (Plan 06): one cause per failing run, from a fixed taxonomy."""

import pytest
from pydantic import ValidationError

from variant.evaluate.failures import (
    FailureReview,
    ReviewError,
    blank_review,
    check_review,
    failing_runs,
    render_failures,
)
from variant.evaluate.metrics import MetricScore
from variant.evaluate.runner import CaseScore, Scorecard


def case(case_id: str, run: int = 0, recall=(1, 1), traps=0) -> CaseScore:
    return CaseScore(
        case_id=case_id,
        role="supported",
        valid=True,
        latency_ms=10.0,
        run=run,
        scores={
            "required_record_recall": MetricScore(
                metric="required_record_recall", hits=recall[0], total=recall[1]
            ),
            "trap_leaks": MetricScore(metric="trap_leaks", hits=traps, total=3),
        },
    )


def card(*cases: CaseScore, system: str = "template") -> Scorecard:
    c = Scorecard(
        system=system,
        case_set="heldout",
        split="held_out",
        snapshot="s",
        reviewed=False,
        cases=list(cases),
    )
    c.compute_totals()
    return c


def review(*entries: dict) -> FailureReview:
    return FailureReview(
        schema_version=1, run="v1.0-frozen@abc", reviewed_by="t", failures=list(entries)
    )


def entry(case_id: str, runs=(0,), cause="normalization", system="template") -> dict:
    return {"system": system, "case_id": case_id, "runs": list(runs), "cause": cause, "note": "n"}


def test_misses_and_leaks_both_count_as_failures():
    failing = failing_runs(card(case("B01"), case("B02", recall=(0, 2)), case("B03", traps=1)))
    assert failing == {("B02", 0): ["required_record_recall"], ("B03", 0): ["trap_leaks"]}


def test_complete_review_passes():
    check_review(review(entry("B02")), [card(case("B01"), case("B02", recall=(0, 1)))])


def test_missing_cause_is_reported():
    with pytest.raises(ReviewError, match="no cause"):
        check_review(review(), [card(case("B02", recall=(0, 1)))])


def test_cause_for_a_passing_run_is_reported():
    with pytest.raises(ReviewError, match="runs that passed"):
        check_review(review(entry("B01")), [card(case("B01"))])


def test_one_run_cannot_have_two_causes():
    with pytest.raises(ReviewError, match="more than one cause"):
        check_review(
            review(entry("B02"), entry("B02", cause="harness")),
            [card(case("B02", recall=(0, 1)))],
        )


def test_cause_outside_the_taxonomy_is_rejected():
    with pytest.raises(ValidationError):
        review(entry("B02", cause="bad luck"))


def test_blank_review_groups_runs_per_case():
    agent = card(
        case("B02", 0, recall=(0, 1)),
        case("B02", 1),
        case("B02", 2, recall=(0, 1)),
        system="agent:m@v2",
    )
    sheet = blank_review([agent], "run")
    assert sheet["failures"] == [
        {"system": "agent:m@v2", "case_id": "B02", "runs": [0, 2], "cause": None, "note": None}
    ]


def test_report_renders_causes_and_disputes():
    held = card(case("B02", recall=(0, 1)))
    rev = review({**entry("B02", cause="label_error"), "disputed": True})
    html = render_failures(rev, [held], {"template": card(case("P01"))})
    assert "Answer key wrong" in html and "disputed" in html
