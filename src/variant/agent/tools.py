"""The agent's tools (Plan 05, D2): thin, typed wrappers over the built and tested code.

Results are compact on purpose: match_case returns the records that apply in full, and the rest
as counts. Every EID a tool hands to the model is recorded in `seen_eids`, so the assembler can
reject citations the model never received.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from variant.cases import CaseFile
from variant.match.matcher import Matcher
from variant.match.result import MatchResult
from variant.normalize.case import Stop, normalize_alteration, normalize_cancer

MAX_GET_RECORDS = 20


class ToolArgumentError(ValueError):
    """Bad arguments from the model; the message goes back to it so it can correct itself."""


@dataclass
class ToolContext:
    matcher: Matcher
    case: CaseFile  # as written; the agent sees the same fields in its first message
    seen_eids: set[int] = field(default_factory=set)
    last_match: MatchResult | None = None
    normalize_calls: dict[str, int] = field(default_factory=dict)


def _string(args: dict, name: str, required: bool = True) -> str | None:
    value = args.get(name)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ToolArgumentError(f"'{name}' must be a non-empty string")
    return value


def _pairs(args: dict, name: str) -> list[dict[str, str]]:
    value = args.get(name, [])
    if not isinstance(value, list) or not all(
        isinstance(v, dict) and isinstance(v.get("gene"), str) and isinstance(v.get("text"), str)
        for v in value
    ):
        raise ToolArgumentError(
            f'\'{name}\' must be a list of {{"gene": ..., "text": ...}} objects'
        )
    return value


def normalize_alteration_tool(ctx: ToolContext, args: dict) -> dict[str, Any]:
    gene, text = _string(args, "gene").upper(), _string(args, "text")
    ctx.normalize_calls[gene] = ctx.normalize_calls.get(gene, 0) + 1
    result = normalize_alteration(gene, text, ctx.matcher.catalog, ctx.matcher.proteins)
    if isinstance(result, Stop):
        return {"ok": False, "status": result.status.value, "message": result.message}
    change = result.allele.change.canonical if result.allele.change else None
    return {
        "ok": True,
        "canonical": result.canonical,
        "text_to_use": change or text,
        "civic_variant_id": result.allele.variant_id,
        "containing_categories": list(result.containing),
    }


def normalize_cancer_tool(ctx: ToolContext, args: dict) -> dict[str, Any]:
    result = normalize_cancer(_string(args, "text"), ctx.matcher.cancers)
    if isinstance(result, Stop):
        return {"ok": False, "status": result.status.value, "message": result.message}
    disease, context = result
    return {"ok": True, "disease": disease, "context": context.value}


def match_case_tool(ctx: ToolContext, args: dict) -> dict[str, Any]:
    alterations = _pairs(args, "alterations")
    if not alterations:
        raise ToolArgumentError("'alterations' must list at least one {gene, text}")
    negatives = _pairs(args, "negatives")
    therapies = args.get("progressed_therapies", [])
    if not isinstance(therapies, list) or not all(isinstance(t, str) for t in therapies):
        raise ToolArgumentError("'progressed_therapies' must be a list of strings")
    cancer = args.get("cancer")
    if cancer is not None and not isinstance(cancer, str):
        raise ToolArgumentError("'cancer' must be a string or null")
    original = ctx.case
    try:
        case = CaseFile.model_validate(
            {
                "schema_version": 1,
                "id": original.id,
                "question": original.question,
                "context": {
                    "cancer": cancer,
                    "stage": original.context.stage,
                    "specimen": original.context.specimen,
                    "prior_therapies": [{"therapy": t, "outcome": "progressed"} for t in therapies],
                },
                "alterations": [
                    {"gene": a["gene"].upper(), "reported": a["text"]} for a in alterations
                ],
                "negative_findings": [
                    {"gene": n["gene"].upper(), "reported": n["text"]} for n in negatives
                ],
            }
        )
    except ValidationError as exc:
        raise ToolArgumentError(f"invalid case: {exc.errors()[0]['msg']}") from None
    result = ctx.matcher.match(case)
    ctx.last_match = result
    evidence = ctx.matcher.evidence
    shown = []
    for r in result.records:
        if not r.shown:
            continue
        e = evidence[r.eid]
        shown.append(
            {
                "eid": r.eid,
                "class": r.outcome.value,
                "section": e.evidence_type.value.lower(),
                "therapies": e.therapies,
                "significance": e.significance.value,
                "direction": e.direction.value,
                "level": e.level.value,
                "profile": e.profile_name,
                "disease": e.disease,
                "why": r.reason,
                "notes": r.notes,
            }
        )
    ctx.seen_eids.update(s["eid"] for s in shown)
    for c in result.conflicts:
        ctx.seen_eids.update(c.eids)
    groups: dict[tuple[str, str], int] = {}
    for r in result.records:
        if not r.shown:
            key = (r.outcome.value, r.profile)
            groups[key] = groups.get(key, 0) + 1
    top = sorted(groups.items(), key=lambda kv: -kv[1])[:10]
    return {
        "status": result.status.value,
        "message": result.message,
        "disease": result.disease,
        "alterations": [a.model_dump() for a in result.alterations],
        "predictive_headline": result.predictive.value if result.predictive else None,
        "prognostic_headline": result.prognostic.value if result.prognostic else None,
        "flags": [f.model_dump(mode="json") for f in result.flags],
        "conflicts": [c.model_dump(mode="json") for c in result.conflicts],
        "shown_records": shown,
        "does_not_apply": {
            "total": sum(groups.values()),
            "largest_groups": [{"reason": k[0], "profile": k[1], "count": n} for k, n in top],
        },
    }


def get_records_tool(ctx: ToolContext, args: dict) -> dict[str, Any]:
    eids = args.get("eids")
    if not isinstance(eids, list) or not eids or not all(isinstance(e, int) for e in eids):
        raise ToolArgumentError("'eids' must be a non-empty list of integers")
    if len(eids) > MAX_GET_RECORDS:
        raise ToolArgumentError(f"at most {MAX_GET_RECORDS} EIDs per call")
    out, missing = [], []
    for eid in eids:
        record = ctx.matcher.evidence.get(eid)
        if record is None:
            missing.append(eid)
            continue
        ctx.seen_eids.add(eid)
        out.append(record.model_dump(mode="json", exclude={"profile_tree", "civic_url"}))
    return {"records": out, "not_in_snapshot": missing}


TOOLS = {
    "normalize_alteration": normalize_alteration_tool,
    "normalize_cancer": normalize_cancer_tool,
    "match_case": match_case_tool,
    "get_records": get_records_tool,
}

_PAIR = {
    "type": "object",
    "properties": {"gene": {"type": "string"}, "text": {"type": "string"}},
    "required": ["gene", "text"],
    "additionalProperties": False,
}


def _function(name: str, description: str, parameters: dict) -> dict:
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


def tool_schemas(answer_schema: dict) -> list[dict]:
    return [
        _function(
            "normalize_alteration",
            "Turn one reported alteration into Variant's canonical form, "
            "or get the exact reason it "
            "can't be. Pass one alteration per call (e.g. gene 'EGFR', text 'L858R').",
            {
                "type": "object",
                "properties": {"gene": {"type": "string"}, "text": {"type": "string"}},
                "required": ["gene", "text"],
                "additionalProperties": False,
            },
        ),
        _function(
            "normalize_cancer",
            "Map cancer text to a disease and its context. 'context_required' means the text is "
            "missing or not specific enough: ask the researcher instead of guessing.",
            {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
                "additionalProperties": False,
            },
        ),
        _function(
            "match_case",
            "Classify every CIViC record for the case with Variant's tested rules. "
            "Use the texts that normalized successfully. "
            "Returns the records that apply in full and the rest as counts.",
            {
                "type": "object",
                "properties": {
                    "alterations": {"type": "array", "items": _PAIR},
                    "cancer": {"type": ["string", "null"]},
                    "negatives": {"type": "array", "items": _PAIR},
                    "progressed_therapies": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["alterations", "cancer", "negatives", "progressed_therapies"],
                "additionalProperties": False,
            },
        ),
        _function(
            "get_records",
            f"Fetch snapshot fields for up to {MAX_GET_RECORDS} EIDs, "
            "to check what you are about to cite.",
            {
                "type": "object",
                "properties": {"eids": {"type": "array", "items": {"type": "integer"}}},
                "required": ["eids"],
                "additionalProperties": False,
            },
        ),
        _function(
            "submit_answer",
            "Finish the run with your structured answer. This must be your last call.",
            answer_schema,
        ),
    ]


def run_tool(ctx: ToolContext, name: str, raw_arguments: str) -> dict[str, Any]:
    """Run a tool; argument problems come back as {'error': ...} for the model to fix."""
    try:
        args = json.loads(raw_arguments or "{}")
        if not isinstance(args, dict):
            raise ToolArgumentError("arguments must be a JSON object")
        return TOOLS[name](ctx, args)
    except json.JSONDecodeError as exc:
        return {"error": f"arguments are not valid JSON: {exc.msg}"}
    except ToolArgumentError as exc:
        return {"error": str(exc)}
