"""Alleles and the CIViC variant catalog: what each variant is, and what contains what (Plan 03).

An Allele is one alteration in a comparable form, whether it came from a case or from a CIViC
variant. It is one of:

    change    a specific protein change (L858R, E746_A750del, A763_Y764insFQEA)
    category  a group of changes defined by a rule in variant_categories.yaml
              (KRAS G12, Exon 19 Deletion)
    fusion    a gene fusion, with 5' and 3' partners and an optional breakpoint
    never     a non-sequence alteration (amplification, expression, wildtype): contains nothing
    foreign   a variant in a gene outside v1 (e.g. TSC1 in an AND profile)
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from variant.normalize.hgvs import Kind, ProteinChange
from variant.normalize.proteins import ReferenceProtein
from variant.snapshot.build import load_aliases, read_tsv

V1_GENES = ("EGFR", "KRAS", "BRAF", "ALK")
SEQUENCE_KINDS = frozenset(Kind)
CODON_KINDS = frozenset({Kind.SUBSTITUTION, Kind.NONSENSE})
# Shorthands usable in a rule's "exclude" list.
SHORTHAND = {"exon19_deletion": ("EGFR", 133), "exon20_insertion": ("EGFR", 726)}


class CatalogError(ValueError):
    pass


@dataclass(frozen=True)
class CategoryRule:
    gene: str
    name: str
    codons: frozenset[int]
    kinds: frozenset[Kind]
    net: str | None = None  # "shorter" or "longer": required net length change
    exclude: tuple[str, ...] = ()

    def admits(self, change: ProteinChange) -> bool:
        if change.kind not in self.kinds:
            return False
        if not all(p in self.codons for p in range(change.start, change.end + 1)):
            return False
        if self.net == "shorter" and change.net_length_change >= 0:
            return False
        return not (self.net == "longer" and change.net_length_change <= 0)

    def covers(self, other: "CategoryRule") -> bool:
        return (
            other.codons <= self.codons
            and other.kinds <= self.kinds
            and (self.net is None or self.net == other.net)
        )


@dataclass(frozen=True)
class Fusion:
    five: str | None  # None = any partner ("v::ALK")
    three: str | None
    breakpoint: str | None = None  # None = any breakpoint ("Fusion")

    @property
    def name(self) -> str:
        base = f"{self.five or 'v'}::{self.three or 'v'}"
        return f"{base} {self.breakpoint}" if self.breakpoint else f"{base} Fusion"


@dataclass(frozen=True)
class Allele:
    form: str  # change | category | fusion | never | foreign
    genes: frozenset[str]
    name: str  # display name, e.g. "EGFR L858R"
    variant_id: int | None = None
    change: ProteinChange | None = None
    rule: CategoryRule | None = None
    fusion: Fusion | None = None

    @property
    def gene(self) -> str | None:
        return next(iter(self.genes)) if len(self.genes) == 1 else None


@dataclass
class Catalog:
    """Every CIViC variant the snapshot uses, as Alleles, plus indexes for linking case input."""

    alleles: dict[int, Allele] = field(default_factory=dict)
    by_change: dict[tuple[str, str], int] = field(default_factory=dict)
    by_fusion: dict[Fusion, int] = field(default_factory=dict)
    by_category_name: dict[tuple[str, str], int] = field(default_factory=dict)
    aliases: dict[int, int] = field(default_factory=dict)
    uncategorized: list[str] = field(default_factory=list)
    # (5' gene, 3' gene) → {lab name: CIViC breakpoint}, from fusion_breakpoints.yaml (Plan 08)
    breakpoint_names: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)

    def canonical_id(self, variant_id: int) -> int:
        return self.aliases.get(variant_id, variant_id)

    def get(self, variant_id: int) -> Allele:
        return self.alleles[self.canonical_id(variant_id)]

    def find_change(self, gene: str, change: ProteinChange) -> int | None:
        return self.by_change.get((gene, change.canonical))

    def find_category(self, gene: str, name: str) -> int | None:
        return self.by_category_name.get((gene, name.lower()))

    # --- containment -----------------------------------------------------------------------

    def excluded(self, rule: CategoryRule, member: Allele) -> bool:
        for item in rule.exclude:
            if item in SHORTHAND:
                gene, vid = SHORTHAND[item]
                inner = self.alleles.get(vid)
                if (
                    inner
                    and inner.rule
                    and self._contains_rule(inner.rule, member, check_excludes=False)
                ):
                    return True
                if member.variant_id == vid:
                    return True
            elif member.change and member.change.canonical == item:
                return True
        return False

    def _contains_rule(
        self, rule: CategoryRule, member: Allele, check_excludes: bool = True
    ) -> bool:
        if member.genes != {rule.gene}:
            return False
        if member.change is not None:
            inside = rule.admits(member.change)
        elif member.rule is not None:
            inside = rule.covers(member.rule) and member.rule != rule
        else:
            return False
        return inside and not (check_excludes and self.excluded(rule, member))

    def contains(self, container: Allele, member: Allele) -> bool:
        """True when container is a broader group that includes member (never for equal alleles)."""
        if container.rule is not None:
            return self._contains_rule(container.rule, member)
        if container.fusion is not None and member.fusion is not None:
            outer, inner = container.fusion, member.fusion
            if outer == inner or outer.three != inner.three:
                return False
            five_ok = outer.five is None or outer.five == inner.five
            break_ok = outer.breakpoint is None or outer.breakpoint == inner.breakpoint
            return five_ok and break_ok
        return False

    def same(self, a: Allele, b: Allele) -> bool:
        if a.variant_id is not None and b.variant_id is not None:
            return self.canonical_id(a.variant_id) == self.canonical_id(b.variant_id)
        if a.change is not None and b.change is not None:
            return a.genes == b.genes and a.change.canonical == b.change.canonical
        if a.fusion is not None and b.fusion is not None:
            return a.fusion == b.fusion
        return False

    def containing(self, member: Allele) -> list[Allele]:
        """Every catalog category or fusion group that contains member, most specific first."""
        found = [a for a in self.alleles.values() if self.contains(a, member)]
        return sorted(found, key=lambda a: (len(a.rule.codons) if a.rule else 0, a.name))


def load_catalog(snapshot: Path, reference: Path, proteins: dict[str, ReferenceProtein]) -> Catalog:
    from variant.normalize.hgvs import HgvsError, parse

    raw = snapshot / "raw"
    features = {int(f["feature_id"]): f for f in read_tsv(raw / "FeatureSummaries.tsv")}
    rules = _load_rules(reference / "variant_categories.yaml", proteins)
    catalog = Catalog(
        aliases=load_aliases(reference / "variant_aliases.yaml"),
        breakpoint_names=load_breakpoint_names(reference / "fusion_breakpoints.yaml"),
    )
    for row in read_tsv(raw / "VariantSummaries.tsv"):
        vid = int(row["variant_id"])
        feature, name = row["feature_name"], row["variant"]
        display = f"{feature} {name}"
        if row["feature_type"] == "Fusion":
            f = features.get(int(row["feature_id"]), {})
            five = f.get("five_prime_gene_name") or None
            three = f.get("three_prime_gene_name") or None
            fusion = Fusion(five, three, None if name == "Fusion" else name)
            allele = Allele(
                "fusion", frozenset(g for g in (five, three) if g), display, vid, fusion=fusion
            )
            catalog.by_fusion.setdefault(fusion, vid)
        elif row["feature_type"] == "Gene" and feature in V1_GENES:
            if vid in rules:
                rule, form, change = rules[vid]
                allele = Allele(form, frozenset({feature}), display, vid, change=change, rule=rule)
                if form == "category":
                    catalog.by_category_name[(feature, name.lower())] = vid
            else:
                try:
                    change = parse(name)
                except HgvsError:
                    if vid not in catalog.aliases:  # an alias resolves to its canonical variant
                        catalog.uncategorized.append(f"{display} (variant {vid})")
                    allele = Allele("never", frozenset({feature}), display, vid)
                else:
                    allele = Allele("change", frozenset({feature}), display, vid, change=change)
            if allele.change is not None:
                key = (feature, allele.change.canonical)
                # Prefer the canonical ID when an alias duplicates a change.
                if key not in catalog.by_change or vid not in catalog.aliases:
                    catalog.by_change[key] = catalog.canonical_id(vid)
        else:
            genes = frozenset({feature}) if row["feature_type"] == "Gene" else frozenset()
            allele = Allele("foreign", genes, display, vid)
        catalog.alleles[vid] = allele
    return catalog


def load_breakpoint_names(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        (f["five"], f["three"]): {k.lower(): v for k, v in f["variants"].items()}
        for f in data.get("fusions", [])
    }


def _load_rules(
    path: Path, proteins: dict[str, ReferenceProtein]
) -> dict[int, tuple[CategoryRule | None, str, ProteinChange | None]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    out: dict[int, tuple[CategoryRule | None, str, ProteinChange | None]] = {}
    for entry in data["categories"]:
        gene, name, rule = entry["gene"], entry["name"], entry["rule"]
        if rule == "never":
            out[entry["id"]] = (None, "never", None)
            continue
        if rule == "specific":
            kind = Kind(entry["kind"])
            protein = proteins[gene]
            start, end = entry["start"], entry["end"]
            change = ProteinChange(
                kind,
                start,
                end,
                protein.residue(start),
                protein.residue(end),
                alt=entry.get("alt", ""),
            )
            out[entry["id"]] = (None, "change", change)
            continue
        if rule == "codon":
            codons, kinds = frozenset(entry["codons"]), CODON_KINDS
        elif rule == "region":
            lo, hi = entry["codons"]
            codons, kinds = frozenset(range(lo, hi + 1)), frozenset(Kind(k) for k in entry["kinds"])
        elif rule == "gene_any":
            codons = frozenset(range(1, 5000)) - frozenset(entry.get("exclude_codons", []))
            kinds = SEQUENCE_KINDS
        else:
            raise CatalogError(f"unknown rule {rule!r} for {gene} {name}")
        category = CategoryRule(
            gene, name, codons, kinds, entry.get("net"), tuple(entry.get("exclude", []))
        )
        out[entry["id"]] = (category, "category", None)
    return out
