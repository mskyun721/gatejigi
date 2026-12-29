"""Token usage from this host's session files. Only counters and labels are read, never text."""

import json
from collections.abc import Iterator
from pathlib import Path

from gatejigi.errors import GatejigiError
from gatejigi.hosts.base import Response, Transcript, UsageCodec, UsageEvent

USAGE_MARKER = "gatejigi hook usage"
EVENTS = ("Stop", "SubagentStop", "SessionEnd")
MAIN = "main"


def _agent_name(path: Path) -> str:
    try:
        name = json.loads(path.with_suffix(".meta.json").read_text("utf-8"))["agentType"]
    except (OSError, ValueError, KeyError, TypeError):
        name = None
    return name if isinstance(name, str) and name else "subagent"


def parse_event(payload: object) -> UsageEvent | None:
    """The session an event belongs to. None when the event names no session file."""
    if not isinstance(payload, dict):
        raise GatejigiError("hook 입력이 객체가 아님")
    session, main, cwd = (payload.get(k) for k in ("session_id", "transcript_path", "cwd"))
    if not all(isinstance(value, str) and value for value in (session, main, cwd)):
        return None
    path = Path(main).expanduser()
    # Every event sweeps the whole session: a file may still be behind when its own event fires,
    # and a session that is cut off never sends the last one.
    agents = sorted((path.with_suffix("") / "subagents").rglob("agent-*.jsonl"))
    return UsageEvent(
        session=session,
        cwd=cwd,
        transcripts=(
            Transcript(path, MAIN, ""),
            *(Transcript(p, _agent_name(p), p.stem) for p in agents),
        ),
        # A session closed before its first answer has nothing to read, and that is no error.
        answered=payload.get("hook_event_name") != "SessionEnd",
    )


def _count(usage: dict, key: str) -> int | None:
    value = usage.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def read_responses(path: Path) -> Iterator[Response]:
    """One item per answer of the model. The host writes a line per content block, each with
    the usage of the whole answer, so lines are joined by the answer's id."""
    found: dict[str, Response] = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if '"usage"' not in line:
                continue
            try:
                entry = json.loads(line)
                message = entry["message"]
                usage, ident, model = message["usage"], message["id"], message["model"]
            except (ValueError, KeyError, TypeError):
                continue  # other entries, or a last line that is still being written
            if entry.get("type") != "assistant" or not isinstance(usage, dict):
                continue
            if not isinstance(ident, str) or not isinstance(model, str) or model.startswith("<"):
                continue  # <...> marks text the host made up itself, no model was asked
            split = usage.get("cache_creation")
            branch = entry.get("gitBranch")
            found[ident] = Response(
                id=ident,
                at=str(entry.get("timestamp") or ""),
                model=model,
                branch=branch if isinstance(branch, str) else "",
                input=_count(usage, "input_tokens"),
                output=_count(usage, "output_tokens"),
                cache_read=_count(usage, "cache_read_input_tokens"),
                cache_write=_count(usage, "cache_creation_input_tokens"),
                cache_write_1h=_count(split, "ephemeral_1h_input_tokens")
                if isinstance(split, dict)
                else None,
            )
    yield from found.values()


def read_answers(path: Path, calls: frozenset[str]) -> dict[str, str]:
    """What became of these tool calls. A refused call is marked with the kind of refusal."""
    found: dict[str, str] = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if '"tool_result"' not in line:
                continue
            try:
                entry = json.loads(line)
                blocks = [b for b in entry["message"]["content"] if isinstance(b, dict)]
            except (ValueError, KeyError, TypeError):
                continue
            denial = entry.get("toolDenialKind")
            answer = "refused" if denial == "user-rejected" else "blocked" if denial else "ran"
            for block in blocks:
                call = block.get("tool_use_id")
                if isinstance(call, str) and call in calls:
                    found[call] = answer
    return found


def usage_registered(text: str) -> bool:
    """True when every event that usage is read on calls the usage hook."""
    try:
        hooks = json.loads(text)["hooks"]
        return all(
            any(
                USAGE_MARKER in hook["command"] for entry in hooks[event] for hook in entry["hooks"]
            )
            for event in EVENTS
        )
    except (ValueError, KeyError, TypeError):
        return False


USAGE = UsageCodec(
    parse=parse_event,
    read=read_responses,
    answers=read_answers,
    warn=lambda text: json.dumps({"systemMessage": text}, ensure_ascii=False),
    registered=usage_registered,
)
