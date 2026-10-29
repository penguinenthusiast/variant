"""Scripted stand-ins for an LLM, so every agent test runs offline and free.

OracleClient plays a careful agent: normalize each alteration, normalize the cancer, match, then
submit exactly what the tools returned. ScriptedClient replays a fixed list of turns, for testing
how the loop handles bad behavior.
"""

import json
from dataclasses import dataclass, field

from variant.agent.client import ChatResult, ToolCall


def _call(name: str, args: dict, i: int) -> ToolCall:
    return ToolCall(id=f"call_{name}_{i}", name=name, arguments=json.dumps(args))


def _case(messages: list[dict]) -> dict:
    text = next(m["content"] for m in messages if m["role"] == "user")
    return json.loads(text.split("\n", 1)[1])


def _results(messages: list[dict]) -> dict[str, list[dict]]:
    names = {}
    for m in messages:
        for c in m.get("tool_calls", []) or []:
            names[c["id"]] = c["function"]["name"]
    out: dict[str, list[dict]] = {}
    for m in messages:
        if m["role"] == "tool":
            out.setdefault(names.get(m["tool_call_id"], "?"), []).append(json.loads(m["content"]))
    return out


def answer_from_match(match: dict, alterations: list[dict], cancer: str | None) -> dict:
    shown = match["shown_records"]

    def headline(section: str) -> dict | None:
        value = match[f"{section}_headline"]
        if value is None:
            return None
        eids = [s["eid"] for s in shown if s["section"] == section and s["class"] == "exact"]
        sentence = (
            f"Exact {section} evidence: EID {', '.join(map(str, eids[:6]))}."
            if eids
            else f"No exact {section} evidence for this case."
        )
        return {"headline": value, "sentence": sentence}

    return {
        "status": match["status"],
        "message": match["message"],
        "normalized_alterations": alterations,
        "normalized_cancer": cancer,
        "presented": [
            {
                "eid": s["eid"],
                "match_class": s["class"],
                "section": s["section"],
                "level": s["level"],
                "significance": s["significance"],
                "direction": s["direction"],
            }
            for s in shown
        ],
        "predictive": headline("predictive"),
        "prognostic": headline("prognostic"),
        "conflicts": [
            {
                "kind": c["kind"],
                "eids": c["eids"],
                "sentence": "Both sides are shown; neither is resolved.",
            }
            for c in match["conflicts"]
        ],
        "flags": match["flags"],
        "unknowns": [],
    }


@dataclass
class OracleClient:
    """Follows the rules exactly, without repairing messy text."""

    edit_answer: object = None  # optional callable(answer dict) -> answer dict, to inject a fault
    calls: int = 0

    def chat(self, model, messages, tools, run=0):
        self.calls += 1
        case = _case(messages)
        done = _results(messages)
        alterations = case["alterations"]
        if "normalize_alteration" not in done:
            return ChatResult(
                None,
                [
                    _call("normalize_alteration", {"gene": a["gene"], "text": a["reported"]}, i)
                    for i, a in enumerate(alterations)
                ],
                100,
                20,
                0.001,
            )
        cancer = case["context"]["cancer"]
        if cancer is not None and "normalize_cancer" not in done:
            return ChatResult(
                None, [_call("normalize_cancer", {"text": cancer}, 0)], 100, 20, 0.001
            )
        failed = [r for r in done["normalize_alteration"] if not r.get("ok")]
        cancer_result = (done.get("normalize_cancer") or [{}])[0]
        if failed or cancer is None or not cancer_result.get("ok"):
            stop = (
                failed[0]
                if failed
                else (
                    cancer_result
                    if cancer is not None
                    else {"status": "context_required", "message": "Which cancer type is this?"}
                )
            )
            answer = {
                "status": stop["status"],
                "message": stop["message"],
                "normalized_alterations": [],
                "normalized_cancer": None,
                "presented": [],
                "flags": [],
                "unknowns": [],
            }
            if stop["status"] == "context_required":
                answer["flags"] = [{"flag": "missing_context", "detail": "cancer"}]
            return self._submit(answer)
        used = [
            {"gene": a["gene"], "text": r["text_to_use"]}
            for a, r in zip(alterations, done["normalize_alteration"], strict=True)
        ]
        if "match_case" not in done:
            args = {
                "alterations": used,
                "cancer": cancer_result["disease"],
                "negatives": [
                    {"gene": n["gene"], "text": n["reported"]} for n in case["negative_findings"]
                ],
                "progressed_therapies": [
                    p["therapy"]
                    for p in case["context"]["prior_therapies"]
                    if p["outcome"] == "progressed"
                ],
            }
            return ChatResult(None, [_call("match_case", args, 0)], 3000, 40, 0.01)
        return self._submit(
            answer_from_match(done["match_case"][0], used, cancer_result["disease"])
        )

    def _submit(self, answer: dict) -> ChatResult:
        if callable(self.edit_answer):
            answer = self.edit_answer(answer)
        return ChatResult(None, [_call("submit_answer", answer, 0)], 4000, 800, 0.02)


@dataclass
class ScriptedClient:
    """Replays fixed turns; each turn is a list of (tool name, arguments) or a plain text reply."""

    turns: list = field(default_factory=list)
    calls: int = 0

    def chat(self, model, messages, tools, run=0):
        turn = self.turns[min(self.calls, len(self.turns) - 1)]
        self.calls += 1
        if isinstance(turn, str):
            return ChatResult(turn, [], 10, 10, 0.0)
        return ChatResult(
            None,
            [
                ToolCall(
                    id=f"c{self.calls}_{i}",
                    name=n,
                    arguments=a if isinstance(a, str) else json.dumps(a),
                )
                for i, (n, a) in enumerate(turn)
            ],
            10,
            10,
            0.0,
        )
