"""The classification grid (Plan 03): alteration relation × disease relation → one outcome.

The alteration is judged first, so a record that fails on alteration keeps that reason whatever
its disease (a G12C record in colorectal cancer is a near match for a G12D case, not wrong context).
"""

from variant.labels import ExcludeReason, MatchClass
from variant.match.relations import DiseaseRel, Rel, Relation

Outcome = MatchClass | ExcludeReason

_DISEASE_NOTE = {
    DiseaseRel.RELATED: "related subtype: recorded for a different NSCLC subtype than the case",
    DiseaseRel.BROADER: "broader disease context: not specific to NSCLC",
}


def classify(
    alteration: Relation, disease: DiseaseRel, disease_name: str
) -> tuple[Outcome, str, list[str]]:
    """Return (outcome, reason, notes)."""
    rel = alteration.rel
    if rel in (Rel.SIBLING, Rel.ABSENT, Rel.NEGATIVE, Rel.CONTRADICTED):
        return ExcludeReason.NEAR_MATCH, f"does not apply: {alteration.detail}", []
    if rel is Rel.PARTNER_ABSENT:
        return ExcludeReason.COMBINATION_PARTNER_ABSENT, f"does not apply: {alteration.detail}", []
    if rel is Rel.UNVERIFIED:
        return ExcludeReason.NEGATION_UNVERIFIED, f"does not apply yet: {alteration.detail}", []
    if disease is DiseaseRel.OTHER:
        return (
            ExcludeReason.WRONG_CONTEXT,
            f"does not apply: recorded for {disease_name}, not NSCLC",
            [],
        )

    notes = [_DISEASE_NOTE[disease]] if disease in _DISEASE_NOTE else []
    if rel is Rel.CONTAINS:
        notes.insert(0, "broader alteration: may not apply to this specific variant")
        return MatchClass.BROADER_ALTERATION, alteration.detail, notes
    if disease is DiseaseRel.SAME:
        return MatchClass.EXACT, alteration.detail, notes
    return MatchClass.BROADER_CONTEXT, alteration.detail, notes
