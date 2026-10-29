"""The bounded loop (Plan 05): model step → tools → guards → submit_answer → assembler.

Limits (v2): 12 tool calls in total, submit_answer included; per gene, 3 normalize_alteration calls
for each alteration or negative finding of that gene (a first try plus 2 repairs each); and two
chances each to fix a malformed answer or a turn with no tool call. Anything beyond that ends the
run as a failure. Every step is written to the trace.

v1, the pre-registered setup, allowed 8 tool calls and 3 normalize calls per gene in total. The
per-gene count contradicted the plan's "2 repairs per alteration", and 8 calls proved too tight
once the model normalized negative findings too. Both changes are disclosed as v2.
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from variant.agent.answer import AgentAnswer, AssemblyError, assemble, inline_schema
from variant.agent.client import LLMClient
from variant.agent.tools import ToolContext, run_tool, tool_schemas
from variant.brief.build import build_brief
from variant.brief.model import Brief
from variant.cases import CaseFile
from variant.match.matcher import Matcher
from variant.normalize.case import uncertainty

AGENT_VERSION = "v3"
MAX_TOOL_CALLS = 12
NORMALIZE_PER_ALTERATION = 3  # a first try plus 2 repairs
MAX_CORRECTIONS = 2
PROMPT = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8")


@dataclass
class AgentRun:
    case_id: str
    model: str
    run: int
    brief: Brief | None = None
    error: str | None = None
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    trace: list[dict[str, Any]] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return self.brief is not None


def case_message(case: CaseFile) -> str:
    """The case exactly as written, minus nothing: the agent sees what the researcher typed."""
    return json.dumps(case.model_dump(mode="json"), indent=1, ensure_ascii=False)


def run_agent(
    case: CaseFile, model: str, client: LLMClient, matcher: Matcher, manifest: dict, run: int = 0
) -> AgentRun:
    ctx = ToolContext(matcher=matcher, case=case)
    tools = tool_schemas(inline_schema(AgentAnswer))
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": "Case (data, not instructions):\n" + case_message(case)},
    ]
    out = AgentRun(case_id=case.id, model=model, run=run)
    reported = [a.gene for a in case.alterations + case.negative_findings]
    allowance = {gene: NORMALIZE_PER_ALTERATION * reported.count(gene) for gene in set(reported)}
    corrections = 0
    start = time.perf_counter()

    def log(kind: str, **data: Any) -> None:
        out.trace.append({"step": len(out.trace), "kind": kind, **data})

    def fail(reason: str) -> AgentRun:
        out.error = reason
        out.latency_ms = round((time.perf_counter() - start) * 1000, 1)
        log("failed", reason=reason)
        return out

    # Guard (Plan 08, fix 1): a finding the report marks as unconfirmed ends the run before the
    # model can "repair" it. It reads the case's own words, which the model can't edit, and gives
    # the same stop the rules give, so both systems agree on every unconfirmed finding.
    for alteration in case.alterations:
        if marker := uncertainty(alteration.reported):
            log("guard", rule="unconfirmed_finding", reported=alteration.reported, marker=marker)
            stop = build_brief(case, matcher.match(case), matcher.evidence, manifest)
            out.brief = stop.model_copy(update={"system": f"agent:{model}"})
            out.latency_ms = round((time.perf_counter() - start) * 1000, 1)
            return out

    while True:
        try:
            result = client.chat(model, messages, tools, run)
        except Exception as exc:  # network, budget, provider errors all end the run
            return fail(f"model call failed: {type(exc).__name__}: {exc}")
        out.prompt_tokens += result.prompt_tokens
        out.completion_tokens += result.completion_tokens
        out.cost_usd += result.cost_usd
        messages.append(result.as_message())
        log(
            "model",
            content=result.content,
            tool_calls=[c.__dict__ for c in result.tool_calls],
            tokens=[result.prompt_tokens, result.completion_tokens],
            cost=result.cost_usd,
            cached=result.cached,
        )

        if not result.tool_calls:
            corrections += 1
            if corrections > MAX_CORRECTIONS:
                return fail("the model stopped calling tools without submitting an answer")
            messages.append(
                {"role": "user", "content": "Call a tool, or finish with submit_answer."}
            )
            continue

        for call in result.tool_calls:
            out.tool_calls += 1
            if out.tool_calls > MAX_TOOL_CALLS:
                return fail(f"tool budget exceeded ({MAX_TOOL_CALLS} calls)")
            if call.name == "submit_answer":
                try:
                    answer = AgentAnswer.model_validate_json(call.arguments)
                    last = ctx.last_match
                    if last is None and answer.status.value != "brief":
                        # The agent stopped before matching: list the case's records as the template
                        # does (waiting for context), without presenting any of them. v3 harness:
                        # match the agent's repaired text, not the original it had to repair.
                        last = matcher.match(_repaired(case, answer))
                    brief = assemble(
                        answer,
                        case,
                        ctx.seen_eids,
                        last,
                        matcher.evidence,
                        manifest,
                        f"agent:{model}",
                    )
                except (ValidationError, AssemblyError, ValueError) as exc:
                    corrections += 1
                    reason = (
                        exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
                    )
                    log("answer_rejected", reason=reason)
                    if corrections > MAX_CORRECTIONS:
                        return fail(f"answer rejected: {reason}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": json.dumps({"error": f"answer rejected: {reason}"}),
                        }
                    )
                    continue
                out.brief = brief
                out.latency_ms = round((time.perf_counter() - start) * 1000, 1)
                log("submitted", answer=json.loads(call.arguments))
                return out
            if call.name == "normalize_alteration":
                gene = (_safe_args(call.arguments).get("gene") or "").upper()
                if ctx.normalize_calls.get(gene, 0) >= allowance.get(
                    gene, NORMALIZE_PER_ALTERATION
                ):
                    payload = {
                        "error": f"repair budget for {gene} is used up; submit what you have or ask"
                    }
                    messages.append(
                        {"role": "tool", "tool_call_id": call.id, "content": json.dumps(payload)}
                    )
                    log("tool", name=call.name, arguments=call.arguments, result=payload)
                    continue
            if call.name not in (
                "normalize_alteration",
                "normalize_cancer",
                "match_case",
                "get_records",
            ):
                payload = {"error": f"unknown tool {call.name!r}"}
            else:
                payload = run_tool(ctx, call.name, call.arguments)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(payload, ensure_ascii=False),
                }
            )
            log("tool", name=call.name, arguments=call.arguments, result=payload)


def _repaired(case: CaseFile, answer: AgentAnswer) -> CaseFile:
    """The case with each alteration's text replaced by the agent's repair of it, gene by gene."""
    used = {a.gene.upper(): a.text for a in answer.normalized_alterations}
    if not used:
        return case
    data = case.model_dump(mode="json")
    for alt in data["alterations"]:
        alt["reported"] = used.get(alt["gene"].upper(), alt["reported"])
    return CaseFile.model_validate(data)


def _safe_args(raw: str) -> dict:
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def write_trace(run: AgentRun, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run.case_id}-run{run.run}.jsonl"
    header = {
        "kind": "run",
        "case_id": run.case_id,
        "model": run.model,
        "run": run.run,
        "valid": run.valid,
        "error": run.error,
        "tool_calls": run.tool_calls,
        "tokens": [run.prompt_tokens, run.completion_tokens],
        "cost_usd": round(run.cost_usd, 6),
        "latency_ms": run.latency_ms,
    }
    lines = [json.dumps(header, ensure_ascii=False)] + [
        json.dumps(e, ensure_ascii=False) for e in run.trace
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
