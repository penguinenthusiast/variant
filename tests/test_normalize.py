"""The normalizer on the real snapshot and reference data: linking, categories, reference checks,
the round trip over CIViC's own HGVS, and the agreement of exon maps with CIViC coordinates."""

import re
from collections import Counter

import pytest
from conftest import PILOT

from variant.labels import Status
from variant.match.matcher import Matcher
from variant.normalize.case import Stop, normalize_alteration, normalize_cancer
from variant.snapshot.build import read_tsv
from variant.snapshot.records import DiseaseContext

SNAPSHOT = PILOT.parents[1] / "data" / "snapshots" / "2026-10-01"
REFERENCE = PILOT.parents[1] / "data" / "reference"
REFSEQ_PROTEINS = {
    "EGFR": "NP_005219.2",
    "KRAS": "NP_004976.2",
    "BRAF": "NP_004324.2",
    "ALK": "NP_004295.2",
}
# Variant 1566's CIViC HGVS says p.Cys770_Gly771insGlyThr, but EGFR residue 770 is D (CIViC's own
# name is D770_N771insGT): a source-data inconsistency the reference check is right to reject.
KNOWN_BAD_HGVS = {1566}
# CIViC places H773_V774insNPH at the genomic position of an equivalent, shifted insertion.
SHIFTED_INSERTIONS = {"EGFR H773_V774insNPH"}

pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)


@pytest.fixture(scope="module")
def matcher():
    return Matcher.load(SNAPSHOT, REFERENCE)


@pytest.fixture(scope="module")
def used(matcher):
    return Counter(v for r in matcher.evidence.values() for v in r.variant_ids)


def norm(matcher, gene, text):
    return normalize_alteration(gene, text, matcher.catalog, matcher.proteins)


@pytest.mark.parametrize(
    ("gene", "text", "canonical", "variant_id", "containing"),
    [
        ("EGFR", "p.Leu858Arg", "EGFR L858R", 33, ["EGFR Mutation"]),
        (
            "KRAS",
            "G12D",
            "KRAS G12D",
            79,
            ["KRAS G12", "KRAS G12/G13", "KRAS Exon 2 Mutation", "KRAS Mutation"],
        ),
        (
            "EGFR",
            "p.Ala763_Tyr764insPheGlnGluAla",
            "EGFR A763_Y764insFQEA",
            1515,
            ["EGFR Exon 20 Insertion", "EGFR Mutation"],
        ),
        (
            "EGFR",
            "E746_A750del",
            "EGFR E746_A750del",
            1002,
            ["EGFR Exon 19 Deletion", "EGFR Mutation"],
        ),
        ("ALK", "p.R1275Q", "ALK R1275Q", 9, ["ALK Mutation"]),
        (
            "BRAF",
            "BRAF V600E",
            "BRAF V600E",
            12,
            ["BRAF V600", "BRAF Exon 15 Mutation", "BRAF Mutation"],
        ),
        ("EGFR", "exon 19 deletion", "EGFR Exon 19 Deletion", 133, ["EGFR Mutation"]),
        ("ALK", "EML4-ALK", "EML4::ALK Fusion", 5, ["v::ALK Fusion"]),
        ("ALK", "fusion", "v::ALK Fusion", 499, []),
    ],
)
def test_links_and_categories(matcher, gene, text, canonical, variant_id, containing):
    result = norm(matcher, gene, text)
    assert not isinstance(result, Stop), result
    assert (result.canonical, result.allele.variant_id, list(result.containing)) == (
        canonical,
        variant_id,
        containing,
    )


def test_variant_missing_from_civic_is_still_valid(matcher):
    result = norm(matcher, "EGFR", "L858Q")
    assert result.allele.variant_id is None and "EGFR Mutation" in result.containing


@pytest.mark.parametrize(
    ("gene", "text", "status", "message"),
    [
        ("EGFR", "K858R", Status.CANNOT_NORMALIZE, "position 858 is L"),
        ("EGFR", "E746_A750delELREE", Status.CANNOT_NORMALIZE, "does not match the reference"),
        ("EGFR", "c.2573T>G", Status.NOT_SUPPORTED, "DNA-level"),
        ("EGFR", "amplification", Status.NOT_SUPPORTED, "does not support"),
        ("MET", "exon 14 skipping", Status.OUTSIDE_SCOPE, "outside the v1 genes"),
        ("ALK", "EML4::ROS1", Status.CANNOT_NORMALIZE, "does not involve ALK"),
        ("KRAS", "G12", Status.CANNOT_NORMALIZE, "not a protein change"),
    ],
)
def test_stops(matcher, gene, text, status, message):
    result = norm(matcher, gene, text)
    assert isinstance(result, Stop) and result.status is status and message in result.message


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("lung adenocarcinoma", ("Lung Adenocarcinoma", DiseaseContext.NSCLC_SUBTYPE)),
        ("Non-small cell lung cancer", ("Lung Non-small Cell Carcinoma", DiseaseContext.NSCLC)),
        ("LUAD", ("Lung Adenocarcinoma", DiseaseContext.NSCLC_SUBTYPE)),
    ],
)
def test_cancer_synonyms(matcher, text, expected):
    assert normalize_cancer(text, matcher.cancers) == expected


@pytest.mark.parametrize(
    ("text", "status"),
    [
        (None, Status.CONTEXT_REQUIRED),
        ("lung cancer", Status.CONTEXT_REQUIRED),
        ("melanoma", Status.OUTSIDE_SCOPE),
    ],
)
def test_cancer_stops(matcher, text, status):
    result = normalize_cancer(text, matcher.cancers)
    assert isinstance(result, Stop) and result.status is status


def test_every_in_scope_category_has_a_rule(matcher, used):
    uncategorized = [
        u for u in matcher.catalog.uncategorized if int(re.search(r"variant (\d+)", u)[1]) in used
    ]
    assert uncategorized == []


def test_round_trip_over_civic_hgvs(matcher, used):
    """Each in-scope variant, normalized from CIViC's 3-letter HGVS, links back to itself."""
    rows = {int(v["variant_id"]): v for v in read_tsv(SNAPSHOT / "raw" / "VariantSummaries.tsv")}
    checked, failures = 0, []
    for vid in used:
        allele, row = matcher.catalog.alleles[vid], rows[vid]
        if (
            allele.form != "change"
            or row["feature_name"] not in REFSEQ_PROTEINS
            or vid in KNOWN_BAD_HGVS
        ):
            continue
        m = re.search(
            re.escape(REFSEQ_PROTEINS[row["feature_name"]]) + r":(p\.[^,]+)",
            row["hgvs_descriptions"],
        )
        if not m:
            continue
        result = norm(matcher, row["feature_name"], m[1])
        checked += 1
        if (
            isinstance(result, Stop)
            or matcher.catalog.canonical_id(result.allele.variant_id or 0) != vid
        ):
            failures.append((vid, m[1], result))
    assert checked >= 85 and failures == []


def test_exon_maps_agree_with_civic_coordinates(matcher, used):
    """Our codon → genomic mapping lands on CIViC's coordinates for each in-scope variant."""
    rows = {int(v["variant_id"]): v for v in read_tsv(SNAPSHOT / "raw" / "VariantSummaries.tsv")}
    checked, mismatches = 0, []
    for vid in used:
        allele = matcher.catalog.alleles[vid]
        if (
            allele.form != "change"
            or allele.gene not in matcher.proteins
            or allele.name in SHIFTED_INSERTIONS
        ):
            continue
        try:
            lo, hi = int(rows[vid]["start"]), int(rows[vid]["stop"])
        except ValueError:
            continue
        protein = matcher.proteins[allele.gene]
        span = set().union(
            *(protein.codon_positions(c) for c in range(allele.change.start, allele.change.end + 1))
        )
        checked += 1
        if not span & set(range(lo, hi + 1)):
            mismatches.append(allele.name)
    assert checked >= 100 and mismatches == []


# ---- v3 (Plan 08) ----


@pytest.mark.parametrize(
    ("gene", "text", "marker"),
    [
        ("ALK", "ALK rearranged? (FISH equivocal)", "?"),
        ("EGFR", "possible exon 19 deletion", "possible"),
        ("KRAS", "G12C, suspected", "suspected"),
        ("ALK", "fusion cannot be excluded", "cannot be excluded"),
        ("BRAF", "V600E (equivocal IHC)", "equivocal"),
    ],
)
def test_unconfirmed_findings_stop_before_any_clean_up(matcher, gene, text, marker):
    result = norm(matcher, gene, text)
    assert isinstance(result, Stop) and result.status is Status.CANNOT_NORMALIZE
    assert f"({marker!r})" in result.message and "confirmed result" in result.message


@pytest.mark.parametrize(
    ("gene", "text", "canonical"),
    [
        ("ALK", "R1275Q (VUS)", "ALK R1275Q"),  # found, significance uncertain: not a marker
        ("EGFR", "T790M+", "EGFR T790M"),
        ("EGFR", "c.2303G>T (p.S768I)", "EGFR S768I"),
        ("KRAS", "c.35G>C p.G12A", "KRAS G12A"),
        ("KRAS", "p.G13D (c.38G>A)", "KRAS G13D"),
        ("EGFR", "ex19del (E746_A750del)", "EGFR E746_A750del"),
        ("BRAF", "D594G (class III)", "BRAF D594G"),
        ("KRAS", "G12S mutation", "KRAS G12S"),
        ("KRAS", "G12R mut", "KRAS G12R"),
        ("EGFR", "A763_Y764insFQEA (exon 20)", "EGFR A763_Y764insFQEA"),
    ],
)
def test_clean_up_reads_what_researchers_type(matcher, gene, text, canonical):
    result = norm(matcher, gene, text)
    assert not isinstance(result, Stop), result
    assert result.canonical == canonical


def test_rearrangement_wordings_agree(matcher):
    names = {
        norm(matcher, "ALK", t).canonical
        for t in (
            "rearranged",
            "ALK rearrangement",
            "ALK rearrangement, FISH break-apart positive, partner not identified",
            "fusion",
        )
    }
    assert names == {"v::ALK Fusion"}


@pytest.mark.parametrize(
    "text", ["EML4::ALK e6::e20", "EML4-ALK v3", "EML4-ALK v3 (E6;A20)", "EML4-ALK E6;A20"]
)
def test_breakpoint_notations_reach_the_civic_variant(matcher, text):
    result = norm(matcher, "ALK", text)
    assert result.canonical == "EML4::ALK e6::e20" and result.note is None
    assert "EML4::ALK Fusion" in result.containing and "v::ALK Fusion" in result.containing


def test_prose_exon_pair_is_a_breakpoint(matcher):
    result = norm(matcher, "EGFR", "EGFR-RAD51 fusion (EGFR exon 24 / RAD51 exon 4)")
    assert result.canonical == "EGFR::RAD51 e24::e4"


def test_unknown_breakpoint_falls_back_with_a_note(matcher):
    result = norm(matcher, "ALK", "EML4-ALK v4")
    assert result.canonical == "EML4::ALK Fusion"
    assert "not in the snapshot" in result.note
