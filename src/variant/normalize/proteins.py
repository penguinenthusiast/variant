"""Reference proteins (data/reference/proteins/*.json), used to check stated residues."""

import json
from dataclasses import dataclass
from pathlib import Path

from variant.normalize.hgvs import Kind, ProteinChange


@dataclass(frozen=True)
class ReferenceProtein:
    gene: str
    transcript: str
    sequence: str
    strand: int = 1
    exons: tuple[dict, ...] = ()

    def codon_positions(self, codon: int) -> set[int]:
        """Genomic (GRCh37) positions of the three nucleotides of a codon, from the exon map."""
        wanted = range(3 * codon - 2, 3 * codon + 1)  # 1-based CDS positions
        positions = set()
        for exon in self.exons:
            if "cds_start" not in exon:
                continue
            for cds in wanted:
                if exon["cds_start"] <= cds <= exon["cds_end"]:
                    offset = cds - exon["cds_start"]
                    if self.strand > 0:
                        positions.add(exon["cds_genomic_start"] + offset)
                    else:
                        positions.add(exon["cds_genomic_end"] - offset)
        return positions

    def exon_of(self, codon: int) -> int | None:
        for exon in self.exons:
            if exon.get("codon_start", 0) <= codon <= exon.get("codon_end", -1):
                return exon["exon"]
        return None

    def residue(self, position: int) -> str:
        return self.sequence[position - 1]

    def check(self, change: ProteinChange) -> str | None:
        """Return why the change contradicts the reference, or None if it is consistent."""
        n = len(self.sequence)
        if change.end > n:
            return (
                f"{self.gene} has {n} residues on {self.transcript}; "
                f"position {change.end} is past the end"
            )
        for position, stated in ((change.start, change.ref_start), (change.end, change.ref_end)):
            actual = self.residue(position)
            if stated != actual:
                return (
                    f"{self.gene} position {position} is {actual} on {self.transcript}, "
                    f"not {stated}"
                )
        if change.stated_sequence:
            expected = self.sequence[change.start - 1 : change.end]
            if change.stated_sequence != expected:
                return (
                    f"{change.kind} sequence {change.stated_sequence} does not match the reference "
                    f"{expected} at {change.start}-{change.end}"
                )
        if change.kind is Kind.INSERTION and change.end != change.start + 1:
            return "an insertion must sit between adjacent residues"
        return None


def load_proteins(folder: Path) -> dict[str, ReferenceProtein]:
    proteins = {}
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        proteins[data["gene"]] = ReferenceProtein(
            data["gene"], data["transcript"], data["sequence"], data["strand"], tuple(data["exons"])
        )
    return proteins
