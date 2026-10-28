"""Normalize a case: alteration text → Alleles linked to CIViC, cancer text → disease context.

normalize_case() never raises for bad input. Anything it can't accept becomes a Stop with a status
from the label vocabulary (context_required, outside_scope, not_supported, cannot_normalize) and a
message saying exactly what failed.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from variant.cases import CaseFile, TherapyOutcome
from variant.labels import Status
from variant.normalize.catalog import V1_GENES, Allele, Catalog, Fusion
from variant.normalize.hgvs import HgvsError, parse
from variant.normalize.proteins import ReferenceProtein
from variant.snapshot.records import DiseaseContext

_UNSUPPORTED = re.compile(
    r"amplif|\bamp\b|copy[ -]?number|\bcnv\b|over-?expression|\bexpression\b|skipping|splice|"
    r"wild[ -]?type|\bwt\b|rearrangement|methylation|\bloss\b|deletion of exons?",
    re.IGNORECASE,
)
_DNA = re.compile(r"^\s*(?:[cgn]\.|chr|rs\d)", re.IGNORECASE)
_EXON = re.compile(r"^exon\s*(\d+)\s*(deletion|del|insertion|ins)s?$", re.IGNORECASE)
_FUSION = re.compile(
    r"^(?:(?P<five>[A-Z0-9]+)\s*(?:::|-|/)\s*(?P<three>[A-Z0-9]+))?\s*(?:fusion|rearranged)?$"
)


@dataclass(frozen=True)
class Stop:
    status: Status
    message: str


@dataclass(frozen=True)
class NormalizedAlteration:
    gene: str
    reported: str
    allele: Allele
    containing: tuple[str, ...]  # names of CIViC categories/fusion groups that contain it

    @property
    def canonical(self) -> str:
        return self.allele.name


@dataclass
class NormalizedCase:
    case_id: str
    alterations: list[NormalizedAlteration] = field(default_factory=list)
    negatives: list[NormalizedAlteration] = field(default_factory=list)
    disease: str | None = None
    disease_context: DiseaseContext | None = None
    progressed_therapies: list[str] = field(default_factory=list)
    stop: Stop | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def genes(self) -> set[str]:
        return {g for a in self.alterations for g in a.allele.genes}


@dataclass(frozen=True)
class CancerMap:
    diseases: dict[str, str]  # phrase → disease name
    outside: frozenset[str]
    contexts: dict[str, DiseaseContext]  # disease name → context (from disease_context.yaml)

    @classmethod
    def load(cls, reference: Path) -> "CancerMap":
        syn = yaml.safe_load((reference / "cancer_synonyms.yaml").read_text(encoding="utf-8"))
        ctx = yaml.safe_load((reference / "disease_context.yaml").read_text(encoding="utf-8"))
        diseases = {_phrase(p): name for name, phrases in syn["diseases"].items() for p in phrases}
        contexts = {
            e["name"]: DiseaseContext(c.value) for c in DiseaseContext for e in ctx.get(c.value, [])
        }
        return cls(diseases, frozenset(_phrase(p) for p in syn["outside_scope"]), contexts)


def _phrase(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split())


def normalize_cancer(text: str | None, cancers: CancerMap) -> tuple[str, DiseaseContext] | Stop:
    if text is None:
        return Stop(Status.CONTEXT_REQUIRED, "the case gives no cancer type")
    phrase = _phrase(text)
    if phrase in cancers.diseases:
        disease = cancers.diseases[phrase]
        return disease, cancers.contexts[disease]
    if phrase in cancers.outside:
        return Stop(Status.OUTSIDE_SCOPE, f"{text!r} is not NSCLC; v1 covers NSCLC only")
    return Stop(
        Status.CONTEXT_REQUIRED,
        f"cancer type {text!r} is not recognised; give it as e.g. 'lung adenocarcinoma'",
    )


def normalize_alteration(
    gene: str, reported: str, catalog: Catalog, proteins: dict[str, ReferenceProtein]
) -> NormalizedAlteration | Stop:
    text = reported.strip()
    if gene not in V1_GENES:
        return Stop(Status.OUTSIDE_SCOPE, f"{gene} is outside the v1 genes ({', '.join(V1_GENES)})")
    if text.upper().startswith(gene + " "):
        text = text[len(gene) + 1 :].strip()

    if _DNA.match(text):
        return Stop(
            Status.NOT_SUPPORTED,
            f"{reported!r} is DNA-level notation; give the protein change (scope §4)",
        )
    if fusion := _fusion(gene, text):
        return fusion if isinstance(fusion, Stop) else _finish(gene, reported, fusion, catalog)
    if _UNSUPPORTED.search(text):
        return Stop(
            Status.NOT_SUPPORTED,
            f"{reported!r} is an alteration type v1 does not support (scope §4)",
        )
    if m := _EXON.match(text):
        kind = "Deletion" if m.group(2).lower().startswith("del") else "Insertion"
        vid = catalog.find_category(gene, f"Exon {m.group(1)} {kind}")
        if vid is None:
            return Stop(
                Status.NOT_SUPPORTED, f"CIViC has no {gene} 'Exon {m.group(1)} {kind}' category"
            )
        return _finish(gene, reported, catalog.get(vid), catalog)

    try:
        change = parse(text)
    except HgvsError as exc:
        return Stop(Status.CANNOT_NORMALIZE, f"{reported!r}: {exc}")
    if problem := proteins[gene].check(change):
        return Stop(Status.CANNOT_NORMALIZE, f"{reported!r}: {problem}")
    vid = catalog.find_change(gene, change)
    allele = Allele("change", frozenset({gene}), f"{gene} {change.canonical}", vid, change=change)
    return _finish(gene, reported, allele, catalog)


def _fusion(gene: str, text: str) -> Allele | Stop | None:
    """Recognise fusion input; None when the text isn't a fusion at all."""
    lowered = text.lower()
    two_genes = re.fullmatch(r"[A-Z0-9]+\s*[-/]\s*[A-Z0-9]+", text) and gene in text
    if (
        "fusion" not in lowered
        and "::" not in text
        and "rearranged" not in lowered
        and not two_genes
    ):
        return None
    m = _FUSION.match(text.strip())
    if m is None:
        return Stop(
            Status.CANNOT_NORMALIZE, f"{text!r} looks like a fusion but its partners can't be read"
        )
    five, three = m.group("five"), m.group("three")
    if five is None:  # "fusion" with the partner unknown: the case gene is the 3' kinase
        fusion = Fusion(None, gene)
    elif gene not in (five, three):
        return Stop(Status.CANNOT_NORMALIZE, f"fusion {five}::{three} does not involve {gene}")
    else:
        fusion = Fusion(five, three)
    return Allele("fusion", frozenset({gene}), fusion.name, fusion=fusion)


def _finish(gene: str, reported: str, allele: Allele, catalog: Catalog) -> NormalizedAlteration:
    if allele.fusion is not None and allele.variant_id is None:
        vid = catalog.by_fusion.get(allele.fusion)
        allele = Allele(allele.form, allele.genes, allele.name, vid, fusion=allele.fusion)
    containing = tuple(a.name for a in catalog.containing(allele))
    return NormalizedAlteration(gene, reported, allele, containing)


def normalize_case(
    case: CaseFile, catalog: Catalog, proteins: dict[str, ReferenceProtein], cancers: CancerMap
) -> NormalizedCase:
    result = NormalizedCase(case_id=case.id)
    result.progressed_therapies = [
        p.therapy for p in case.context.prior_therapies if p.outcome is TherapyOutcome.PROGRESSED
    ]
    for alt in case.alterations:
        normalized = normalize_alteration(alt.gene, alt.reported, catalog, proteins)
        if isinstance(normalized, Stop):
            result.stop = result.stop or normalized
        else:
            result.alterations.append(normalized)
    for neg in case.negative_findings:
        normalized = normalize_alteration(neg.gene, neg.reported, catalog, proteins)
        if isinstance(normalized, Stop):
            result.notes.append(
                f"negative finding {neg.gene} {neg.reported!r} ignored: {normalized.message}"
            )
        else:
            result.negatives.append(normalized)
    cancer = normalize_cancer(case.context.cancer, cancers)
    if isinstance(cancer, Stop):
        # Alteration problems are reported first: a missing cancer type matters only for
        # otherwise valid input.
        result.stop = result.stop or cancer
    else:
        result.disease, result.disease_context = cancer
    return result
