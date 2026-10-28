"""Find disagreements among the records shown as evidence (scope §7).

same_profile  same profile, same disease relation, same therapies; some records support response
              and others resistance or non-response
cross_level   an exact record and a broader-alteration record disagree on the same therapies in the
              same disease relation ("variant-specific evidence vs category evidence")
"""

from collections import defaultdict

from variant.labels import ConflictKind, MatchClass
from variant.match.relations import DiseaseRel
from variant.match.result import ConflictOut
from variant.snapshot.records import Direction, EvidenceRecord, EvidenceType, Significance

Shown = tuple[EvidenceRecord, MatchClass, DiseaseRel]


def side(record: EvidenceRecord) -> str | None:
    if record.evidence_type is not EvidenceType.PREDICTIVE or not record.therapies:
        return None
    if record.significance is Significance.SENSITIVITYRESPONSE:
        return "for" if record.direction is Direction.SUPPORTS else "against"
    if record.significance in (Significance.RESISTANCE, Significance.REDUCED_SENSITIVITY):
        return "against" if record.direction is Direction.SUPPORTS else None
    return None


def _therapies(record: EvidenceRecord) -> frozenset[str]:
    return frozenset(t.lower() for t in record.therapies)


def find_conflicts(shown: list[Shown]) -> list[ConflictOut]:
    out: list[ConflictOut] = []
    same: dict[tuple, dict[str, list[EvidenceRecord]]] = defaultdict(lambda: defaultdict(list))
    cross: dict[tuple, dict[tuple[MatchClass, str], list[EvidenceRecord]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for record, outcome, disease in shown:
        if (s := side(record)) is None:
            continue
        therapies = _therapies(record)
        same[(record.profile_id, disease, therapies)][s].append(record)
        if outcome in (MatchClass.EXACT, MatchClass.BROADER_ALTERATION):
            cross[(disease, therapies)][(outcome, s)].append(record)

    for (_, _, therapies), sides in same.items():
        if sides["for"] and sides["against"]:
            records = sides["for"] + sides["against"]
            out.append(
                _conflict(ConflictKind.SAME_PROFILE, records, therapies, records[0].profile_name)
            )
    for (_, therapies), groups in cross.items():
        for exact_side, other_side in (("for", "against"), ("against", "for")):
            exact = groups.get((MatchClass.EXACT, exact_side), [])
            broader = groups.get((MatchClass.BROADER_ALTERATION, other_side), [])
            if exact and broader:
                about = f"variant-specific evidence vs category evidence ({exact[0].profile_name})"
                out.append(_conflict(ConflictKind.CROSS_LEVEL, exact + broader, therapies, about))
    return sorted(out, key=lambda c: (c.kind, c.eids))


def _conflict(
    kind: ConflictKind, records: list[EvidenceRecord], therapies: frozenset[str], about: str
) -> ConflictOut:
    names = sorted({t for r in records for t in r.therapies if t.lower() in therapies})
    return ConflictOut(
        kind=kind, eids=sorted(r.eid for r in records), therapy=", ".join(names), about=about
    )
