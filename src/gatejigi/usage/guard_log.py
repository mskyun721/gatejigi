"""What the guard decided, per rule, and what became of each question. Never the command or path."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from gatejigi.core.git import STATE_DIR, current_branch, is_ignored
from gatejigi.core.history import append_history, read_history
from gatejigi.core.workdoc import work_key
from gatejigi.hosts.base import GuardRequest, UsageCodec, UsageEvent
from gatejigi.usage.log import label

GUARD_NAME = "guard.jsonl"
OBSERVE = "observe"
ANSWERS = {"ran": "실행", "refused": "승인 안 됨", "blocked": "다른 규칙이 차단"}


@dataclass(frozen=True)
class Decision:
    at: datetime
    session: str
    call: str
    decision: str  # deny, ask or observe
    rules: dict[str, str]  # rule id -> the action it asked for
    answer: str = ""  # a key of ANSWERS, empty while unknown


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _append(root: Path, lines: list[dict]) -> None:
    text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
    append_history(root, GUARD_NAME, text)


def record(root: Path, request: GuardRequest, decision: str, rules: Mapping[str, str]) -> None:
    if not is_ignored(root, f"{STATE_DIR}/{GUARD_NAME}"):
        return  # not set up for gatejigi: leave no file a commit could pick up
    key = work_key(current_branch(root))
    line = {
        "at": _now(),
        "work": "/".join(key) if key else None,
        "session": label(request.session),
        "call": label(request.call),
        "decision": decision,
        "rules": dict(rules),
    }
    _append(root, [line])


def load(root: Path) -> tuple[list[Decision], int]:
    """Decisions with their answers, and how many lines could not be read."""
    found, answers, broken = [], {}, 0
    for text in read_history(root, GUARD_NAME):
        try:
            raw = json.loads(text)
            if "answer" in raw:
                answers[label(raw["session"]), label(raw["call"])] = label(raw["answer"])
                continue
            at = datetime.fromisoformat(raw["at"])
            if at.tzinfo is None:
                raise ValueError("time without a zone")
            rules = {label(k): label(v) for k, v in raw["rules"].items()}
            found.append((at, label(raw["session"]), label(raw["call"]), raw["decision"], rules))
        except (ValueError, KeyError, TypeError, AttributeError):
            broken += 1
    return [
        Decision(at, session, call, decision, rules, answers.get((session, call), ""))
        for at, session, call, decision, rules in found
    ], broken


def settle(root: Path, event: UsageEvent, codec: UsageCodec) -> None:
    """Add the answers of this session's questions, once the host has written them down."""
    session = label(event.session)
    open_calls = frozenset(
        d.call
        for d in load(root)[0]
        if d.session == session and d.decision == "ask" and d.call and not d.answer
    )
    if not open_calls:
        return
    answers: dict[str, str] = {}
    for transcript in event.transcripts:
        if transcript.path.is_file():
            answers |= codec.answers(transcript.path, open_calls)
    if answers:
        now = _now()
        _append(
            root,
            [
                {"at": now, "session": session, "call": call, "answer": answer}
                for call, answer in sorted(answers.items())
            ],
        )


def rule_lines(decisions: list[Decision]) -> list[str]:
    """One line per rule, the most matched first."""
    tally: dict[str, dict[str, int]] = {}
    for item in decisions:
        for rule, action in item.rules.items():
            counts = tally.setdefault(rule, {})
            kind = OBSERVE if action == OBSERVE else item.decision
            counts[kind] = counts.get(kind, 0) + 1
            if kind == "ask":
                answer = item.answer if item.answer in ANSWERS else "unknown"
                counts[answer] = counts.get(answer, 0) + 1

    def total(counts: dict[str, int]) -> int:
        return sum(counts.get(kind, 0) for kind in ("deny", "ask", OBSERVE))

    lines = []
    for rule, counts in sorted(tally.items(), key=lambda item: (-total(item[1]), item[0])):
        parts = []
        if counts.get("deny"):
            parts.append(f"거부 {counts['deny']}")
        if counts.get("ask"):
            named = {**ANSWERS, "unknown": "응답 모름"}
            shown = ", ".join(f"{text} {counts[k]}" for k, text in named.items() if k in counts)
            parts.append(f"확인 {counts['ask']}: {shown}")
        if counts.get(OBSERVE):
            parts.append(f"관찰 {counts[OBSERVE]}")
        lines.append(f"  - {rule}: {total(counts)} ({'; '.join(parts)})")
    return lines
