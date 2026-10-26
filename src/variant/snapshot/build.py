"""Build the in-scope evidence table from a pulled release (Plan 02, data-processing steps 3–9).

raw/ → checksum check → join (record → profile → variants → features) → profile parser
     → scope filter → disease context → vocabulary + aliases → evidence.jsonl + dropped.jsonl

The build is all-or-nothing: any record it can't interpret (an unparseable profile, a leaf that
doesn't match the profile's variant IDs, an unknown vocabulary value, an unmapped lung disease)
is collected into a BuildError and nothing is written. Running it twice gives identical files.
"""

import csv
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from variant.snapshot.diseases import DiseaseMap, UnmappedLungDisease
from variant.snapshot.download import read_manifest, sha256, write_manifest
from variant.snapshot.profiles import (
    ProfileParseError,
    leaves,
    map_leaves,
    parse_profile,
    positive_leaves,
)
from variant.snapshot.records import (
    DIRECTIONS,
    EVIDENCE_TYPES,
    SIGNIFICANCE,
    DroppedRecord,
    EvidenceRecord,
)

V1_GENES = frozenset({"EGFR", "KRAS", "BRAF", "ALK"})


class BuildError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__(f"{len(problems)} problem(s) stopped the build")


@dataclass
class BuildResult:
    records: list[EvidenceRecord] = field(default_factory=list)
    dropped: list[DroppedRecord] = field(default_factory=list)
    aliases_applied: int = 0

    def counts(self, total_rows: int) -> dict[str, Any]:
        genes = Counter(g for r in self.records for g in r.genes)
        contexts = Counter(r.disease_context.value for r in self.records)
        return {
            "total_records": total_rows,
            "in_scope": len(self.records),
            "dropped": dict(sorted(Counter(d.reason for d in self.dropped).items())),
            "in_scope_by_gene": dict(sorted(genes.items())),
            "in_scope_by_context": dict(sorted(contexts.items())),
            "flagged": sum(r.flagged for r in self.records),
            "aliases_applied": self.aliases_applied,
        }


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def load_aliases(path: Path) -> dict[int, int]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {int(a["alias_id"]): int(a["canonical_id"]) for a in data.get("aliases") or []}


def verify_checksums(snapshot_dir: Path) -> list[str]:
    problems = []
    for name, meta in read_manifest(snapshot_dir)["files"].items():
        path = snapshot_dir / "raw" / name
        if not path.exists():
            problems.append(f"raw/{name}: missing")
        elif sha256(path) != meta["sha256"]:
            problems.append(
                f"raw/{name}: checksum does not match manifest.json; the file has changed"
            )
    return problems


class _Release:
    """The four release tables, indexed for the join."""

    def __init__(self, raw: Path):
        self.evidence = read_tsv(raw / "ClinicalEvidenceSummaries.tsv")
        self.variants = {int(v["variant_id"]): v for v in read_tsv(raw / "VariantSummaries.tsv")}
        self.features = {int(f["feature_id"]): f for f in read_tsv(raw / "FeatureSummaries.tsv")}
        self.profile_variants = {
            int(m["molecular_profile_id"]): [
                int(x) for x in m["variant_ids"].split(",") if x.strip()
            ]
            for m in read_tsv(raw / "MolecularProfileSummaries.tsv")
        }

    def genes(self, variant_id: int) -> set[str]:
        """Genes a variant belongs to; for a fusion, both partner genes when known."""
        variant = self.variants[variant_id]
        if variant["feature_type"] == "Fusion":
            feature = self.features.get(int(variant["feature_id"]), {})
            names = (feature.get("five_prime_gene_name"), feature.get("three_prime_gene_name"))
            return {n for n in names if n}
        if variant["feature_type"] == "Gene":
            return {variant["feature_name"]}
        return set()

    def display_name(self, variant_id: int) -> str:
        """How the variant is written inside profile names, e.g. "EGFR L858R"."""
        variant = self.variants[variant_id]
        return f"{variant['feature_name']} {variant['variant']}"


def build(snapshot_dir: Path, reference_dir: Path) -> BuildResult:
    if problems := verify_checksums(snapshot_dir):
        raise BuildError(problems)
    release = _Release(snapshot_dir / "raw")
    aliases = load_aliases(reference_dir / "variant_aliases.yaml")
    diseases = DiseaseMap.load(reference_dir / "disease_context.yaml")

    result, problems = BuildResult(), []
    for row in sorted(release.evidence, key=lambda r: int(r["evidence_id"])):
        eid = int(row["evidence_id"])
        try:
            outcome = _process(row, eid, release, aliases, diseases)
        except (ProfileParseError, UnmappedLungDisease, _RowError) as exc:
            problems.append(f"EID {eid}: {exc}")
            continue
        if isinstance(outcome, DroppedRecord):
            result.dropped.append(outcome)
        else:
            record, alias_hits = outcome
            result.records.append(record)
            result.aliases_applied += alias_hits
    if problems:
        raise BuildError(problems)
    return result


class _RowError(ValueError):
    pass


def _process(
    row: dict[str, str], eid: int, release: _Release, aliases: dict[int, int], diseases: DiseaseMap
) -> DroppedRecord | tuple[EvidenceRecord, int]:
    if row["evidence_type"] not in EVIDENCE_TYPES:
        return DroppedRecord(eid=eid, reason="evidence_type", detail=row["evidence_type"])

    profile_id = int(row["molecular_profile_id"])
    variant_ids = release.profile_variants.get(profile_id)
    if not variant_ids:
        raise _RowError(f"profile {profile_id} has no variants in MolecularProfileSummaries.tsv")
    missing = [v for v in variant_ids if v not in release.variants]
    if missing:
        raise _RowError(
            f"profile {profile_id} lists variants {missing} absent from VariantSummaries.tsv"
        )
    all_genes = set().union(*(release.genes(v) for v in variant_ids))
    if not all_genes & V1_GENES:
        return DroppedRecord(eid=eid, reason="gene", detail=",".join(sorted(all_genes)) or "none")

    tree = parse_profile(row["molecular_profile"])
    by_name = {release.display_name(v): v for v in variant_ids}
    leaf_names = [leaf.name for leaf in leaves(tree)]
    unknown = [n for n in leaf_names if n not in by_name]
    if unknown or set(by_name) != set(leaf_names):
        raise _RowError(
            f"profile {row['molecular_profile']!r} does not match its variant IDs "
            f"(unmatched leaves {unknown}, variants {sorted(by_name)})"
        )
    positive_genes = set().union(
        *(release.genes(by_name[leaf.name]) for leaf in positive_leaves(tree))
    )
    v1 = sorted(positive_genes & V1_GENES)
    if not v1:
        return DroppedRecord(eid=eid, reason="negated_only", detail=row["molecular_profile"])

    canonical = {name: aliases.get(vid, vid) for name, vid in by_name.items()}
    alias_hits = sum(1 for vid in by_name.values() if vid in aliases)
    doid = row["doid"].strip() or None
    try:
        significance = SIGNIFICANCE[row["significance"]]
        direction = DIRECTIONS[row["evidence_direction"]]
    except KeyError as exc:
        raise _RowError(f"unknown vocabulary value {exc.args[0]!r}") from None

    record = EvidenceRecord(
        eid=eid,
        civic_url=row["evidence_civic_url"],
        last_review_date=row["last_review_date"],
        flagged=row["is_flagged"].strip().lower() == "true",
        variant_origin=row["variant_origin"],
        profile_id=profile_id,
        profile_name=row["molecular_profile"],
        profile_tree=map_leaves(tree, canonical),
        variant_ids=sorted(set(canonical.values())),
        genes=v1,
        disease=row["disease"],
        doid=doid,
        disease_context=diseases.classify(row["disease"], doid),
        evidence_type=EVIDENCE_TYPES[row["evidence_type"]],
        significance=significance,
        direction=direction,
        level=row["evidence_level"],
        rating=int(row["rating"]) if row["rating"].strip() else None,
        therapies=_split(row["therapies"]),
        therapy_interaction=row["therapy_interaction_type"].strip() or None,
        source_type=row["source_type"],
        citation_id=row["citation_id"],
        nct_ids=_split(row["nct_ids"]),
    )
    return record, alias_hits


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def write(snapshot_dir: Path, result: BuildResult) -> dict[str, Any]:
    """Write evidence.jsonl, dropped.jsonl and the manifest's build section; return the counts."""
    _write_jsonl(snapshot_dir / "evidence.jsonl", result.records)
    _write_jsonl(snapshot_dir / "dropped.jsonl", result.dropped)
    manifest = read_manifest(snapshot_dir)
    total = manifest["files"]["ClinicalEvidenceSummaries.tsv"]["rows"]
    manifest["build"] = result.counts(total)
    write_manifest(snapshot_dir, manifest)
    return manifest["build"]


def _write_jsonl(path: Path, items: list[Any]) -> None:
    lines = [item.model_dump_json(exclude_none=False) for item in items]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_evidence(snapshot_dir: Path) -> dict[int, EvidenceRecord]:
    return {r.eid: r for r in _read_jsonl(snapshot_dir / "evidence.jsonl", EvidenceRecord)}


def load_dropped(snapshot_dir: Path) -> dict[int, DroppedRecord]:
    return {d.eid: d for d in _read_jsonl(snapshot_dir / "dropped.jsonl", DroppedRecord)}


def _read_jsonl[M: (EvidenceRecord, DroppedRecord)](path: Path, model: type[M]) -> list[M]:
    text = path.read_text(encoding="utf-8")
    return [model.model_validate_json(line) for line in text.splitlines() if line.strip()]
