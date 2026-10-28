"""How a record relates to a case: through its profile's alterations and through its disease.

Alteration relations, from best to worst for a single variant (a leaf of the profile tree):

    EXACT      the same variant as one the case reports
    CONTAINS   a category or fusion group that includes a case variant
    NEGATIVE   the case lists it as tested negative
    SIBLING    the same gene as a case variant, but a different alteration
    ABSENT     not reported and not tested

Operators combine leaves: OR takes the best child; AND needs every child satisfied (else
PARTNER_ABSENT); NOT needs its child tested negative (UNVERIFIED when untested, CONTRADICTED when
the case actually has it).
"""

from dataclasses import dataclass
from enum import StrEnum

from variant.normalize.case import NormalizedCase
from variant.normalize.catalog import Allele, Catalog
from variant.snapshot.records import DiseaseContext, EvidenceRecord, Leaf, ProfileTree


class Rel(StrEnum):
    EXACT = "exact"
    CONTAINS = "contains"
    NEGATIVE = "negative"
    SIBLING = "sibling"
    ABSENT = "absent"
    PARTNER_ABSENT = "partner_absent"
    UNVERIFIED = "unverified"
    CONTRADICTED = "contradicted"


SATISFIED = {Rel.EXACT, Rel.CONTAINS}
_OR_ORDER = [Rel.EXACT, Rel.CONTAINS, Rel.SIBLING, Rel.NEGATIVE, Rel.ABSENT]


@dataclass(frozen=True)
class Relation:
    rel: Rel
    detail: str
    subject: str = ""  # what was judged, e.g. "EGFR Exon 19 Deletion"


def leaf_relation(allele: Allele, case: NormalizedCase, catalog: Catalog) -> Relation:
    sibling = None
    for alt in case.alterations:
        if catalog.same(allele, alt.allele):
            return Relation(Rel.EXACT, f"{allele.name} is the case's {alt.canonical}", allele.name)
    for alt in case.alterations:
        if catalog.contains(allele, alt.allele):
            return Relation(
                Rel.CONTAINS,
                f"{allele.name} is a broader group that includes {alt.canonical}",
                allele.name,
            )
        if sibling is None and allele.genes & alt.allele.genes:
            sibling = alt
    for neg in case.negatives:
        if catalog.same(allele, neg.allele) or catalog.contains(neg.allele, allele):
            return Relation(
                Rel.NEGATIVE, f"{allele.name} was tested negative ({neg.reported})", allele.name
            )
    if sibling is not None:
        return Relation(
            Rel.SIBLING,
            f"{allele.name} is a different alteration from the case's {sibling.canonical}",
            allele.name,
        )
    return Relation(Rel.ABSENT, f"{allele.name} is not reported in the case", allele.name)


def tree_relation(tree: ProfileTree, case: NormalizedCase, catalog: Catalog) -> Relation:
    if isinstance(tree, Leaf):
        assert tree.variant_id is not None
        return leaf_relation(catalog.get(tree.variant_id), case, catalog)
    children = [tree_relation(arg, case, catalog) for arg in tree.args]
    if tree.kind == "or":
        return min(
            children, key=lambda r: _OR_ORDER.index(r.rel) if r.rel in _OR_ORDER else len(_OR_ORDER)
        )
    if tree.kind == "not":
        child = children[0]
        if child.rel is Rel.NEGATIVE:
            return Relation(Rel.EXACT, f"NOT condition met: {child.detail}")
        if child.rel in SATISFIED:
            return Relation(Rel.CONTRADICTED, f"requires its absence, but {child.detail}")
        return Relation(
            Rel.UNVERIFIED, f"requires absence that the case does not confirm: {child.detail}"
        )
    # AND
    if all(c.rel in SATISFIED for c in children):
        rel = Rel.EXACT if all(c.rel is Rel.EXACT for c in children) else Rel.CONTAINS
        return Relation(rel, "; ".join(c.detail for c in children))
    if contradicted := [c for c in children if c.rel is Rel.CONTRADICTED]:
        return contradicted[0]
    unmet = [c for c in children if c.rel not in SATISFIED]
    if all(c.rel is Rel.UNVERIFIED for c in unmet):
        return unmet[0]
    missing = [c.subject or c.detail for c in unmet if c.rel is not Rel.UNVERIFIED]
    return Relation(Rel.PARTNER_ABSENT, "combination partner absent: " + ", ".join(missing))


class DiseaseRel(StrEnum):
    SAME = "same"
    RELATED = "related_subtype"
    BROADER = "broader"
    OTHER = "other"


def disease_relation(
    record: EvidenceRecord, case: NormalizedCase, parents: dict[str, str]
) -> DiseaseRel:
    context = record.disease_context
    if context is DiseaseContext.OTHER:
        return DiseaseRel.OTHER
    if context is DiseaseContext.BROADER:
        return DiseaseRel.BROADER
    if context is DiseaseContext.NSCLC:
        return DiseaseRel.SAME
    # The record is filed under an NSCLC subtype.
    if case.disease_context is DiseaseContext.NSCLC or case.disease is None:
        return DiseaseRel.RELATED  # the case doesn't say which subtype
    same = parents.get(record.disease, record.disease) == parents.get(case.disease, case.disease)
    return DiseaseRel.SAME if same else DiseaseRel.RELATED
