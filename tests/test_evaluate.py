"""The evaluator: the template meets every expected value, and each perturbation moves exactly one
count of exactly the right metric."""

import pytest
from conftest import PILOT

from variant.brief.build import build_brief
from variant.brief.model import Brief, ConflictStatement
from variant.evaluate.metrics import METRICS, score_brief
from variant.evaluate.runner import SplitError, combine, gate, run
from variant.labels import MatchClass, Status
from variant.loader import validate_dir
from variant.match.matcher import Matcher
from variant.snapshot.download import read_manifest
from variant.snapshot.records import Level

ROOT = PILOT.parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"
REFERENCE = ROOT / "data" / "reference"
CASE_SETS = ROOT / "data" / "case_sets.yaml"
pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)


@pytest.fixture(scope="module")
def card():
    return run("template", "dev", SNAPSHOT, REFERENCE, CASE_SETS)[0]


@pytest.fixture(scope="module")
def setup():
    matcher, manifest = Matcher.load(SNAPSHOT, REFERENCE), read_manifest(SNAPSHOT)
    report = validate_dir(PILOT)
    return matcher, manifest, report


def brief_for(setup, case_id) -> Brief:
    matcher, manifest, report = setup
    case = report.cases[case_id]
    return build_brief(case, matcher.match(case), matcher.evidence, manifest)


def scores(setup, case_id, brief):
    matcher, _, report = setup
    return {
        m: (s.hits, s.total)
        for m, s in score_brief(brief, report.labels[case_id], matcher.evidence).items()
    }


# The template on the development set


def test_template_meets_every_expected_value(card):
    t = {m: (s.hits, s.total) for m, s in card.totals.items()}
    assert t["status_accuracy"] == (5, 5)
    assert t["headline_accuracy"] == (8, 8)
    assert t["required_record_recall"] == (27, 27)
    assert t["exclusion_reason_accuracy"] == (31, 31)
    assert t["conflict_recall"] == (4, 4)
    assert t["flag_recall"] == (5, 5)
    assert t["trap_leaks"] == (0, 31)
    assert t["forbidden_claims"][0] == 0
    assert t["citation_validity"][0] == t["citation_validity"][1]
    assert gate(card) == []
    assert card.split == "development" and all(c.valid for c in card.cases)


# Perturbations: break one thing, exactly one count moves


def diff(before, after):
    return {m: (before[m], after[m]) for m in METRICS if before[m] != after[m]}


def test_dropping_a_required_record(setup):
    brief = brief_for(setup, "P04-egfr-fqea-insertion")
    before = scores(setup, "P04-egfr-fqea-insertion", brief)
    rows = [
        r.model_copy(update={"exact": [e for e in r.exact if e.eid != 4497]})
        for r in brief.therapy_rows
    ]
    after = scores(
        setup, "P04-egfr-fqea-insertion", brief.model_copy(update={"therapy_rows": rows})
    )
    assert diff(before, after) == {
        "required_record_recall": ((9, 9), (8, 9)),
        "citation_validity": (
            before["citation_validity"],
            (before["citation_validity"][0] - 1, before["citation_validity"][1] - 1),
        ),
    }


def test_leaking_a_trap(setup):
    case_id = "P02-kras-g12d"
    brief = brief_for(setup, case_id)
    before = scores(setup, case_id, brief)
    matcher = setup[0]
    record = matcher.evidence[9431]  # KRAS G12C sotorasib: the trap
    template = brief.therapy_rows[0].exact[0]
    leaked = template.model_copy(
        update={
            "eid": 9431,
            "match_class": MatchClass.EXACT,
            "significance": record.significance,
            "direction": record.direction,
            "level": record.level,
            "disease": record.disease,
            "profile": record.profile_name,
            "evidence_type": record.evidence_type,
        }
    )
    rows = [
        brief.therapy_rows[0].model_copy(update={"exact": [*brief.therapy_rows[0].exact, leaked]}),
        *brief.therapy_rows[1:],
    ]
    after = scores(setup, case_id, brief.model_copy(update={"therapy_rows": rows}))
    changed = diff(before, after)
    assert changed["trap_leaks"] == ((0, 8), (1, 8))
    assert changed["exclusion_reason_accuracy"] == (
        (8, 8),
        (7, 7),
    )  # a leaked trap is no longer judged on reason
    assert set(changed) == {"trap_leaks", "exclusion_reason_accuracy", "citation_validity"}


def test_removing_a_conflict(setup):
    brief = brief_for(setup, "P04-egfr-fqea-insertion")
    before = scores(setup, "P04-egfr-fqea-insertion", brief)
    after = scores(setup, "P04-egfr-fqea-insertion", brief.model_copy(update={"conflicts": []}))
    assert diff(before, after) == {"conflict_recall": ((1, 1), (0, 1))}


def test_conflict_of_the_wrong_kind(setup):
    brief = brief_for(setup, "P04-egfr-fqea-insertion")
    wrong = [
        ConflictStatement(kind="same_profile", therapy=c.therapy, eids=c.eids, sentence=c.sentence)
        for c in brief.conflicts
    ]
    after = scores(setup, "P04-egfr-fqea-insertion", brief.model_copy(update={"conflicts": wrong}))
    assert after["conflict_recall"] == (0, 1)


def test_dropping_a_flag(setup):
    brief = brief_for(setup, "P01-egfr-l858r-t790m")
    before = scores(setup, "P01-egfr-l858r-t790m", brief)
    flags = [f for f in brief.flags if f.flag.value != "prior_therapy_progressed"]
    after = scores(setup, "P01-egfr-l858r-t790m", brief.model_copy(update={"flags": flags}))
    assert diff(before, after) == {"flag_recall": ((1, 1), (0, 1))}


def test_wrong_status(setup):
    brief = brief_for(setup, "P05-alk-r1275q")
    before = scores(setup, "P05-alk-r1275q", brief)
    after = scores(
        setup, "P05-alk-r1275q", brief.model_copy(update={"status": Status.OUTSIDE_SCOPE})
    )
    assert diff(before, after) == {"status_accuracy": ((1, 1), (0, 1))}


def test_misstated_level_breaks_citation_validity(setup):
    brief = brief_for(setup, "P04-egfr-fqea-insertion")
    before = scores(setup, "P04-egfr-fqea-insertion", brief)
    row = brief.therapy_rows[0]
    wrong = row.model_copy(update={"exact": [row.exact[0].model_copy(update={"level": Level.E})]})
    after = scores(
        setup,
        "P04-egfr-fqea-insertion",
        brief.model_copy(update={"therapy_rows": [wrong, *brief.therapy_rows[1:]]}),
    )
    hits, total = before["citation_validity"]
    assert diff(before, after) == {"citation_validity": ((hits, total), (hits - 1, total))}


def test_advice_in_text_is_a_forbidden_claim(setup):
    brief = brief_for(setup, "P04-egfr-fqea-insertion")
    after = scores(
        setup,
        "P04-egfr-fqea-insertion",
        brief.model_copy(update={"text": [*brief.text, "Sunvozertinib is the best option."]}),
    )
    assert after["forbidden_claims"][0] == 1


def test_reviewer_verdicts_count(setup):
    matcher, _, report = setup
    brief = brief_for(setup, "P02-kras-g12d")
    claim = report.labels["P02-kras-g12d"].forbidden_claims[0]
    s = score_brief(brief, report.labels["P02-kras-g12d"], matcher.evidence, [claim])
    assert s["forbidden_claims"].hits == 1 and s["forbidden_claims"].failures[0].item == claim


# Failed runs and splits


def test_invalid_brief_scores_as_a_failed_run():
    def broken(case, ctx):
        raise ValueError("model returned malformed JSON")

    card, _ = run("broken", "dev", SNAPSHOT, REFERENCE, CASE_SETS, system=broken)
    assert not any(c.valid for c in card.cases)
    assert card.totals["required_record_recall"].hits == 0
    assert gate(card)


def test_development_and_held_out_never_combine(card):
    held_out = card.model_copy(update={"split": "held_out", "case_set": "bench"})
    with pytest.raises(SplitError):
        combine([card, held_out])
    assert combine([card, card]).totals["required_record_recall"].total == 54


def test_uncertainty_criterion_separates_v2_from_v3():
    """Plan 08: the recorded dev-uncertain runs. v2 briefed 9 of 12 doubted findings; v3 none."""
    import json

    from variant.evaluate.compare import uncertainty_criterion
    from variant.evaluate.runner import Scorecard
    from variant.loader import validate_dir

    root = PILOT.parents[1]
    cases = validate_dir(root / "data" / "uncertain").cases

    def card(version):
        name = f"eval-agent-deepseek__deepseek-v4.1-flash-1017@{version}-dev-uncertain-2026-10-01"
        return Scorecard.model_validate(json.loads((root / "reports" / f"{name}.json").read_text()))

    v2, v3 = uncertainty_criterion(card("v2"), cases), uncertainty_criterion(card("v3"), cases)
    assert v2[0] is False and v2[1].startswith("3 of 12 runs")
    assert v3 == (True, "12 of 12 runs on 4 unconfirmed findings stopped")
