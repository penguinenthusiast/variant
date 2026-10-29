"""Why each record landed where it did: comparison rows, a verdict and a reason (Plan 07, D4).

Everything here is derived from a stored brief (each record's outcome) and the snapshot record
itself. Nothing is written per record by hand, so the explanations stay true to the matcher and can
be tested without a browser. The React app only displays these view models.
"""

import re
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel

from variant.brief.model import Brief
from variant.labels import ExcludeReason, MatchClass
from variant.snapshot.records import DiseaseContext, EvidenceRecord, EvidenceType, Level

Mark = Literal["=", "≈", "≠", "·"]
Tone = Literal["exact", "broader", "conflict", "na", "context"]

AMINO = {
    "A": "Ala",
    "R": "Arg",
    "N": "Asn",
    "D": "Asp",
    "C": "Cys",
    "Q": "Gln",
    "E": "Glu",
    "G": "Gly",
    "H": "His",
    "I": "Ile",
    "L": "Leu",
    "K": "Lys",
    "M": "Met",
    "F": "Phe",
    "P": "Pro",
    "S": "Ser",
    "T": "Thr",
    "W": "Trp",
    "Y": "Tyr",
    "V": "Val",
}
SIGNIFICANCE = {
    "SENSITIVITYRESPONSE": "Response",
    "REDUCED_SENSITIVITY": "Reduced response",
    "RESISTANCE": "Resistance",
    "ADVERSE_RESPONSE": "Adverse response",
    "BETTER_OUTCOME": "Better outcome",
    "POOR_OUTCOME": "Poor outcome",
    "NA": "No association",
}
NSCLC = {DiseaseContext.NSCLC, DiseaseContext.NSCLC_SUBTYPE}
_SUB = re.compile(r"^(?P<gene>[A-Z0-9]+) (?P<ref>[A-Z])(?P<pos>\d+)(?P<alt>[A-Z])$")


class Row(BaseModel):
    label: str
    a: str
    b: str
    mark: Mark


class Explanation(BaseModel):
    key: str
    verdict: str
    tone: Tone
    title: str
    col_a: str
    col_b: str
    rows: list[Row]
    facts: list[str]
    why: str
    eids: list[int]


class Chip(BaseModel):
    key: str
    label: str
    tone: Tone
    count: int = 1


class Lane(BaseModel):
    key: Literal["exact", "broader", "set_aside"]
    label: str
    count: int
    chips: list[Chip]
    groups: list[tuple[str, int]]  # (chip key, records) so the page can colour each group's dots


class EvidenceMap(BaseModel):
    total: int
    lanes: list[Lane]
    explanations: dict[str, Explanation]
    default_key: str | None


class ExplainError(ValueError):
    pass


def facts(rec: EvidenceRecord) -> list[str]:
    out = []
    if rec.therapies:
        out.append(" + ".join(rec.therapies))
    if rec.evidence_type is EvidenceType.PROGNOSTIC:
        out.append("Prognostic")
    out.append(
        SIGNIFICANCE.get(rec.significance.value, rec.significance.value.title())
        + ("" if rec.direction.value == "SUPPORTS" else " (does not support)")
    )
    out.append(f"Level {rec.level.value}")
    out.append(
        f"{rec.source_type} {rec.citation_id}"
        if rec.source_type != "PubMed"
        else f"PMID {rec.citation_id}"
    )
    return out


def _disease_row(case_disease: str, rec: EvidenceRecord) -> Row:
    if rec.disease_context in NSCLC:
        return Row(label="Disease", a=case_disease, b=rec.disease, mark="=")
    if rec.disease_context is DiseaseContext.BROADER:
        return Row(label="Disease", a=case_disease, b=rec.disease, mark="≈")
    return Row(label="Disease", a=case_disease, b=rec.disease, mark="≠")


def _leaves(tree: dict, negated: bool = False) -> list[tuple[str, bool]]:
    if tree.get("kind") == "variant":
        return [(tree["name"], negated)]
    neg = negated or tree.get("kind") == "not"
    return [leaf for child in tree.get("args", []) for leaf in _leaves(child, neg)]


def _weak(level: Level) -> str:
    return {
        "C": " It is level C, a single study, so the exact evidence counts as weak.",
        "D": " It is level D, preclinical, so it does not make the evidence strong.",
        "E": " It is level E, inferential.",
    }.get(level.value, "")


def explain_record(
    eid: int,
    outcome: str,
    canonical: str,
    case_disease: str,
    rec: EvidenceRecord,
    satisfied: frozenset[str] = frozenset(),
) -> Explanation:
    """One record against the case: rows, verdict and reason, from its outcome alone.

    `satisfied` names the profiles the case already meets through its categories (KRAS Mutation
    for a G12D case), so they are never reported as missing partners.
    """
    gene = canonical.split(" ")[0]
    profile = rec.profile_name
    base = dict(key=str(eid), col_a="Your case", col_b=f"EID {eid}", facts=facts(rec), eids=[eid])
    if outcome == MatchClass.EXACT:
        return Explanation(
            **base,
            verdict="Exact",
            tone="exact",
            title=f"EID {eid} · why it is exact",
            rows=[
                Row(label="Gene", a=gene, b=gene, mark="="),
                Row(label="Alteration", a=canonical, b=profile, mark="="),
                _disease_row(case_disease, rec),
            ],
            why="The same alteration in the same disease context, so it is exact."
            + _weak(rec.level),
        )
    if outcome == MatchClass.BROADER_ALTERATION:
        return Explanation(
            **base,
            verdict="Broader · alteration",
            tone="broader",
            title=f"EID {eid} · why it is broader",
            rows=[
                Row(label="Alteration", a=canonical, b=profile, mark="≈"),
                _disease_row(case_disease, rec),
            ],
            why=f"About {profile}, which includes {canonical}. It may hold for {canonical}, "
            "but the record does not show that, so it stays labelled broader.",
        )
    if outcome == MatchClass.BROADER_CONTEXT:
        return Explanation(
            **base,
            verdict="Broader · disease",
            tone="broader",
            title=f"EID {eid} · why it is broader",
            rows=[
                Row(
                    label="Alteration",
                    a=canonical,
                    b=profile,
                    mark="=" if profile == canonical else "≈",
                ),
                _disease_row(case_disease, rec),
            ],
            why=f"Filed under {rec.disease}, which is wider than NSCLC. Shown, and labelled broader.",
        )
    if outcome == ExcludeReason.NEAR_MATCH:
        rows = [Row(label="Gene", a=gene, b=rec.genes[0] if rec.genes else gene, mark="=")]
        mc, mr = _SUB.match(canonical), _SUB.match(profile)
        if mc and mr and mc["pos"] == mr["pos"]:
            rows += [
                Row(label="Codon", a=mc["pos"], b=mr["pos"], mark="="),
                Row(
                    label="Amino acid",
                    a=f"{AMINO.get(mc['alt'], mc['alt'])} ({mc['alt']})",
                    b=f"{AMINO.get(mr['alt'], mr['alt'])} ({mr['alt']})",
                    mark="≠",
                ),
            ]
            why = "Same codon, different amino acid. It is a different alteration, so it is set aside with that reason."
        elif mc and mr:
            rows.append(Row(label="Codon", a=mc["pos"], b=mr["pos"], mark="≠"))
            why = (
                f"{profile} was not reported for this case. It sits at codon {mr['pos']}, not {mc['pos']}, "
                f"so it is a different alteration from {canonical} and is set aside."
            )
        else:
            rows.append(Row(label="Alteration", a=canonical, b=profile, mark="≠"))
            why = f"{profile} was not reported for this case. It is a different {gene} alteration from {canonical}, so it is set aside."
        rows.append(_disease_row(case_disease, rec))
        return Explanation(
            **base,
            verdict="Near match",
            tone="na",
            title=f"EID {eid} · why it does not apply",
            rows=rows,
            why=why,
        )
    if outcome == ExcludeReason.WRONG_CONTEXT:
        return Explanation(
            **base,
            verdict="Other cancer",
            tone="na",
            title=f"EID {eid} · why it does not apply",
            rows=[
                Row(
                    label="Alteration",
                    a=canonical,
                    b=profile,
                    mark="=" if profile == canonical else "≈",
                ),
                _disease_row(case_disease, rec),
            ],
            why=f"Evidence from {rec.disease}, a different cancer. It does not transfer to NSCLC.",
        )
    if outcome == ExcludeReason.COMBINATION_PARTNER_ABSENT:
        have = satisfied | {canonical}
        partners = [
            n for n, neg in _leaves(rec.profile_tree.model_dump()) if not neg and n not in have
        ]
        return Explanation(
            **base,
            verdict="Missing partner",
            tone="na",
            title=f"EID {eid} · why it does not apply",
            rows=[
                Row(label="Alteration", a=canonical, b=profile, mark="≈"),
                Row(
                    label="Also needs", a="Not reported", b=", ".join(partners) or profile, mark="≠"
                ),
                _disease_row(case_disease, rec),
            ],
            why="The record needs every alteration in its profile. "
            f"{', '.join(partners) or 'Its partner'} was not reported, so it does not apply.",
        )
    if outcome == ExcludeReason.NEGATION_UNVERIFIED:
        negated = [n for n, neg in _leaves(rec.profile_tree.model_dump()) if neg]
        return Explanation(
            **base,
            verdict="Untested condition",
            tone="na",
            title=f"EID {eid} · why it does not apply",
            rows=[Row(label="Requires absent", a="Not tested", b=", ".join(negated), mark="≠")],
            why=f"The record applies only when {', '.join(negated)} is absent, and the case does not say it was tested.",
        )
    if outcome == ExcludeReason.CONTEXT_MISSING:
        return Explanation(
            **base,
            verdict="Needs tumor type",
            tone="context",
            title=f"EID {eid} · waiting on the tumor type",
            rows=[Row(label="Disease", a="Not stated", b=rec.disease, mark="≠")],
            why="Whether this applies depends on the cancer, which the case does not give.",
        )
    raise ExplainError(f"no explanation for outcome {outcome!r} (EID {eid})")


def explain_conflict(eids: list[int], evidence: dict[int, EvidenceRecord]) -> Explanation:
    a, b = evidence[eids[0]], evidence[eids[1]]
    same = lambda x, y: "=" if x == y else "≠"  # noqa: E731
    therapies = lambda r: " + ".join(sorted(r.therapies)) or "—"  # noqa: E731
    return Explanation(
        key=f"conflict:{a.eid}:{b.eid}",
        verdict="Conflict",
        tone="conflict",
        title=f"EID {a.eid} and {b.eid} · why they conflict",
        col_a=f"EID {a.eid}",
        col_b=f"EID {b.eid}",
        rows=[
            Row(
                label="Profile",
                a=a.profile_name,
                b=b.profile_name,
                mark=same(a.profile_name, b.profile_name),
            ),
            Row(label="Disease", a=a.disease, b=b.disease, mark=same(a.disease, b.disease)),
            Row(
                label="Drugs", a=therapies(a), b=therapies(b), mark=same(therapies(a), therapies(b))
            ),
            Row(
                label="Finding",
                a=SIGNIFICANCE.get(a.significance.value, a.significance.value),
                b=SIGNIFICANCE.get(b.significance.value, b.significance.value),
                mark="≠",
            ),
            Row(
                label="Level",
                a=f"{a.level.value} · PMID {a.citation_id}",
                b=f"{b.level.value} · PMID {b.citation_id}",
                mark="·",
            ),
        ],
        facts=[f"{len(eids)} records", "Both shown"],
        why="They ask the same question and answer it differently. Both are shown side by side with their levels, "
        "and Variant does not pick a side.",
        eids=list(eids),
    )


def _rank(rec: EvidenceRecord, canonical: str = "") -> tuple:
    """Most instructive first: lung records, the case's own alteration, then strength."""
    return (
        rec.disease_context not in NSCLC,
        rec.profile_name != canonical,
        "ABCDE".index(rec.level.value),
        -(rec.rating or 0),
        rec.eid,
    )


def build_map(
    brief: Brief, evidence: dict[int, EvidenceRecord], max_groups: int = 6, max_exact: int = 6
) -> EvidenceMap:
    """Three lanes, the chips in each, and an explanation for every chip."""
    canonical = ", ".join(a.canonical for a in brief.summary.alterations) or "the case"
    case_disease = brief.summary.disease or brief.summary.cancer or "Not stated"
    gene = canonical.split(" ")[0]
    satisfied = frozenset(c for a in brief.summary.alterations for c in a.containing)
    explanations: dict[str, Explanation] = {}
    shown = [r for r in brief.records if isinstance(r.outcome, MatchClass)]
    aside = [r for r in brief.records if not isinstance(r.outcome, MatchClass)]
    in_conflict = {e for c in brief.conflicts for e in c.eids}

    for r in brief.records:
        explanations[str(r.eid)] = explain_record(
            r.eid, r.outcome, canonical, case_disease, evidence[r.eid], satisfied
        )
    for c in brief.conflicts:
        ex = explain_conflict(c.eids, evidence)
        for e in c.eids:
            explanations[str(e)] = ex.model_copy(update={"key": str(e)})

    exact = [r for r in shown if r.outcome == MatchClass.EXACT]
    broader = [r for r in shown if r.outcome != MatchClass.EXACT]
    ranked_exact = sorted(exact, key=lambda r: _rank(evidence[r.eid]))
    exact_chips = [
        Chip(key=str(r.eid), label=f"EID {r.eid} · {evidence[r.eid].level.value}", tone="exact")
        for r in ranked_exact[:max_exact]
    ]
    more_exact = ranked_exact[max_exact:]
    if more_exact:
        key = "group:exact-more"
        rep = more_exact[0].eid
        base = explanations[str(rep)]
        levels = sorted({evidence[r.eid].level.value for r in more_exact})
        explanations[key] = base.model_copy(
            update={
                "key": key,
                "eids": sorted(r.eid for r in more_exact),
                "col_b": f"EID {rep}, e.g.",
                "title": f"{len(more_exact)} more exact records",
                "facts": [
                    f"{len(more_exact)} records",
                    f"Levels {', '.join(levels)}",
                    "All listed in the therapy table",
                ],
            }
        )
        exact_chips.append(
            Chip(
                key=key, label=f"{len(more_exact)} more exact", tone="exact", count=len(more_exact)
            )
        )
    featured = sorted(broader, key=lambda r: (r.eid not in in_conflict, _rank(evidence[r.eid])))[:5]
    broader_chips = [
        Chip(
            key=str(r.eid),
            label=f"{r.eid} · {evidence[r.eid].level.value}",
            tone="conflict" if r.eid in in_conflict else "broader",
        )
        for r in featured
    ]

    # Set-aside groups: the largest near-match profiles, then one group per other reason.
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for r in aside:
        key = (
            r.outcome,
            evidence[r.eid].profile_name
            if r.outcome == ExcludeReason.NEAR_MATCH
            else evidence[r.eid].disease
            if r.outcome == ExcludeReason.CONTEXT_MISSING
            else "",
        )
        buckets[key].append(r.eid)
    near = sorted(
        [(k, v) for k, v in buckets.items() if k[0] == ExcludeReason.NEAR_MATCH],
        key=lambda kv: -len(kv[1]),
    )
    waiting = sorted(
        [(k, v) for k, v in buckets.items() if k[0] == ExcludeReason.CONTEXT_MISSING],
        key=lambda kv: -len(kv[1]),
    )
    others = [
        (k, v)
        for k, v in buckets.items()
        if k[0] not in (ExcludeReason.NEAR_MATCH, ExcludeReason.CONTEXT_MISSING)
    ]
    keep = (
        max(0, min(len(near), max_groups - len(others) - 1))
        if len(near) > max_groups - len(others)
        else len(near)
    )
    groups: list[tuple[str, str, list[int]]] = []
    for (_, profile), eids in near[:keep]:
        groups.append((f"group:{profile}", f"{profile.split(' ', 1)[-1]} · {len(eids)}", eids))
    rest = [e for _, eids in near[keep:] for e in eids]
    if rest:
        groups.append(("group:near-other", f"Other {gene} · {len(rest)}", rest))
    names = {
        ExcludeReason.WRONG_CONTEXT: "Other cancers",
        ExcludeReason.COMBINATION_PARTNER_ABSENT: "Combinations",
        ExcludeReason.NEGATION_UNVERIFIED: "Untested conditions",
        ExcludeReason.CONTEXT_MISSING: "Waiting on tumor type",
    }
    # Records waiting on the tumor type, by the disease they were filed under (shows why it matters).
    for (_, disease), eids in waiting[: max_groups - 1]:
        groups.append((f"group:waiting:{disease}", f"{disease} · {len(eids)}", eids))
    later = [e for _, eids in waiting[max_groups - 1 :] for e in eids]
    if later:
        groups.append(("group:waiting:other", f"Other diseases · {len(later)}", later))
    for (reason, _), eids in others:
        groups.append(
            (f"group:{reason.value}", f"{names.get(reason, reason.value)} · {len(eids)}", eids)
        )

    set_chips = []
    for key, label, eids in groups:
        rep = min(eids, key=lambda e: _rank(evidence[e], canonical))
        base = explanations[str(rep)]
        explanations[key] = base.model_copy(
            update={
                "key": key,
                "eids": sorted(eids),
                "col_b": f"EID {rep}, e.g.",
                "title": f"{label} records "
                + ("waiting on the tumor type" if key.startswith("group:waiting") else "set aside"),
                "facts": base.facts + [f"{len(eids)} records in this group"],
            }
        )
        set_chips.append(Chip(key=key, label=label, tone="na", count=len(eids)))

    seen = sorted(e for _, _, eids in groups for e in eids)
    if seen != sorted(r.eid for r in aside):
        raise ExplainError("set-aside groups do not cover every set-aside record exactly once")

    lanes = [
        Lane(
            key="exact",
            label="Exact",
            count=len(exact),
            chips=exact_chips,
            groups=[("group:exact-more", len(more_exact))] if more_exact else [],
        ),
        Lane(
            key="broader",
            label="Broader",
            count=len(broader),
            chips=broader_chips,
            groups=[("broader", len(broader) - len(broader_chips))],
        ),
        Lane(
            key="set_aside",
            label="Set aside",
            count=len(aside),
            chips=set_chips,
            groups=[(c.key, c.count) for c in set_chips],
        ),
    ]
    default = (
        exact_chips[0].key
        if exact_chips
        else (broader_chips[0].key if broader_chips else (set_chips[0].key if set_chips else None))
    )
    return EvidenceMap(
        total=len(brief.records), lanes=lanes, explanations=explanations, default_key=default
    )
