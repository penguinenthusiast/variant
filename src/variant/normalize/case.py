"""Normalize a case: alteration text → Alleles linked to CIViC, cancer text → disease context.

normalize_case() never raises for bad input. Anything it can't accept becomes a Stop with a status
from the label vocabulary (context_required, outside_scope, not_supported, cannot_normalize) and a
message saying exactly what failed.

v3 (Plan 08): a finding the report marks as unconfirmed stops before anything else reads it; then a
clean-up removes words that carry no information; fusions accept "rearrangement" and breakpoints.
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
    r"wild[ -]?type|\bwt\b|methylation|\bloss\b|deletion of exons?",
    re.IGNORECASE,
)
_DNA = re.compile(r"^\s*(?:[cgn]\.|chr|rs\d)", re.IGNORECASE)
_EXON = re.compile(r"^(?:exon|ex)\s*(\d+)\s*(deletion|del|insertion|ins)s?$", re.IGNORECASE)

# Markers of an unconfirmed result (Plan 08, D1). "VUS" and "likely pathogenic" are not markers:
# they describe a variant that was found and whose meaning is uncertain.
_UNCERTAIN = re.compile(
    r"\?|\bequivocal\b|\bpossibl[ey]\b|\bsuspected\b|\bsuspicious for\b|\bindeterminate\b|"
    r"\bborderline\b|\bcannot be (?:excluded|ruled out)\b|\b(?:un|not )confirmed\b",
    re.IGNORECASE,
)

# A fusion breakpoint: CIViC's "e6::e20", a lab's "E6;A20", or a variant number ("v3", "variant 3").
_BP = r"e\d+[ab]?\s*::\s*e\d+|e\d+[ab]?\s*;\s*a?\d+|v(?:ariant)?\s*\d+[ab]?"
_FUSION_WORD = r"fusion|rearranged|rearrangement|break-?apart(?:\s+positive)?|translocation"
_FUSION = re.compile(
    rf"^(?:(?P<five>[A-Z0-9]+)\s*(?:::|-|/)\s*(?P<three>[A-Z0-9]+))?"
    rf"(?:\s*(?:{_FUSION_WORD}))?(?:\s+(?P<bp>{_BP}))?(?:\s*(?:{_FUSION_WORD}))?$",
    re.IGNORECASE,
)
_EXON_PAIR = re.compile(
    r"^[A-Z0-9]+\s+exon\s+(\d+)[ab]?\s*[/;,-]\s*[A-Z0-9]+\s+exon\s+(\d+)$", re.IGNORECASE
)
_BRACKET = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]")
_TRAILING = re.compile(
    r"(?:\s+(?:mutation|mutations|mutated|mut|positive|pos|detected)\.?|\s*\+)$", re.IGNORECASE
)
_CHANGE_LIKE = re.compile(r"\b[A-Z]\d+[A-Z*]|\bp\.|_|\d+(?:del|ins|dup)")


def uncertainty(text: str) -> str | None:
    """The first marker of an unconfirmed result in reported text, or None (Plan 08, fix 1)."""
    m = _UNCERTAIN.search(text)
    return m.group(0) if m else None


def _parses(text: str) -> bool:
    try:
        parse(text)
    except HgvsError:
        return False
    return True


def _clean(text: str) -> str:
    """Remove what carries no information (Plan 08, fix 5). Runs after the uncertainty check."""
    # A protein change written next to DNA notation: "c.2303G>T (p.S768I)", "c.35G>C p.G12A".
    if _DNA.match(text) and (m := re.search(r"p\.\s*([A-Za-z]{1,3}\d+[A-Za-z*_\d]*)", text)):
        return m.group(1)
    outside = _BRACKET.sub("", text).strip()
    for inner in (s.strip() for s in _BRACKET.findall(text)):
        # "ex19del (E746_A750del)": the bracket holds the HGVS change the outside lacks.
        if _parses(inner) and not _parses(outside):
            return inner
        # "EGFR-RAD51 fusion (EGFR exon 24 / RAD51 exon 4)": an exon pair is a breakpoint.
        has_bp = re.search(rf"\b(?:{_BP})\b", outside, re.IGNORECASE)
        if (pair := _EXON_PAIR.match(inner)) and not has_bp:
            outside = f"{outside} e{pair.group(1)}::e{pair.group(2)}"
        elif re.fullmatch(_BP, inner, re.IGNORECASE) and not has_bp:
            outside = f"{outside} {inner}"
    text = outside  # other notes go: "(class III)", "(c.38G>A)", "(VUS)", "(exon 20)"
    # Assay notes after a comma: "rearrangement, FISH break-apart positive, partner not identified".
    if "," in text:
        head, rest = text.split(",", 1)
        if not _CHANGE_LIKE.search(rest):
            text = head.strip()
    # Trailing words: "G12S mutation", "G12R mut", "T790M+".
    previous = None
    while previous != text:
        previous, text = text, _TRAILING.sub("", text).strip()
    return text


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
    note: str | None = None  # e.g. a breakpoint matched only at the fusion level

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
    if marker := uncertainty(reported):
        return Stop(
            Status.CANNOT_NORMALIZE,
            f"{reported!r} is marked as unconfirmed ({marker!r}); "
            "give a confirmed result before matching",
        )
    if text.upper().startswith(gene + " "):
        text = text[len(gene) + 1 :].strip()
    text = _clean(text)

    if _DNA.match(text):
        return Stop(
            Status.NOT_SUPPORTED,
            f"{reported!r} is DNA-level notation; give the protein change (scope §4)",
        )
    if fusion := _fusion(gene, text, catalog):
        if isinstance(fusion, Stop):
            return fusion
        allele, note = fusion
        return _finish(gene, reported, allele, catalog, note)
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


def _fusion(gene: str, text: str, catalog: Catalog) -> tuple[Allele, str | None] | Stop | None:
    """Recognise fusion input; None when the text isn't a fusion at all."""
    lowered = text.lower()
    two_genes = re.match(r"[A-Z0-9]+\s*(?:::|[-/])\s*[A-Z0-9]+\b", text) and gene in text.upper()
    if not two_genes and "::" not in text and not re.search(_FUSION_WORD, lowered):
        return None
    m = _FUSION.match(text.strip())
    if m is None:
        return Stop(
            Status.CANNOT_NORMALIZE, f"{text!r} looks like a fusion but its partners can't be read"
        )
    five = m.group("five").upper() if m.group("five") else None
    three = m.group("three").upper() if m.group("three") else None
    if five is None:  # "fusion" with the partner unknown: the case gene is the 3' kinase
        return Allele(
            "fusion", frozenset({gene}), Fusion(None, gene).name, fusion=Fusion(None, gene)
        ), None
    if gene not in (five, three):
        return Stop(Status.CANNOT_NORMALIZE, f"fusion {five}::{three} does not involve {gene}")
    fusion, note = Fusion(five, three), None
    if raw := m.group("bp"):
        bp = _breakpoint(five, three, raw, catalog)
        if bp is not None and Fusion(five, three, bp) in catalog.by_fusion:
            fusion = Fusion(five, three, bp)
        else:
            shown = bp or raw
            note = (
                f"breakpoint {shown} of {five}::{three} is not in the snapshot; "
                "matched at the fusion level"
            )
    return Allele("fusion", frozenset({gene}), fusion.name, fusion=fusion), note


def _breakpoint(five: str, three: str, raw: str, catalog: Catalog) -> str | None:
    """CIViC's breakpoint name ("e6::e20") for a lab's notation, or None when it can't be read."""
    raw = re.sub(r"\s+", "", raw.lower())
    if m := re.fullmatch(r"e(\d+)[ab]?::e(\d+)", raw):
        return f"e{m.group(1)}::e{m.group(2)}"
    if m := re.fullmatch(r"e(\d+)[ab]?;a?(\d+)", raw):
        return f"e{m.group(1)}::e{m.group(2)}"
    if m := re.fullmatch(r"v(?:ariant)?(\d+[ab]?)", raw):
        return catalog.breakpoint_names.get((five, three), {}).get(f"v{m.group(1)}")
    return None


def _finish(
    gene: str, reported: str, allele: Allele, catalog: Catalog, note: str | None = None
) -> NormalizedAlteration:
    if allele.fusion is not None and allele.variant_id is None:
        vid = catalog.by_fusion.get(allele.fusion)
        allele = Allele(allele.form, allele.genes, allele.name, vid, fusion=allele.fusion)
    containing = tuple(a.name for a in catalog.containing(allele))
    return NormalizedAlteration(gene, reported, allele, containing, note)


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
            if normalized.note:
                result.notes.append(normalized.note)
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
