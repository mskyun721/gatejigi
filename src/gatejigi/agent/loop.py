"""The request, tool call, result loop of an API run. It knows no provider and no tool by name."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from gatejigi.agent.tools import ToolResult

USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)
# Why the model stopped -> how the run ended.
_ENDINGS = {"end_turn": "done", "refusal": "refused", "max_tokens": "truncated"}


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: object


@dataclass(frozen=True)
class Reply:
    content: object  # the provider's own blocks, sent back unchanged on the next request
    texts: tuple[str, ...]
    calls: tuple[ToolCall, ...]
    stop_reason: str
    usage: dict[str, int]
    model: str = ""  # the model that answered, when it differs from the one asked for
    detail: str = ""


class Provider(Protocol):
    def send(self, system: str, messages: list[dict], tools: list[dict]) -> Reply: ...


class Tools(Protocol):
    def specs(self) -> list[dict]: ...

    def call(self, name: str, args: object) -> ToolResult: ...


@dataclass
class RunResult:
    status: str = "turn-limit"  # done | refused | truncated | stopped | turn-limit | cost-limit
    turns: int = 0
    usage: dict[str, int] = field(default_factory=lambda: dict.fromkeys(USAGE_KEYS, 0))
    tools: Counter = field(default_factory=Counter)
    refused: int = 0  # tool calls the guard or the person stopped
    models: list[str] = field(default_factory=list)
    detail: str = ""
    cost_usd: float | None = None  # estimated; None when the model has no known price


def run_loop(
    provider: Provider,
    tools: Tools,
    system: str,
    task: str,
    *,
    max_turns: int,
    cost: Callable[[Reply], float] | None = None,
    max_cost_usd: float | None = None,
    on_text: Callable[[str], None] = lambda text: None,
    on_call: Callable[[ToolCall, ToolResult], None] = lambda call, result: None,
) -> RunResult:
    result = RunResult(cost_usd=0.0 if cost else None)
    specs = tools.specs()
    messages: list[dict] = [{"role": "user", "content": task}]
    while result.turns < max_turns:
        # Checked before a request, so the last one can go past the limit by its own cost.
        if max_cost_usd is not None and (result.cost_usd or 0.0) >= max_cost_usd:
            result.status = "cost-limit"
            result.detail = f"비용 상한 {max_cost_usd:g}달러에 도달"
            return result
        reply = provider.send(system, messages, specs)
        result.turns += 1
        for key in USAGE_KEYS:
            result.usage[key] += reply.usage.get(key, 0)
        if cost:
            result.cost_usd += cost(reply)
        if reply.model and reply.model not in result.models:
            result.models.append(reply.model)
        for text in reply.texts:
            on_text(text)
        messages.append({"role": "assistant", "content": reply.content})
        if reply.stop_reason == "pause_turn":
            continue
        # Tools run only on a reply that ended to call them: a cut-off or refused reply can
        # carry a half-written call.
        if reply.stop_reason != "tool_use":
            result.status = _ENDINGS.get(reply.stop_reason, "stopped")
            result.detail = reply.detail or (
                "" if result.status == "done" else f"stop_reason: {reply.stop_reason}"
            )
            return result
        outcomes = []
        for call in reply.calls:
            outcome = tools.call(call.name, call.input)
            result.tools[call.name] += 1
            result.refused += outcome.refused
            on_call(call, outcome)
            outcomes.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": outcome.text,
                    "is_error": outcome.is_error,
                }
            )
        messages.append({"role": "user", "content": outcomes})
    result.detail = f"최대 {max_turns}턴에 도달"
    return result
