"""The template brief: completeness, determinism, the advice guard and the HTML view."""

import pytest
from conftest import PILOT

from variant.brief.build import build_brief
from variant.brief.claims import AdviceError, assert_no_advice, find_advice
from variant.brief.render import render_brief
from variant.labels import Status
from variant.loader import validate_dir
from variant.match.matcher import Matcher
from variant.snapshot.download import read_manifest

ROOT = PILOT.parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"
REFERENCE = ROOT / "data" / "reference"
pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)


@pytest.fixture(scope="module")
def briefs():
    matcher, manifest = Matcher.load(SNAPSHOT, REFERENCE), read_manifest(SNAPSHOT)
    report = validate_dir(PILOT)
    return {
        cid: (
            build_brief(case, matcher.match(case), matcher.evidence, manifest),
            matcher.match(case),
        )
        for cid, case in report.cases.items()
    }


def test_every_record_lands_in_exactly_one_place(briefs):
    for brief, result in briefs.values():
        shown = [e.eid for e in brief.shown_entries()]
        digest = [eid for g in brief.not_applicable for eid in g.eids]
        assert len(shown) == len(set(shown)) and len(digest) == len(set(digest))
        assert set(shown) | set(digest) == {r.eid for r in result.records}
        assert not set(shown) & set(digest)
        assert len(brief.records) == len(result.records)


def test_rows_keep_exact_and_broader_apart(briefs):
    brief, _ = briefs["P04-egfr-fqea-insertion"]
    erlotinib = next(r for r in brief.therapy_rows if r.therapies == ["Erlotinib"])
    assert [e.eid for e in erlotinib.exact] == [4497]
    assert 4650 in [e.eid for e in erlotinib.broader]
    assert "conflict: see the conflicts section" in erlotinib.notes


def test_rows_with_exact_evidence_come_first(briefs):
    brief, _ = briefs["P02-kras-g12d"]
    flags = [bool(r.exact) for r in brief.therapy_rows]
    assert flags == sorted(flags, reverse=True)


def test_prior_therapy_rows_are_marked(briefs):
    brief, _ = briefs["P01-egfr-l858r-t790m"]
    erlotinib = next(r for r in brief.therapy_rows if r.therapies == ["Erlotinib"])
    assert "case progressed on erlotinib" in erlotinib.notes


def test_context_required_brief_shows_no_evidence(briefs):
    brief, _ = briefs["P03-braf-v600e-no-tumor"]
    assert brief.status is Status.CONTEXT_REQUIRED
    assert brief.therapy_rows == [] and brief.outcome_rows == [] and brief.predictive is None
    assert sum(g.count for g in brief.not_applicable) == 244


def test_headline_cites_at_most_six_eids(briefs):
    brief, _ = briefs["P01-egfr-l858r-t790m"]
    assert brief.predictive.sentence.startswith("Exact predictive evidence: 67 records")
    assert "and 61 more in the table" in brief.predictive.sentence
    assert len(brief.predictive.eids) == 67  # the JSON keeps them all


def test_briefs_are_deterministic():
    matcher, manifest = Matcher.load(SNAPSHOT, REFERENCE), read_manifest(SNAPSHOT)
    case = validate_dir(PILOT).cases["P04-egfr-fqea-insertion"]
    a = build_brief(case, matcher.match(case), matcher.evidence, manifest).model_dump_json()
    b = build_brief(case, matcher.match(case), matcher.evidence, manifest).model_dump_json()
    assert a == b


def test_templates_contain_no_advice(briefs):
    for brief, _ in briefs.values():
        assert find_advice(brief.text) == []


@pytest.mark.parametrize(
    "sentence",
    [
        "We recommend osimertinib.",
        "The patient should receive sotorasib.",
        "Osimertinib is the best option here.",
        "Treat with alectinib.",
        "This variant is actionable.",
    ],
)
def test_guard_rejects_advice(sentence):
    with pytest.raises(AdviceError):
        assert_no_advice(["Exact predictive evidence: 1 record.", sentence])


def test_html_is_complete_and_links_every_shown_eid(briefs):
    brief, _ = briefs["P04-egfr-fqea-insertion"]
    page = render_brief(brief)
    assert page.startswith("<!doctype html>") and page.rstrip().endswith("</html>")
    for entry in brief.shown_entries():
        assert f"https://civicdb.org/links/evidence_items/{entry.eid}" in page
    assert "does not recommend or rank treatments" in page  # disclaimer, outside the checked text


def test_therapy_table_explains_its_order(briefs):
    page = render_brief(briefs["P02-kras-g12d"][0])
    assert "It is not a ranking of therapies" in page


def test_broader_records_say_why_on_the_page(briefs):
    page = render_brief(briefs["P02-kras-g12d"][0])
    # 2240 is exact G12D evidence filed under the broader disease "Lung Cancer"
    assert "(KRAS G12D · filed under Lung Cancer, a broader disease than NSCLC)" in page
    assert "category record: KRAS Mutation" in page


def test_context_required_page_lists_records_as_pending(briefs):
    page = render_brief(briefs["P03-braf-v600e-no-tumor"][0])
    assert "Records waiting for the tumor type · 244 records" in page
    assert "Evidence that does not apply" not in page


def test_unknowns_do_not_repeat_the_headlines(briefs):
    brief, _ = briefs["P05-alk-r1275q"]
    assert not any(u.startswith("No exact") for u in brief.unknowns)
