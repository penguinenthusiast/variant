"""LLM access: OpenRouter through the standard OpenAI client, a response cache and a spend ledger.

Every caller talks to the `LLMClient` protocol, so tests substitute a scripted fake and never touch
the network. The real client reads OPENROUTER_API_KEY from the environment (load it with
`uv run --env-file .env`); the key is never written anywhere.
"""

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

OPENROUTER_URL = "https://openrouter.ai/api/v1"
BUDGET_USD = 10.0  # Plan 05, decision D6: a hard cap across all agent runs


class BudgetExceeded(RuntimeError):
    pass


class MissingKey(RuntimeError):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON text, exactly as the model produced it


@dataclass
class ChatResult:
    content: str | None
    tool_calls: list[ToolCall]
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    cached: bool = False
    model: str = ""

    def as_message(self) -> dict[str, Any]:
        """The assistant turn in OpenAI chat format, for appending to the conversation."""
        message: dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            message["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": c.arguments},
                }
                for c in self.tool_calls
            ]
        return message


class LLMClient(Protocol):
    def chat(
        self, model: str, messages: list[dict], tools: list[dict], run: int = 0
    ) -> ChatResult: ...


class OpenRouterClient:
    """One chat-completion call per step, temperature 0, with OpenRouter's usage accounting."""

    def __init__(self, api_key: str | None = None, timeout: float = 120.0):
        key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise MissingKey(
                "OPENROUTER_API_KEY is not set. Put it in variant/.env and run with "
                "`uv run --env-file .env variant ...`."
            )
        from openai import OpenAI  # imported here so offline use never needs the package

        self._client = OpenAI(base_url=OPENROUTER_URL, api_key=key, timeout=timeout)

    def chat(self, model: str, messages: list[dict], tools: list[dict], run: int = 0) -> ChatResult:
        response = self._client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=0,
            extra_body={"usage": {"include": True}},
            extra_headers={"X-Title": "Variant evidence agent (research)"},
        )
        choice = response.choices[0].message
        usage = response.usage
        cost = getattr(usage, "cost", None)
        if cost is None and usage is not None:
            cost = (usage.model_extra or {}).get("cost", 0.0)
        return ChatResult(
            content=choice.content,
            tool_calls=[
                ToolCall(id=c.id, name=c.function.name, arguments=c.function.arguments or "{}")
                for c in (choice.tool_calls or [])
            ],
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            cost_usd=float(cost or 0.0),
            model=getattr(response, "model", model),
        )


@dataclass
class Ledger:
    """Total spend across runs, persisted so the cap holds across separate commands."""

    path: Path
    limit_usd: float = BUDGET_USD
    spent_usd: float = 0.0
    calls: int = 0

    @classmethod
    def load(cls, path: Path, limit_usd: float = BUDGET_USD) -> "Ledger":
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(path, limit_usd, data["spent_usd"], data["calls"])
        return cls(path, limit_usd)

    def check(self) -> None:
        if self.spent_usd >= self.limit_usd:
            raise BudgetExceeded(
                f"spent ${self.spent_usd:.2f} of the ${self.limit_usd:.2f} cap; "
                "raise it deliberately "
                "in variant.agent.client.BUDGET_USD if more runs are needed"
            )

    def add(self, cost: float) -> None:
        self.spent_usd += cost
        self.calls += 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"spent_usd": round(self.spent_usd, 6), "calls": self.calls}, indent=1)
            + "\n",
            encoding="utf-8",
        )


@dataclass
class CachedClient:
    """Stores each response under a hash of its full request, so re-scoring never pays twice.

    The run index is part of the key: the three runs of a case are separate calls (D5).
    """

    inner: LLMClient
    folder: Path
    ledger: Ledger | None = None
    hits: int = field(default=0, init=False)

    def chat(self, model: str, messages: list[dict], tools: list[dict], run: int = 0) -> ChatResult:
        request = json.dumps([model, messages, tools, run], sort_keys=True, ensure_ascii=False)
        key = hashlib.sha256(request.encode("utf-8")).hexdigest()
        path = self.folder / key[:2] / f"{key}.json"
        if path.exists():
            self.hits += 1
            data = json.loads(path.read_text(encoding="utf-8"))
            data["tool_calls"] = [ToolCall(**c) for c in data["tool_calls"]]
            return ChatResult(**{**data, "cached": True, "cost_usd": 0.0})
        if self.ledger:
            self.ledger.check()
        result = self.inner.chat(model, messages, tools, run)
        if self.ledger:
            self.ledger.add(result.cost_usd)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {**result.__dict__, "tool_calls": [c.__dict__ for c in result.tool_calls]}
        path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return result
