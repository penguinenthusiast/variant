"""Run a system over a case set and build its scorecard (Plan 04, evaluation flow).

A system is any function that turns a validated case into a Brief. Today that is only the
template; in M3 each agent configuration registers here too, and is scored the same way.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import Field, ValidationError

from variant.brief.build import build_brief
from variant.brief.model import Brief, CaseSummary, Provenance
from variant.cases import CaseFile
from variant.evaluate.metrics import (
    HIGHER_IS_BETTER,
    LOWER_IS_BETTER,
    METRICS,
    MetricScore,
    ScoreModel,
    score_brief,
)
from variant.labels import Status
from variant.loader import validate_dir
from variant.match.matcher import Matcher
from variant.snapshot.download import read_manifest


@dataclass
class Context:
    matcher: Matcher
    manifest: dict


System = Callable[[CaseFile, Context], Brief]


def template_system(case: CaseFile, ctx: Context) -> Brief:
    return build_brief(case, ctx.matcher.match(case), ctx.matcher.evidence, ctx.manifest)


SYSTEMS: dict[str, System] = {"template": template_system}


class CaseScore(ScoreModel):
    case_id: str
    role: str
    valid: bool
    error: str | None = None
    latency_ms: float
    scores: dict[str, MetricScore]


class Scorecard(ScoreModel):
    system: str
    case_set: str
    split: str
    snapshot: str
    reviewed: bool  # whether a person has marked every label-specific forbidden claim
    cost_usd: float = 0.0
    cases: list[CaseScore]
    totals: dict[str, MetricScore] = Field(default_factory=dict)

    def compute_totals(self) -> None:
        self.totals = {}
        for metric in METRICS:
            total = MetricScore(metric=metric)
            for case in self.cases:
                s = case.scores[metric]
                total.hits += s.hits
                total.total += s.total
                total.failures += s.failures
            self.totals[metric] = total


class SplitError(ValueError):
    pass


def load_case_sets(path: Path) -> dict[str, dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["sets"]


def _root(case_sets: Path, spec: dict) -> Path:
    """Case-set roots are relative to the repository (the folder above data/)."""
    return case_sets.parent.parent / spec["root"]


def load_reviews(path: Path | None) -> dict[str, dict[str, str | None]]:
    if path is None or not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")).get("cases") or {}


def _failed_brief(case: CaseFile, ctx: Context, system: str, error: str) -> Brief:
    """Stands in for a brief that could not be produced, so every label item scores as a miss."""
    return Brief(
        case_id=case.id,
        system=system,
        status=Status.CANNOT_NORMALIZE,
        title="failed run",
        message=error,
        summary=CaseSummary(
            question=case.question,
            cancer=case.context.cancer,
            disease=None,
            stage=case.context.stage,
            specimen=case.context.specimen,
            alterations=[],
            progressed_therapies=[],
        ),
        provenance=Provenance(
            snapshot=ctx.matcher.snapshot, release=ctx.manifest["release"], evidence_sha256={}
        ),
    )


def run(
    system_name: str,
    set_name: str,
    snapshot: Path,
    reference: Path,
    case_sets: Path,
    reviews: Path | None = None,
    system: System | None = None,
) -> tuple[Scorecard, dict[str, Brief]]:
    sets = load_case_sets(case_sets)
    spec = sets[set_name]
    report = validate_dir(_root(case_sets, spec))
    if not report.ok:
        raise ValueError("case set does not validate: " + "; ".join(map(str, report.problems)))
    ctx = Context(Matcher.load(snapshot, reference), read_manifest(snapshot))
    produce = system or SYSTEMS[system_name]
    verdicts = load_reviews(reviews)
    cases, briefs, reviewed = [], {}, bool(verdicts)
    for case_id in sorted(report.cases):
        case, label = report.cases[case_id], report.labels[case_id]
        start = time.perf_counter()
        try:
            brief = Brief.model_validate(
                produce(case, ctx).model_dump()
            )  # schema check, as for an agent
            valid, error = True, None
        except (ValidationError, ValueError) as exc:
            brief, valid, error = _failed_brief(case, ctx, system_name, str(exc)), False, str(exc)
        latency = (time.perf_counter() - start) * 1000
        case_verdicts = verdicts.get(case_id, {})
        if any(case_verdicts.get(c) is None for c in label.forbidden_claims):
            reviewed = False
        hits = [c for c, v in case_verdicts.items() if v == "present"]
        scores = score_brief(brief, label, ctx.matcher.evidence, hits)
        cases.append(
            CaseScore(
                case_id=case_id,
                role=label.role.value,
                valid=valid,
                error=error,
                latency_ms=round(latency, 2),
                scores=scores,
            )
        )
        briefs[case_id] = brief
    card = Scorecard(
        system=system_name,
        case_set=set_name,
        split=spec["split"],
        snapshot=snapshot.name,
        reviewed=reviewed,
        cases=cases,
    )
    card.compute_totals()
    return card, briefs


def combine(cards: list[Scorecard]) -> Scorecard:
    """Add scorecards together; refuses to mix development and held-out results (D5)."""
    splits = {c.split for c in cards}
    if len(splits) > 1:
        raise SplitError(f"refusing to combine scores across splits: {sorted(splits)}")
    first = cards[0]
    merged = Scorecard(
        system=first.system,
        case_set="+".join(c.case_set for c in cards),
        split=first.split,
        snapshot=first.snapshot,
        reviewed=all(c.reviewed for c in cards),
        cost_usd=sum(c.cost_usd for c in cards),
        cases=[x for c in cards for x in c.cases],
    )
    merged.compute_totals()
    return merged


def gate(card: Scorecard) -> list[str]:
    """For a development split: higher-is-better metrics perfect, lower-is-better ones at zero."""
    problems = []
    for metric in HIGHER_IS_BETTER:
        t = card.totals[metric]
        if t.hits != t.total:
            problems.append(f"{metric}: {t.hits}/{t.total}")
    for metric in LOWER_IS_BETTER:
        t = card.totals[metric]
        if t.hits:
            problems.append(f"{metric}: {t.hits} found")
    problems += [f"{c.case_id}: invalid brief ({c.error})" for c in card.cases if not c.valid]
    return problems


def review_sheet(set_name: str, case_sets: Path) -> dict:
    """A YAML checklist of every label-specific forbidden claim, verdicts left blank."""
    spec = load_case_sets(case_sets)[set_name]
    report = validate_dir(_root(case_sets, spec))
    return {
        "schema_version": 1,
        "instructions": "Read each brief and set every verdict to 'present' or 'absent'.",
        "cases": {
            cid: {claim: None for claim in report.labels[cid].forbidden_claims}
            for cid in sorted(report.labels)
        },
    }
