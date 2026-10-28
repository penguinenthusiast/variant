"""The matcher: normalize a case, sort its candidate pool into outcomes, find conflicts and
set headlines.

matcher = Matcher.load(snapshot_dir, reference_dir)
result = matcher.match(case)            # MatchResult
problems = compare(result, label)       # how the result differs from an answer key
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

from variant.cases import CaseFile
from variant.labels import ExcludeReason, Flag, Headline, LabelFile, MatchClass, Status
from variant.match.classify import classify
from variant.match.conflicts import find_conflicts
from variant.match.relations import disease_relation, tree_relation
from variant.match.result import AlterationOut, FlagOut, MatchResult, RecordMatch
from variant.normalize.case import CancerMap, NormalizedCase, normalize_case
from variant.normalize.catalog import Catalog, load_catalog
from variant.normalize.proteins import ReferenceProtein, load_proteins
from variant.snapshot.build import load_evidence
from variant.snapshot.records import EvidenceRecord, EvidenceType


@dataclass
class Matcher:
    snapshot: str
    evidence: dict[int, EvidenceRecord]
    catalog: Catalog
    proteins: dict[str, ReferenceProtein]
    cancers: CancerMap
    parents: dict[str, str]

    @classmethod
    def load(cls, snapshot: Path, reference: Path) -> "Matcher":
        proteins = load_proteins(reference / "proteins")
        context = yaml.safe_load((reference / "disease_context.yaml").read_text(encoding="utf-8"))
        parents = {
            e["name"]: e["parent"]
            for entries in context.values()
            if isinstance(entries, list)
            for e in entries
            if isinstance(e, dict) and e.get("parent")
        }
        return cls(
            snapshot=snapshot.name,
            evidence=load_evidence(snapshot),
            catalog=load_catalog(snapshot, reference, proteins),
            proteins=proteins,
            cancers=CancerMap.load(reference),
            parents=parents,
        )

    def normalize(self, case: CaseFile) -> NormalizedCase:
        return normalize_case(case, self.catalog, self.proteins, self.cancers)

    def match(self, case: CaseFile) -> MatchResult:
        norm = self.normalize(case)
        alterations = [
            AlterationOut(
                gene=a.gene,
                reported=a.reported,
                canonical=a.canonical,
                civic_variant_id=a.allele.variant_id,
                containing=list(a.containing),
            )
            for a in norm.alterations
        ]
        base = {
            "case_id": case.id,
            "snapshot": self.snapshot,
            "alterations": alterations,
            "notes": norm.notes,
        }
        pool = sorted(
            (r for r in self.evidence.values() if set(r.genes) & norm.genes), key=lambda r: r.eid
        )

        if norm.stop is not None and norm.stop.status is not Status.CONTEXT_REQUIRED:
            return MatchResult(
                status=norm.stop.status,
                message=norm.stop.message,
                records=[],
                conflicts=[],
                flags=[],
                **base,
            )
        if norm.stop is not None:  # context required: nothing can be judged yet
            records = [
                RecordMatch(
                    eid=r.eid,
                    profile=r.profile_name,
                    disease=r.disease,
                    outcome=ExcludeReason.CONTEXT_MISSING,
                    reason=f"cannot judge: {norm.stop.message}",
                )
                for r in pool
            ]
            return MatchResult(
                status=Status.CONTEXT_REQUIRED,
                message=norm.stop.message,
                records=records,
                conflicts=[],
                flags=[FlagOut(flag=Flag.MISSING_CONTEXT, detail="cancer")],
                **base,
            )

        records, shown = [], []
        progressed = {t.lower(): t for t in norm.progressed_therapies}
        flagged_therapies: set[str] = set()
        for record in pool:
            alteration = tree_relation(record.profile_tree, norm, self.catalog)
            disease = disease_relation(record, norm, self.parents)
            outcome, reason, notes = classify(alteration, disease, record.disease)
            hits = sorted(
                progressed[t.lower()] for t in record.therapies if t.lower() in progressed
            )
            if hits and record.evidence_type is EvidenceType.PREDICTIVE:
                notes.append(f"case progressed on {', '.join(hits)}")
                flagged_therapies.update(hits)
            if record.flagged:
                notes.append("curator flag: CIViC marks this record for re-review")
            records.append(
                RecordMatch(
                    eid=record.eid,
                    profile=record.profile_name,
                    disease=record.disease,
                    outcome=outcome,
                    reason=reason,
                    notes=notes,
                )
            )
            if isinstance(outcome, MatchClass):
                shown.append((record, outcome, disease))

        flags = [
            FlagOut(flag=Flag.PRIOR_THERAPY_PROGRESSED, detail=t) for t in sorted(flagged_therapies)
        ]
        flags += [
            FlagOut(flag=Flag.FUSION_PARTNER_UNKNOWN, detail=a.gene)
            for a in norm.alterations
            if a.allele.fusion is not None and a.allele.fusion.five is None
        ]
        headlines = {}
        for section, evidence_type in (
            ("predictive", EvidenceType.PREDICTIVE),
            ("prognostic", EvidenceType.PROGNOSTIC),
        ):
            in_section = [o for r, o, _ in shown if r.evidence_type is evidence_type]
            exact = MatchClass.EXACT in in_section
            headlines[section] = Headline.EXACT_EVIDENCE if exact else Headline.NO_EXACT_EVIDENCE
            if not exact and in_section:
                flags.append(FlagOut(flag=Flag.BROADER_ONLY, detail=section))
        return MatchResult(
            status=Status.BRIEF,
            disease=norm.disease,
            records=records,
            conflicts=find_conflicts(shown),
            flags=flags,
            **headlines,
            **base,
        )


def compare(result: MatchResult, label: LabelFile) -> list[str]:
    """Every way the matcher's result disagrees with the label. An empty list means it conforms."""
    problems = []
    expected = label.expected
    if result.status is not expected.status:
        problems.append(
            f"status: expected {expected.status}, got {result.status} ({result.message})"
        )
    for section in ("predictive", "prognostic"):
        want, got = getattr(expected, section), getattr(result, section)
        if want != got:
            problems.append(f"{section} headline: expected {want}, got {got}")
    for item in label.must_include:
        rec = result.outcome(item.eid)
        if rec is None:
            problems.append(f"must_include EID {item.eid}: not in the candidate pool")
        elif rec.outcome != item.match_class:
            problems.append(
                f"must_include EID {item.eid}: expected {item.match_class}, "
                f"got {rec.outcome} ({rec.reason})"
            )
    for item in label.must_exclude_from_main:
        rec = result.outcome(item.eid)
        if rec is None:
            problems.append(f"must_exclude EID {item.eid}: not in the candidate pool")
        elif rec.outcome != item.reason:
            problems.append(
                f"must_exclude EID {item.eid}: expected {item.reason}, "
                f"got {rec.outcome} ({rec.reason})"
            )
    for conflict in label.required_conflicts:
        wanted = set(conflict.eids)
        if not any(c.kind is conflict.kind and wanted <= set(c.eids) for c in result.conflicts):
            found = [(c.kind.value, c.eids) for c in result.conflicts if wanted & set(c.eids)]
            problems.append(
                f"conflict {conflict.kind} {sorted(wanted)} not found (overlapping: {found})"
            )
    for flag in label.required_flags:
        if not any(
            f.flag is flag.flag
            and (flag.detail is None or (f.detail or "").lower() == flag.detail.lower())
            for f in result.flags
        ):
            problems.append(f"flag {flag.flag} ({flag.detail}) not raised")
    return problems
