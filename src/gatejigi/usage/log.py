"""The usage log: one line per answer of a model, so recording twice never counts twice."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from gatejigi.core.git import STATE_DIR, git, is_ignored
from gatejigi.core.history import append_history, read_history
from gatejigi.core.workdoc import work_key
from gatejigi.errors import GatejigiError
from gatejigi.hosts.base import Response, UsageCodec, UsageEvent

USAGE_NAME = "usage.jsonl"
COUNTERS = ("input", "output", "cache_read", "cache_write", "cache_write_1h")
MAX_LABEL = 120


@dataclass(frozen=True)
class Row:
    id: str
    at: datetime
    session: str
    run: str  # which transcript of the session, empty for the main one
    agent: str
    model: str
    branch: str
    tokens: dict[str, int | None]
    cost_usd: float | None = None  # set when the writer priced it, as `gatejigi run` does
    note: str = ""

    @property
    def work(self) -> str | None:
        key = work_key(self.branch)
        return "/".join(key) if key else None


def _line(session: str, run: str, agent: str, response: Response) -> dict:
    return {
        "id": response.id,
        "at": response.at,
        "session": session,
        "run": run,
        "agent": agent,
        "model": response.model,
        "branch": response.branch,
        **{name: getattr(response, name) for name in COUNTERS},
    }


def _unread(event: UsageEvent, run: str, agent: str, note: str, at: str) -> dict:
    """Usage that could not be read is written as null with the reason, never as 0."""
    blank = Response(f"unread:{event.session}:{run}", at, "", "", None, None, None, None, None)
    return {**_line(event.session, run, agent, blank), "note": note}


def collect(event: UsageEvent, read: Callable[[Path], Iterable[Response]]) -> list[dict]:
    lines, now = [], datetime.now(UTC).isoformat(timespec="seconds")
    for transcript in event.transcripts:
        note = "세션 기록에 사용량이 없음"
        try:
            responses = list(read(transcript.path))
        except OSError as exc:
            responses, note = [], f"세션 기록을 읽지 못함 ({type(exc).__name__})"
        lines += [_line(event.session, transcript.run, transcript.agent, r) for r in responses]
        if not responses and event.answered:
            lines.append(_unread(event, transcript.run, transcript.agent, note, now))
    return lines


def append(root: Path, lines: Iterable[dict]) -> int:
    """Add the lines the log does not hold yet. root is the top of a worktree."""
    if not is_ignored(root, f"{STATE_DIR}/{USAGE_NAME}"):
        return 0  # not set up for gatejigi: leave no file a commit could pick up
    known = {row.id for row in load(root)[0]}
    fresh: dict[str, dict] = {}
    for line in lines:  # a subagent's file can repeat an answer of the session it came from
        if line["id"] not in known:
            fresh.setdefault(line["id"], line)
    new = list(fresh.values())
    if new:
        text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in new)
        append_history(root, USAGE_NAME, text)
    return len(new)


def record(codec: UsageCodec, payload: object) -> int:
    event = codec.parse(payload)
    if event is None:
        return 0
    try:
        top = git(Path(event.cwd), "rev-parse", "--show-toplevel")
    except GatejigiError:
        return 0  # not in a repository
    return append(Path(top), collect(event, codec.read))


def _label(value: object) -> str:
    text = "".join(c for c in value if c.isprintable()) if isinstance(value, str) else ""
    return text[:MAX_LABEL]


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def load(root: Path) -> tuple[list[Row], int]:
    """Rows of the log, each answer once, and how many lines could not be read."""
    rows: dict[str, Row] = {}
    broken = 0
    for text in read_history(root, USAGE_NAME):
        try:
            raw = json.loads(text)
            at = datetime.fromisoformat(raw["at"])
            if at.tzinfo is None:
                raise ValueError("time without a zone")
            row = Row(
                id=str(raw["id"]),
                at=at,
                session=_label(raw.get("session")),
                run=_label(raw.get("run")),
                agent=_label(raw.get("agent")),
                model=_label(raw.get("model")),
                branch=_label(raw.get("branch")),
                tokens={k: raw[k] if _number(raw.get(k)) else None for k in COUNTERS},
                cost_usd=raw["cost_usd"] if _number(raw.get("cost_usd")) else None,
                note=_label(raw.get("note")),
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            broken += 1
            continue
        rows.setdefault(row.id, row)
    read = {(r.session, r.run) for r in rows.values() if not r.note}
    # A note stands only while nothing of that transcript was read later.
    kept = [r for r in rows.values() if not r.note or (r.session, r.run) not in read]
    return kept, broken
