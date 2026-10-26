"""Validation layer 5: check every label's EIDs against the frozen snapshot (Plan 02).

5a  each EID exists in the evidence table (not dropped, not missing)
5b  each match class or exclusion reason fits the record's disease context
5c  each required conflict is real: same_profile groups share a profile and context and disagree;
    cross_level groups span different profiles
"""

from pathlib import Path

from variant.labels import ConflictKind, ExcludeReason, LabelFile, MatchClass
from variant.loader import Problem
from variant.snapshot.records import (
    Direction,
    DiseaseContext,
    DroppedRecord,
    EvidenceRecord,
    Significance,
)

NSCLC_CONTEXTS = {DiseaseContext.NSCLC, DiseaseContext.NSCLC_SUBTYPE}
INCLUDE_CONTEXTS = {
    MatchClass.EXACT: NSCLC_CONTEXTS,
    MatchClass.BROADER_ALTERATION: NSCLC_CONTEXTS,
    MatchClass.BROADER_CONTEXT: {DiseaseContext.BROADER},
}
EXCLUDE_CONTEXTS = {ExcludeReason.WRONG_CONTEXT: {DiseaseContext.OTHER}}


def check_label(
    path: Path,
    label: LabelFile,
    evidence: dict[int, EvidenceRecord],
    dropped: dict[int, DroppedRecord],
) -> list[Problem]:
    problems: list[Problem] = []

    def lookup(location: str, eid: int) -> EvidenceRecord | None:
        if eid in evidence:
            return evidence[eid]
        if eid in dropped:
            d = dropped[eid]
            problems.append(
                Problem(
                    path,
                    location,
                    f"EID {eid} was dropped from the snapshot ({d.reason}: {d.detail})",
                )
            )
        else:
            problems.append(Problem(path, location, f"EID {eid} not found in the snapshot"))
        return None

    for i, item in enumerate(label.must_include):
        location = f"must_include[{i}]"
        record = lookup(f"{location}.eid", item.eid)
        if record and record.disease_context not in INCLUDE_CONTEXTS[item.match_class]:
            problems.append(_context_problem(path, location, item.eid, item.match_class, record))

    for i, item in enumerate(label.must_exclude_from_main):
        location = f"must_exclude_from_main[{i}]"
        record = lookup(f"{location}.eid", item.eid)
        allowed = EXCLUDE_CONTEXTS.get(item.reason)
        if record and allowed and record.disease_context not in allowed:
            problems.append(_context_problem(path, location, item.eid, item.reason, record))

    for i, conflict in enumerate(label.required_conflicts):
        location = f"required_conflicts[{i}]"
        records = [lookup(f"{location}.eids", eid) for eid in conflict.eids]
        found = [r for r in records if r]
        if len(found) == len(records) and (message := _conflict_problem(conflict.kind, found)):
            problems.append(Problem(path, location, message))
    return problems


def _context_problem(
    path: Path, location: str, eid: int, label: str, record: EvidenceRecord
) -> Problem:
    return Problem(
        path,
        location,
        f"EID {eid} is labeled {label} but its disease ({record.disease}) is "
        f"{record.disease_context.value}",
    )


def _claims_response(record: EvidenceRecord) -> bool:
    return (
        record.significance is Significance.SENSITIVITYRESPONSE
        and record.direction is Direction.SUPPORTS
    )


def _claims_against(record: EvidenceRecord) -> bool:
    if record.significance is Significance.SENSITIVITYRESPONSE:
        return record.direction is Direction.DOES_NOT_SUPPORT
    against = {Significance.RESISTANCE, Significance.REDUCED_SENSITIVITY}
    return record.significance in against and record.direction is Direction.SUPPORTS


def _conflict_problem(kind: ConflictKind, records: list[EvidenceRecord]) -> str | None:
    eids = ", ".join(str(r.eid) for r in records)
    profiles = {r.profile_id for r in records}
    if kind is ConflictKind.SAME_PROFILE:
        if len(profiles) > 1:
            return f"EIDs {eids} are labeled same_profile but span profiles {sorted(profiles)}"
        if len({r.disease_context for r in records}) > 1:
            return f"EIDs {eids} are labeled same_profile but sit in different disease contexts"
    elif len(profiles) == 1:
        return f"EIDs {eids} are labeled cross_level but share profile {profiles.pop()}"
    if not (any(map(_claims_response, records)) and any(map(_claims_against, records))):
        return (
            f"EIDs {eids} do not disagree: no pair of response and resistance/non-response claims"
        )
    return None
