"""Explanations for the evidence map (Plan 07, D4): every verdict comes from the stored brief."""

import pytest
from conftest import PILOT

from variant.brief.build import build_brief
from variant.loader import load_case
from variant.match.matcher import Matcher
from variant.snapshot.download import read_manifest
from variant.workbench.explain import ExplainError, build_map, explain_record

ROOT = PILOT.parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"
REFERENCE = ROOT / "data" / "reference"
pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)


@pytest.fixture(scope="module")
def p02():
    matcher = Matcher.load(SNAPSHOT, REFERENCE)
    case, _ = load_case(PILOT / "cases" / "P02-kras-g12d.yaml")
    brief = build_brief(case, matcher.match(case), matcher.evidence, read_manifest(SNAPSHOT))
    return build_map(brief, matcher.evidence), matcher


def marks(ex):
    return {r.label: r.mark for r in ex.rows}


def test_lane_counts_match_the_brief(p02):
    mp, _ = p02
    assert [(lane.key, lane.count) for lane in mp.lanes] == [
        ("exact", 2),
        ("broader", 30),
        ("set_aside", 157),
    ]
    assert mp.total == 189


def test_set_aside_groups_cover_every_record_once(p02):
    mp, _ = p02
    lane = mp.lanes[2]
    assert sum(c.count for c in lane.chips) == 157
    assert len(lane.chips) <= 6
    assert [c.label for c in lane.chips][:3] == ["G12C · 17", "G13D · 14", "G12V · 12"]


def test_exact_record_has_three_matching_rows(p02):
    ex = p02[0].explanations["91"]
    assert ex.verdict == "Exact"
    assert marks(ex) == {"Gene": "=", "Alteration": "=", "Disease": "="}
    assert "level C" in ex.why


def test_near_match_shows_the_different_amino_acid(p02):
    ex = p02[0].explanations["9431"]
    assert ex.verdict == "Near match"
    assert marks(ex)["Codon"] == "=" and marks(ex)["Amino acid"] == "≠"
    assert {r.label: r.b for r in ex.rows}["Amino acid"] == "Cys (C)"


def test_group_uses_an_instructive_example(p02):
    mp, _ = p02
    assert mp.explanations["group:KRAS G12C"].col_b == "EID 9431, e.g."
    assert mp.explanations["group:wrong_context"].col_b == "EID 1300, e.g."
    combo = mp.explanations["group:combination_partner_absent"]
    assert {r.label: r.b for r in combo.rows}["Also needs"] == "TSC1 Loss-of-function"


def test_conflict_pair_compares_record_to_record(p02):
    mp, _ = p02
    ex = mp.explanations["2998"]
    assert ex.verdict == "Conflict" and sorted(ex.eids) == [999, 2998]
    assert marks(ex) == {"Profile": "=", "Disease": "=", "Drugs": "=", "Finding": "≠", "Level": "·"}
    assert mp.explanations["999"].eids == ex.eids


def test_broader_disease_and_broader_alteration(p02):
    mp, _ = p02
    assert marks(mp.explanations["2240"])["Disease"] == "≈"
    assert marks(mp.explanations["35"])["Alteration"] == "≈"


def test_unknown_outcome_fails_loudly(p02):
    _, matcher = p02
    with pytest.raises(ExplainError, match="no explanation"):
        explain_record(91, "mystery", "KRAS G12D", "Lung Adenocarcinoma", matcher.evidence[91])


def run_pilot(matcher, name):
    case, _ = load_case(PILOT / "cases" / name)
    return build_brief(case, matcher.match(case), matcher.evidence, read_manifest(SNAPSHOT))


def test_sibling_alterations_say_why_they_are_set_aside(p02):
    mp, _ = p02
    texts = [e.why for e in mp.explanations.values()]
    assert any("was not reported for this case" in t and "set aside" in t for t in texts)


def test_exact_lane_is_capped_with_a_more_chip(p02):
    _, matcher = p02
    brief = run_pilot(matcher, "P01-egfr-l858r-t790m.yaml")
    mp = build_map(brief, matcher.evidence, max_exact=3)
    exact = next(lane for lane in mp.lanes if lane.key == "exact")
    if exact.count > 3:
        assert len(exact.chips) == 4 and exact.chips[-1].key == "group:exact-more"
        assert "group:exact-more" in mp.explanations


def test_records_waiting_on_the_tumor_are_grouped_by_disease(p02):
    _, matcher = p02
    brief = run_pilot(matcher, "P03-braf-v600e-no-tumor.yaml")
    mp = build_map(brief, matcher.evidence)
    waiting = [c.key for lane in mp.lanes for c in lane.chips if c.key.startswith("group:waiting:")]
    assert waiting and len(waiting) <= 6
