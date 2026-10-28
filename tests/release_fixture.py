"""A tiny, hand-made CIViC release covering every case the snapshot build must handle.

Fourteen evidence rows: every profile shape (single, AND, OR, nested, NOT, a name with parentheses),
a fusion, an alias, a disease without a DOID, a flagged record, and one row for each drop reason.
"""

import csv
import io
import shutil
from datetime import date
from pathlib import Path

from variant.snapshot.download import pull

REAL_REFERENCE = Path(__file__).resolve().parents[1] / "data" / "reference"
RELEASE = date(2026, 10, 1)

FEATURES = [
    # feature_id, feature_type, name, five_prime_gene_name, three_prime_gene_name
    (1, "Gene", "EGFR", "", ""),
    (2, "Gene", "KRAS", "", ""),
    (3, "Gene", "BRAF", "", ""),
    (4, "Gene", "ALK", "", ""),
    (5, "Gene", "MET", "", ""),
    (6, "Fusion", "EML4::ALK", "EML4", "ALK"),
    (7, "Gene", "TP53", "", ""),
]
VARIANTS = [
    # variant_id, feature_id, variant
    (10, 1, "L858R"),
    (11, 1, "T790M"),
    (12, 1, "Exon 19 Deletion"),
    (13, 1, "Exon 19 del"),
    (20, 2, "Mutation"),
    (30, 3, "V600E"),
    (31, 3, "V600K"),
    (32, 3, "Amplification"),
    (40, 4, "Alternative Transcript (ATI)"),
    (50, 5, "Amplification"),
    (60, 6, "e6::e20"),
    (70, 7, "R175H"),
]
PROFILES = {
    100: ("EGFR L858R", [10]),
    101: ("EGFR L858R AND EGFR T790M", [10, 11]),
    102: ("EGFR Exon 19 del AND EGFR T790M", [13, 11]),
    103: ("BRAF Amplification AND ( BRAF V600E OR BRAF V600K )", [32, 30, 31]),
    104: ("ALK Alternative Transcript (ATI)", [40]),
    105: ("MET Amplification AND NOT KRAS Mutation", [50, 20]),
    106: ("EML4::ALK e6::e20", [60]),
    107: ("TP53 R175H", [70]),
    108: ("EGFR L858R OR EGFR Exon 19 Deletion", [10, 12]),
}
EVIDENCE = [
    # eid, profile, disease, doid, type, direction, level, significance, therapies, rating, flagged
    (
        1,
        100,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Predictive",
        "Supports",
        "A",
        "Sensitivity/Response",
        "Erlotinib",
        "5",
        "false",
    ),
    (
        2,
        100,
        "Lung Small Cell Carcinoma",
        "5409",
        "Predictive",
        "Supports",
        "D",
        "Sensitivity/Response",
        "Erlotinib",
        "2",
        "false",
    ),
    (
        3,
        101,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Predictive",
        "Supports",
        "A",
        "Sensitivity/Response",
        "Osimertinib",
        "4",
        "false",
    ),
    (
        4,
        102,
        "Lung Adenocarcinoma",
        "3910",
        "Predictive",
        "Supports",
        "C",
        "Sensitivity/Response",
        "Osimertinib",
        "3",
        "false",
    ),
    (
        5,
        103,
        "Melanoma",
        "1909",
        "Predictive",
        "Supports",
        "B",
        "Resistance",
        "Vemurafenib,Dabrafenib",
        "2",
        "false",
    ),
    (
        6,
        104,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Prognostic",
        "Supports",
        "B",
        "Poor Outcome",
        "",
        "3",
        "false",
    ),
    (
        7,
        105,
        "Colorectal Cancer",
        "9256",
        "Predictive",
        "Supports",
        "C",
        "Resistance",
        "Panitumumab",
        "3",
        "false",
    ),
    (
        8,
        106,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Predictive",
        "Supports",
        "C",
        "Sensitivity/Response",
        "Crizotinib",
        "3",
        "true",
    ),
    (
        9,
        107,
        "Breast Cancer",
        "1612",
        "Predictive",
        "Supports",
        "B",
        "Resistance",
        "Tamoxifen",
        "3",
        "false",
    ),
    (
        10,
        100,
        "Solid Tumor",
        "",
        "Predictive",
        "Supports",
        "D",
        "Sensitivity/Response",
        "Erlotinib",
        "",
        "false",
    ),
    (
        11,
        100,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Diagnostic",
        "Supports",
        "B",
        "Positive",
        "",
        "3",
        "false",
    ),
    (
        12,
        101,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Predictive",
        "Supports",
        "B",
        "Resistance",
        "Osimertinib",
        "3",
        "false",
    ),
    (
        13,
        108,
        "Lung Non-small Cell Carcinoma",
        "3908",
        "Predictive",
        "Supports",
        "B",
        "Sensitivity/Response",
        "Gefitinib",
        "4",
        "false",
    ),
    (
        14,
        106,
        "Lung Cancer",
        "1324",
        "Predictive",
        "Supports",
        "B",
        "Sensitivity/Response",
        "Alectinib",
        "4",
        "false",
    ),
]
IN_SCOPE = [1, 2, 3, 4, 5, 6, 8, 10, 12, 13, 14]


def _tsv(header: list[str], rows: list[list[object]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def release_files(evidence: list[tuple] = EVIDENCE, profiles: dict = PROFILES) -> dict[str, str]:
    """TSV text per release file, keyed by the file stem used in release URLs."""
    feature_names = {f[0]: f[2] for f in FEATURES}
    return {
        "ClinicalEvidenceSummaries": _tsv(
            [
                "molecular_profile",
                "molecular_profile_id",
                "disease",
                "doid",
                "therapies",
                "therapy_interaction_type",
                "evidence_type",
                "evidence_direction",
                "evidence_level",
                "significance",
                "citation_id",
                "source_type",
                "nct_ids",
                "rating",
                "evidence_status",
                "evidence_id",
                "variant_origin",
                "last_review_date",
                "evidence_civic_url",
                "is_flagged",
            ],
            [
                [
                    profiles[p][0],
                    p,
                    dis,
                    doid,
                    ther,
                    "Combination" if "," in ther else "",
                    typ,
                    direction,
                    lvl,
                    sig,
                    f"{3000 + eid}",
                    "PubMed",
                    "",
                    rating,
                    "accepted",
                    eid,
                    "Somatic",
                    "2026-01-01",
                    f"https://civicdb.org/links/evidence_items/{eid}",
                    flag,
                ]
                for eid, p, dis, doid, typ, direction, lvl, sig, ther, rating, flag in evidence
            ],
        ),
        "MolecularProfileSummaries": _tsv(
            ["name", "molecular_profile_id", "variant_ids"],
            [[name, pid, ",".join(str(v) for v in vids)] for pid, (name, vids) in profiles.items()],
        ),
        "VariantSummaries": _tsv(
            ["variant_id", "feature_type", "feature_id", "feature_name", "variant", "gene"],
            [
                [
                    vid,
                    FEATURES[fid - 1][1],
                    fid,
                    feature_names[fid],
                    name,
                    feature_names[fid] if FEATURES[fid - 1][1] == "Gene" else "",
                ]
                for vid, fid, name in VARIANTS
            ],
        ),
        "FeatureSummaries": _tsv(
            ["feature_id", "feature_type", "name", "five_prime_gene_name", "three_prime_gene_name"],
            [list(f) for f in FEATURES],
        ),
    }


def fake_opener(files: dict[str, str]):
    """An opener for download.pull that serves release files from memory instead of the network."""

    def opener(url: str):
        stem = url.rsplit("/", 1)[1].removesuffix(".tsv").split("-", 3)[3]
        return io.BytesIO(files[stem].encode("utf-8"))

    return opener


def make_snapshot(root: Path, files: dict[str, str] | None = None) -> Path:
    snapshot = root / "snapshots" / RELEASE.isoformat()
    pull(snapshot, RELEASE, opener=fake_opener(files or release_files()))
    return snapshot


def make_reference(root: Path) -> Path:
    """The real reference files, with a fixture alias (13 'Exon 19 del' → 12 'Exon 19 Deletion')."""
    reference = root / "reference"
    reference.mkdir(parents=True)
    for name in ("disease_context.yaml", "variant_categories.yaml", "cancer_synonyms.yaml"):
        shutil.copy(REAL_REFERENCE / name, reference)
    shutil.copytree(REAL_REFERENCE / "proteins", reference / "proteins")
    (reference / "variant_aliases.yaml").write_text(
        "schema_version: 1\naliases:\n  - {gene: EGFR, alias_id: 13, alias_name: Exon 19 del, "
        "canonical_id: 12, canonical_name: Exon 19 Deletion, reviewed: fixture}\n"
    )
    return reference
