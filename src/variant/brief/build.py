"""Build a Brief from a MatchResult with fixed template sentences (Plan 04, D2, D3, D7).

The template states counts, CIViC levels and EIDs, and nothing evaluative beyond CIViC's own levels.
It never re-matches: every outcome comes from the matcher unchanged.
"""

from collections import defaultdict

from variant.brief.claims import assert_no_advice
from variant.brief.model import (
    Brief,
    CaseSummary,
    ConflictStatement,
    EvidenceEntry,
    NotApplicableGroup,
    Provenance,
    RecordOutcome,
    SectionHeadline,
    TherapyRow,
)
from variant.cases import CaseFile
from variant.labels import ConflictKind, Headline, MatchClass, Status
from variant.match.result import MatchResult, RecordMatch
from variant.snapshot.records import DiseaseContext, EvidenceRecord, EvidenceType

SYSTEM = "template"
_CLASS_ORDER = {
    MatchClass.EXACT: 0,
    MatchClass.BROADER_ALTERATION: 1,
    MatchClass.BROADER_CONTEXT: 2,
}
_SIDE = {
    "SENSITIVITYRESPONSE": "sensitivity",
    "REDUCED_SENSITIVITY": "reduced sensitivity",
    "RESISTANCE": "resistance",
    "ADVERSE_RESPONSE": "adverse response",
    "BETTER_OUTCOME": "better outcome",
    "POOR_OUTCOME": "poor outcome",
    "NA": "no significance recorded",
}


def describe(entry: EvidenceEntry) -> str:
    """'sensitivity · level D · EID 4497', with 'does not support' made explicit."""
    claim = _SIDE[entry.significance.value]
    if entry.direction.value == "DOES_NOT_SUPPORT":
        claim = f"does not support {claim}"
    return f"{claim} · level {entry.level.value} · EID {entry.eid}"


def _entry(record: EvidenceRecord, match: RecordMatch) -> EvidenceEntry:
    assert isinstance(match.outcome, MatchClass)
    return EvidenceEntry(
        eid=record.eid,
        match_class=match.outcome,
        evidence_type=record.evidence_type,
        significance=record.significance,
        direction=record.direction,
        level=record.level,
        rating=record.rating,
        disease=record.disease,
        profile=record.profile_name,
        notes=list(match.notes),
    )


def _sort_key(entry: EvidenceEntry) -> tuple:
    return (_CLASS_ORDER[entry.match_class], entry.level.value, -(entry.rating or 0), entry.eid)


def _eids(entries: list[EvidenceEntry], limit: int = 6) -> str:
    """Cite up to `limit` EIDs (entries come strongest first); the tables list them all."""
    shown = ", ".join(str(e.eid) for e in entries[:limit])
    rest = len(entries) - limit
    return f"{shown} and {rest} more in the table" if rest > 0 else shown


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def _levels(entries: list[EvidenceEntry]) -> str:
    return ", ".join(sorted({e.level.value for e in entries}))


def _headline(section: str, headline: Headline, entries: list[EvidenceEntry]) -> SectionHeadline:
    exact = [e for e in entries if e.match_class is MatchClass.EXACT]
    broader = [e for e in entries if e.match_class is not MatchClass.EXACT]
    if headline is Headline.EXACT_EVIDENCE:
        sentence = (
            f"Exact {section} evidence: {len(exact)} record{'s' * (len(exact) != 1)} "
            f"(level{_s(len({e.level for e in exact}))} {_levels(exact)}): EID {_eids(exact)}."
        )
        if broader:
            sentence += (
                f" {len(broader)} broader record{'s' * (len(broader) != 1)} are shown separately."
            )
        return SectionHeadline(headline=headline, sentence=sentence, eids=[e.eid for e in exact])
    if broader:
        sentence = (
            f"No exact {section} evidence for this case. {len(broader)} broader "
            f"record{_s(len(broader))} (level{_s(len({e.level for e in broader}))} "
            f"{_levels(broader)}) may not apply: EID {_eids(broader)}."
        )
    else:
        sentence = f"No {section} evidence applies to this case in the snapshot."
    return SectionHeadline(headline=headline, sentence=sentence, eids=[e.eid for e in broader])


def _therapy_rows(
    entries: list[EvidenceEntry], records: dict[int, EvidenceRecord], conflicts
) -> list[TherapyRow]:
    groups: dict[tuple[str, ...], list[EvidenceEntry]] = defaultdict(list)
    for entry in entries:
        therapies = tuple(records[entry.eid].therapies) or ("(no therapy recorded)",)
        groups[tuple(sorted(therapies, key=str.lower))].append(entry)
    conflict_sets = {
        frozenset(t.strip().lower() for t in c.therapy.split(", ")): c for c in conflicts
    }
    rows = []
    for therapies, members in groups.items():
        members.sort(key=_sort_key)
        notes = sorted({n for e in members for n in e.notes if n.startswith("case progressed on")})
        if frozenset(t.lower() for t in therapies) in conflict_sets:
            notes.append("conflict: see the conflicts section")
        rows.append(
            TherapyRow(
                therapies=list(therapies),
                best_level=min(e.level for e in members),
                exact=[e for e in members if e.match_class is MatchClass.EXACT],
                broader=[e for e in members if e.match_class is not MatchClass.EXACT],
                notes=notes,
            )
        )
    rows.sort(
        key=lambda r: (
            not r.exact,
            r.best_level.value,
            -max(e.rating or 0 for e in r.exact + r.broader),
            ", ".join(r.therapies).lower(),
        )
    )
    return rows


def _conflict_sentence(
    kind: ConflictKind, therapy: str, eids: list[int], records: dict[int, EvidenceRecord]
) -> str:
    def side(eid: int) -> str:
        r = records[eid]
        positive = r.significance.value == "SENSITIVITYRESPONSE" and r.direction.value == "SUPPORTS"
        return "for" if positive else "against"

    def listing(group: list[int]) -> str:
        return ", ".join(
            f"EID {e} ({records[e].profile_name}, level {records[e].level.value})" for e in group
        )

    pro = [e for e in eids if side(e) == "for"]
    con = [e for e in eids if side(e) == "against"]
    label = (
        "Variant-specific and category evidence disagree"
        if kind is ConflictKind.CROSS_LEVEL
        else "Records disagree"
    )
    return (
        f"{label} on {therapy}: response in {listing(pro)}; "
        f"resistance or no response in {listing(con)}. "
        "Both sides are shown; neither is resolved."
    )


def _digest(
    result: MatchResult, records: dict[int, EvidenceRecord], case_context: set
) -> list[NotApplicableGroup]:
    groups: dict[tuple, list[int]] = defaultdict(list)
    for match in result.records:
        if not match.shown:
            groups[(match.outcome, match.profile)].append(match.eid)
    out = [
        NotApplicableGroup(
            reason=reason,
            profile=profile,
            count=len(eids),
            eids=sorted(eids),
            in_case_context=any(records[e].disease_context in case_context for e in eids),
        )
        for (reason, profile), eids in groups.items()
    ]
    return sorted(out, key=lambda g: (not g.in_case_context, -g.count, g.reason.value, g.profile))


def build_brief(
    case: CaseFile,
    result: MatchResult,
    records: dict[int, EvidenceRecord],
    manifest: dict,
    system: str = SYSTEM,
) -> Brief:
    alterations = ", ".join(a.canonical for a in result.alterations) or ", ".join(
        f"{a.gene} {a.reported}" for a in case.alterations
    )
    disease = result.disease or case.context.cancer or "an unspecified cancer"
    summary = CaseSummary(
        question=case.question,
        cancer=case.context.cancer,
        disease=result.disease,
        stage=case.context.stage,
        specimen=case.context.specimen,
        alterations=result.alterations,
        progressed_therapies=[
            p.therapy for p in case.context.prior_therapies if p.outcome.value == "progressed"
        ],
    )
    provenance = Provenance(
        snapshot=result.snapshot,
        release=manifest["release"],
        evidence_sha256={name: meta["sha256"] for name, meta in sorted(manifest["files"].items())},
    )
    base = dict(
        case_id=case.id,
        system=system,
        status=result.status,
        summary=summary,
        provenance=provenance,
        records=[
            RecordOutcome(eid=r.eid, outcome=r.outcome, reason=r.reason) for r in result.records
        ],
        flags=result.flags,
    )

    if result.status is not Status.BRIEF:
        title = f"{alterations} · {result.status.value.replace('_', ' ')}"
        text = [f"No brief was produced: {result.message}."]
        if result.status is Status.CONTEXT_REQUIRED:
            text.append(
                f"{len(result.records)} records mention these genes; their relevance depends "
                "on the tumor type, "
                "so none is shown as evidence until the tumor type is given."
            )
        brief = Brief(
            title=title,
            message=result.message,
            text=text,
            unknowns=text[:1],
            not_applicable=_digest(result, records, set()),
            **base,
        )
        assert_no_advice(brief.text)
        return brief

    case_context = {DiseaseContext.NSCLC, DiseaseContext.NSCLC_SUBTYPE}
    shown = [_entry(records[m.eid], m) for m in result.records if m.shown]
    predictive = sorted(
        (e for e in shown if e.evidence_type is EvidenceType.PREDICTIVE), key=_sort_key
    )
    prognostic = sorted(
        (e for e in shown if e.evidence_type is EvidenceType.PROGNOSTIC), key=_sort_key
    )
    pred_head = _headline("predictive", result.predictive, predictive)
    prog_head = _headline("prognostic", result.prognostic, prognostic)
    conflicts = [
        ConflictStatement(
            kind=c.kind,
            therapy=c.therapy,
            eids=c.eids,
            sentence=_conflict_sentence(c.kind, c.therapy, c.eids, records),
        )
        for c in result.conflicts
    ]

    unknowns = []
    for section, head in (("predictive", pred_head), ("prognostic", prog_head)):
        if head.headline is Headline.NO_EXACT_EVIDENCE:
            unknowns.append(
                f"No exact {section} evidence for {alterations} in {disease} in this snapshot."
            )
    for alt in result.alterations:
        if alt.civic_variant_id is None:
            unknowns.append(
                f"{alt.canonical} is not a CIViC variant; only category evidence can apply."
            )
    for flag in result.flags:
        if flag.flag.value == "fusion_partner_unknown":
            unknowns.append(
                f"The {flag.detail} fusion partner is not reported; "
                "partner-specific evidence is excluded."
            )
    unknowns += result.notes
    flagged = [e.eid for e in shown if any(n.startswith("curator flag") for n in e.notes)]
    if flagged:
        unknowns.append(f"CIViC curators flagged EID {', '.join(map(str, flagged))} for re-review.")
    if summary.progressed_therapies:
        unknowns.append(
            f"The case progressed on {', '.join(summary.progressed_therapies)}; "
            "rows for it are marked."
        )

    title = f"{alterations} in {disease}"
    text = [
        title,
        pred_head.sentence,
        prog_head.sentence,
        *(c.sentence for c in conflicts),
        *unknowns,
    ]
    brief = Brief(
        title=title,
        predictive=pred_head,
        prognostic=prog_head,
        therapy_rows=_therapy_rows(predictive, records, result.conflicts),
        outcome_rows=prognostic,
        conflicts=conflicts,
        not_applicable=_digest(result, records, case_context),
        unknowns=unknowns,
        text=text,
        **base,
    )
    assert_no_advice(brief.text)
    return brief
