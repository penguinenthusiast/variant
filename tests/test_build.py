"""Pull and build on the fixture release: scope, joins, aliases, determinism, failure modes."""

from datetime import date

import pytest
from release_fixture import (
    EVIDENCE,
    IN_SCOPE,
    PROFILES,
    RELEASE,
    make_reference,
    make_snapshot,
    release_files,
)

from variant.snapshot.build import BuildError, build, load_dropped, load_evidence, write
from variant.snapshot.download import pull, read_manifest, release_name
from variant.snapshot.records import DiseaseContext, Leaf, Significance


@pytest.fixture
def built(tmp_path):
    snapshot, reference = make_snapshot(tmp_path), make_reference(tmp_path)
    write(snapshot, build(snapshot, reference))
    return snapshot


# Pull


def test_pull_records_rows_and_checksums(tmp_path):
    manifest = read_manifest(make_snapshot(tmp_path))
    assert manifest["release"] == "01-Oct-2026"
    files = manifest["files"]
    assert files["ClinicalEvidenceSummaries.tsv"]["rows"] == len(EVIDENCE)
    assert all(len(meta["sha256"]) == 64 for meta in files.values())


def test_pull_never_overwrites(tmp_path):
    snapshot = make_snapshot(tmp_path)
    with pytest.raises(FileExistsError):
        pull(snapshot, RELEASE)


def test_release_must_be_first_of_month():
    with pytest.raises(ValueError, match="1st of the month"):
        release_name(date(2026, 10, 2))


# Scope filter and joins


def test_scope_and_drop_reasons(built):
    evidence, dropped = load_evidence(built), load_dropped(built)
    assert sorted(evidence) == IN_SCOPE
    assert {eid: d.reason for eid, d in dropped.items()} == {
        7: "negated_only",  # MET AND NOT KRAS: KRAS is the only v1 gene, and it's negated
        9: "gene",  # TP53
        11: "evidence_type",  # diagnostic
    }


def test_fusion_partner_counts_as_gene(built):
    record = load_evidence(built)[8]
    assert record.genes == ["ALK"]
    assert record.flagged is True


def test_alias_maps_to_canonical_variant(built):
    record = load_evidence(built)[4]
    assert record.variant_ids == [11, 12]  # 13 "Exon 19 del" → 12 "Exon 19 Deletion"
    leaf_ids = {leaf.name: leaf.variant_id for leaf in record.profile_tree.args}
    assert leaf_ids == {"EGFR Exon 19 del": 12, "EGFR T790M": 11}
    assert read_manifest(built)["build"]["aliases_applied"] == 1


def test_disease_contexts(built):
    evidence = load_evidence(built)
    assert evidence[1].disease_context is DiseaseContext.NSCLC
    assert evidence[4].disease_context is DiseaseContext.NSCLC_SUBTYPE
    assert evidence[2].disease_context is DiseaseContext.OTHER  # small cell lung cancer
    assert evidence[10].disease_context is DiseaseContext.BROADER  # Solid Tumor, no DOID
    assert evidence[10].doid is None and evidence[10].rating is None
    assert evidence[14].disease_context is DiseaseContext.BROADER  # Lung Cancer


def test_vocabulary_and_lists(built):
    evidence = load_evidence(built)
    assert evidence[6].significance is Significance.POOR_OUTCOME and evidence[6].therapies == []
    assert evidence[5].therapies == ["Vemurafenib", "Dabrafenib"]
    assert evidence[5].therapy_interaction == "Combination"


def test_parenthesised_name_is_one_variant(built):
    tree = load_evidence(built)[6].profile_tree
    assert isinstance(tree, Leaf) and tree.name == "ALK Alternative Transcript (ATI)"


# Determinism and integrity


def test_build_is_byte_identical_when_rerun(tmp_path):
    snapshot, reference = make_snapshot(tmp_path), make_reference(tmp_path)
    outputs = []
    for _ in range(2):
        write(snapshot, build(snapshot, reference))
        outputs.append(
            [
                (snapshot / n).read_bytes()
                for n in ("evidence.jsonl", "dropped.jsonl", "manifest.json")
            ]
        )
    assert outputs[0] == outputs[1]


def test_changed_raw_file_fails_checksum(tmp_path):
    snapshot, reference = make_snapshot(tmp_path), make_reference(tmp_path)
    raw = snapshot / "raw" / "VariantSummaries.tsv"
    raw.write_bytes(raw.read_bytes() + b"\n")
    with pytest.raises(BuildError) as exc:
        build(snapshot, reference)
    assert "checksum does not match" in exc.value.problems[0]


# Failure modes: the build stops instead of guessing


def build_problems(tmp_path, files):
    snapshot, reference = make_snapshot(tmp_path, files), make_reference(tmp_path)
    with pytest.raises(BuildError) as exc:
        build(snapshot, reference)
    return exc.value.problems


def test_unmapped_lung_disease_stops_the_build(tmp_path):
    rows = [
        (*r[:2], "Lung Mucoepidermoid Carcinoma", "0050932", *r[4:]) if r[0] == 1 else r
        for r in EVIDENCE
    ]
    problems = build_problems(tmp_path, release_files(evidence=rows))
    assert problems == [
        "EID 1: lung disease 'Lung Mucoepidermoid Carcinoma' (DOID 0050932) is not in "
        "disease_context.yaml; decide its context before building"
    ]


def test_profile_that_disagrees_with_its_variant_ids_stops_the_build(tmp_path):
    profiles = {**PROFILES, 100: ("EGFR L858Q", [10])}
    problems = build_problems(tmp_path, release_files(profiles=profiles))
    assert all("does not match its variant IDs" in p for p in problems)
    assert (
        len(problems) == 3
    )  # EIDs 1, 2 and 10; EID 11 also uses it but is dropped as diagnostic first


def test_unknown_vocabulary_value_stops_the_build(tmp_path):
    rows = [(*r[:7], "Sensitivity", *r[8:]) if r[0] == 1 else r for r in EVIDENCE]
    assert build_problems(tmp_path, release_files(evidence=rows)) == [
        "EID 1: unknown vocabulary value 'Sensitivity'"
    ]
