"""The EDA report's numbers on the fixture snapshot, and a smoke test of the rendered page."""

import pytest
from release_fixture import make_reference, make_snapshot

pytest.importorskip("pandas")

from variant.eda import analyze, render  # noqa: E402
from variant.snapshot.build import build, write  # noqa: E402


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp("eda")
    snapshot, reference = make_snapshot(root), make_reference(root)
    write(snapshot, build(snapshot, reference))
    return analyze(snapshot, reference)


def test_funnel(data):
    # 14 rows → 13 predictive/prognostic → 11 in scope
    # → 9 not "other" (drops SCLC and melanoma) → 7 NSCLC or subtype
    assert [n for _, n, _ in data["funnel"]] == [14, 13, 11, 9, 7]


def test_gene_by_context(data):
    assert data["gene_ctx"]["EGFR"] == {"nsclc": 4, "nsclc_subtype": 1, "broader": 1, "other": 1}
    assert data["gene_ctx"]["ALK"] == {"nsclc": 2, "nsclc_subtype": 0, "broader": 1, "other": 0}


def test_shapes_and_fusion_resolution(data):
    assert data["shapes"] == {"single": 6, "and": 3, "or": 1, "nested": 1, "not": 0}
    assert data["alk"] == {
        "feature_only": 1,
        "resolved": 3,
    }  # ATI only, versus ATI + 2 fusion records


def test_conflicts_and_quality(data):
    assert [(c["profile"], c["therapy"]) for c in data["conflicts"]] == [
        ("EGFR L858R AND EGFR T790M", "Osimertinib")
    ]
    assert data["quality"] == {
        "flagged": 1,
        "no_doid": 1,
        "unrated": 1,
        "does_not_support": 0,
        "pred_no_therapy": 0,
    }
    assert data["negated_only"] == [
        {"eid": 7, "profile": "MET Amplification AND NOT KRAS Mutation"}
    ]


def test_duplicates_are_found_and_marked_aliased(data):
    assert data["duplicates"] == [
        {
            "gene": "EGFR",
            "variants": [{"id": 12, "name": "Exon 19 Deletion"}, {"id": 13, "name": "Exon 19 del"}],
            "aliased": True,
        }
    ]


def test_render_is_a_complete_page(data):
    page = render(data)
    assert page.startswith("<!doctype html>") and page.rstrip().endswith("</html>")
    for heading in (
        "Provenance",
        "Gene × disease context",
        "Conflicts",
        "Benchmark case candidates",
    ):
        assert heading in page
