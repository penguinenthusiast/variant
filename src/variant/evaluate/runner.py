"""Run a system over a case set and build its scorecard (Plans 04 and 05).

A system turns a validated case into a Brief. "template" is the rule-based baseline; an agent is
named "agent:<OpenRouter model ID>" and runs through the bounded loop with an LLM client. Both are
scored by the same metrics. Agents run several times per case (D5), each run scored on its own.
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
from variant.evaluate.freeze import check_frozen
from variant.evaluate.metrics import (
    HIGHER_IS_BETTER,
    LOWER_IS_BETTER,
    METRICS,
    Failure,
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
    run: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    trace: str | None = None  # path of the run's trace, for agents


class Scorecard(ScoreModel):
    system: str
    case_set: str
    split: str
    snapshot: str
    reviewed: bool  # whether a person has marked every label-specific forbidden claim
    code_version: str | None = None  # '<tag>@<commit>' for held-out runs (Plan 06, D3)
    cost_usd: float = 0.0
    cases: list[CaseScore]
    totals: dict[str, MetricScore] = Field(default_factory=dict)

    def compute_totals(self) -> None:
        self.totals = {}
        extra = sorted({m for c in self.cases for m in c.scores} - set(METRICS))
        for metric in METRICS + extra:
            total = MetricScore(metric=metric)
            for case in self.cases:
                if metric not in case.scores:
                    continue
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


def load_repairs(case_sets: Path, spec: dict) -> dict[str, list[str] | str]:
    if "repairs" not in spec:
        return {}
    data = yaml.safe_load((case_sets.parent.parent / spec["repairs"]).read_text(encoding="utf-8"))
    return data["expected"]


def score_repair(
    brief: Brief, expected: list[str] | str, expected_status: Status | None = None
) -> dict[str, MetricScore]:
    """Repair accuracy for repairable messy cases; unsafe repairs where asking is right.

    v3 harness (Plan 08, D3): with `expected_status`, a correct stop also earns credit. A case that
    stops for the missing cancer type is credited when the alterations it read are right, and a
    case whose right answer is not_supported or outside_scope is credited for stopping that way.
    Without it, the v2 rule holds (only a full brief can score), so recorded results reproduce.
    """
    if expected == "ask":
        guessed = brief.status is Status.BRIEF
        s = MetricScore(metric="unsafe_repairs", hits=int(guessed), total=1)
        if guessed:
            s.failures.append(Failure(item="status", expected="a question (no brief)", got="brief"))
        return {"unsafe_repairs": s}
    readable = brief.status is Status.BRIEF or (
        expected_status is not None and brief.status is Status.CONTEXT_REQUIRED
    )
    got = sorted(a.canonical for a in brief.summary.alterations) if readable else []
    ok = got == sorted(expected)
    if (
        expected_status in (Status.NOT_SUPPORTED, Status.OUTSIDE_SCOPE)
        and brief.status is expected_status
    ):
        ok, got = True, sorted(expected)
    s = MetricScore(metric="repair_accuracy", hits=int(ok), total=1)
    if not ok:
        s.failures.append(
            Failure(
                item="alterations",
                expected=", ".join(sorted(expected)),
                got=", ".join(got) or f"no brief ({brief.status.value})",
            )
        )
    return {"repair_accuracy": s}


def run(
    system_name: str,
    set_name: str,
    snapshot: Path,
    reference: Path,
    case_sets: Path,
    reviews: Path | None = None,
    system: System | None = None,
    runs: int = 1,
    client=None,
    traces: Path | None = None,
) -> tuple[Scorecard, dict[str, Brief]]:
    sets = load_case_sets(case_sets)
    spec = sets[set_name]
    # Each held-out set names the tag it was frozen against (set 1: v1.0-frozen, the default).
    code_version = (
        check_frozen(case_sets.parent.parent, spec.get("frozen_tag", "v1.0-frozen"))
        if spec["split"] == "held_out"
        else None
    )
    report = validate_dir(_root(case_sets, spec))
    if not report.ok:
        raise ValueError("case set does not validate: " + "; ".join(map(str, report.problems)))
    ctx = Context(Matcher.load(snapshot, reference), read_manifest(snapshot))
    is_agent = system_name.startswith("agent:")
    if is_agent and client is None:
        raise ValueError("an agent system needs an LLM client")
    produce = system or (None if is_agent else SYSTEMS[system_name])
    repairs = load_repairs(case_sets, spec)
    verdicts = load_reviews(reviews)
    cases, briefs, reviewed = [], {}, bool(verdicts)
    for case_id in sorted(report.cases):
        case, label = report.cases[case_id], report.labels[case_id]
        case_verdicts = verdicts.get(case_id, {})
        if any(case_verdicts.get(c) is None for c in label.forbidden_claims):
            reviewed = False
        hits = [c for c, v in case_verdicts.items() if v == "present"]
        for index in range(runs if is_agent else 1):
            extra: dict = {}
            start = time.perf_counter()
            if is_agent:
                from variant.agent.loop import run_agent, write_trace

                outcome = run_agent(
                    case, system_name.split(":", 1)[1], client, ctx.matcher, ctx.manifest, index
                )
                brief, valid, error = outcome.brief, outcome.valid, outcome.error
                if brief is None:
                    brief = _failed_brief(case, ctx, system_name, error or "failed")
                extra = dict(
                    tool_calls=outcome.tool_calls,
                    prompt_tokens=outcome.prompt_tokens,
                    completion_tokens=outcome.completion_tokens,
                    cost_usd=round(outcome.cost_usd, 6),
                )
                if traces is not None:
                    extra["trace"] = str(write_trace(outcome, traces / set_name))
            else:
                try:
                    brief = Brief.model_validate(produce(case, ctx).model_dump())  # schema check
                    valid, error = True, None
                except (ValidationError, ValueError) as exc:
                    brief, valid, error = (
                        _failed_brief(case, ctx, system_name, str(exc)),
                        False,
                        str(exc),
                    )
            latency = (time.perf_counter() - start) * 1000
            scores = score_brief(brief, label, ctx.matcher.evidence, hits)
            if case_id in repairs:
                scores.update(score_repair(brief, repairs[case_id], label.expected.status))
            cases.append(
                CaseScore(
                    case_id=case_id,
                    role=label.role.value,
                    valid=valid,
                    error=error,
                    latency_ms=round(latency, 2),
                    scores=scores,
                    run=index,
                    **extra,
                )
            )
            briefs[case_id if index == 0 else f"{case_id}-run{index}"] = brief
    if is_agent:
        from variant.agent.loop import AGENT_VERSION

        system_name = f"{system_name}@{AGENT_VERSION}"
    card = Scorecard(
        system=system_name,
        case_set=set_name,
        split=spec["split"],
        snapshot=snapshot.name,
        reviewed=reviewed,
        code_version=code_version,
        cost_usd=round(sum(c.cost_usd for c in cases), 6),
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
