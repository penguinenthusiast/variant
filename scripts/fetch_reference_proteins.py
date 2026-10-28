"""Fetch reference protein sequences and exon maps for the four v1 genes (Plan 03, decision D1).

Uses the Ensembl GRCh37 REST API for the transcripts CIViC names in VariantSummaries.tsv, so
protein positions and genomic coordinates agree with CIViC's. Writes one JSON file per gene to
data/reference/proteins/. Run once; the output is committed and read offline afterwards.

    uv run python scripts/fetch_reference_proteins.py
"""

import hashlib
import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

API = "https://grch37.rest.ensembl.org"
TRANSCRIPTS = {
    "EGFR": "ENST00000275493",
    "KRAS": "ENST00000256078",
    "BRAF": "ENST00000288602",
    "ALK": "ENST00000389048",
}
# Residues every caller relies on; a mismatch means the wrong transcript was fetched.
SPOT_CHECKS = {
    "EGFR": {719: "G", 790: "T", 858: "L", 746: "E", 763: "A"},
    "KRAS": {12: "G", 13: "G", 61: "Q", 146: "A"},
    "BRAF": {469: "G", 600: "V"},
    "ALK": {1171: "I", 1174: "F", 1202: "G", 1275: "R"},
}
OUT = Path(__file__).resolve().parents[1] / "data" / "reference" / "proteins"


def get(path: str, content_type: str) -> bytes:
    request = urllib.request.Request(f"{API}{path}", headers={"Content-Type": content_type})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def exon_map(lookup: dict) -> list[dict]:
    """Per exon: genomic span, and which CDS nucleotides and codons it carries (1-based)."""
    strand = lookup["strand"]
    cds_lo, cds_hi = lookup["Translation"]["start"], lookup["Translation"]["end"]
    exons = sorted(lookup["Exon"], key=lambda e: e["start"], reverse=strand < 0)
    rows, cds_done = [], 0
    for number, exon in enumerate(exons, start=1):
        lo, hi = max(exon["start"], cds_lo), min(exon["end"], cds_hi)
        row = {"exon": number, "id": exon["id"], "start": exon["start"], "end": exon["end"]}
        if lo <= hi:
            length = hi - lo + 1
            row.update(
                cds_start=cds_done + 1,
                cds_end=cds_done + length,
                cds_genomic_start=lo,
                cds_genomic_end=hi,
                codon_start=cds_done // 3 + 1,
                codon_end=(cds_done + length - 1) // 3 + 1,
            )
            cds_done += length
        rows.append(row)
    return rows


def fetch(gene: str, transcript: str) -> dict:
    lookup = json.loads(get(f"/lookup/id/{transcript}?expand=1", "application/json"))
    sequence = get(f"/sequence/id/{transcript}?type=protein", "text/plain").decode().strip()
    for position, residue in SPOT_CHECKS[gene].items():
        if sequence[position - 1] != residue:
            raise SystemExit(
                f"{gene} {transcript}: residue {position} is "
                f"{sequence[position - 1]}, not {residue}"
            )
    exons = exon_map(lookup)
    cds_length = max(e.get("cds_end", 0) for e in exons)
    if cds_length != 3 * (len(sequence) + 1):  # CDS includes the stop codon
        raise SystemExit(
            f"{gene}: CDS length {cds_length} does not match protein length {len(sequence)}"
        )
    return {
        "schema_version": 1,
        "gene": gene,
        "assembly": "GRCh37",
        "transcript": f"{lookup['id']}.{lookup['version']}",
        "protein": lookup["Translation"]["id"],
        "chromosome": lookup["seq_region_name"],
        "strand": lookup["strand"],
        "length": len(sequence),
        "sequence": sequence,
        "sequence_sha256": hashlib.sha256(sequence.encode()).hexdigest(),
        "exons": exons,
        "source": (
            f"{API}/lookup/id/{transcript}?expand=1 and /sequence/id/{transcript}?type=protein"
        ),
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for gene, transcript in TRANSCRIPTS.items():
        data = fetch(gene, transcript)
        (OUT / f"{gene}.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        coding = [e for e in data["exons"] if "codon_start" in e]
        print(f"{gene}: {data['transcript']} {data['length']} aa, {len(coding)} coding exons")


if __name__ == "__main__":
    main()
