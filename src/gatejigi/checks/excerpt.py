import re
import secrets
from pathlib import Path

from gatejigi.core.config import SECURITY_CHECKS
from gatejigi.core.evidence import Evidence
from gatejigi.core.git import STATE_DIR

TAIL_LINES = 200
FAILURE_LINES = 100
LINE_CHARS = 500

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# Test runners and compilers name what failed with one of these words, whatever the language.
# ERROR counts only at the start: application logs are full of it and would crowd out the names.
_FAILURE = re.compile(r"\bFAIL(?:ED|URE)?\b|\berror:|^\s*(?:ERROR\b|not ok\b|✗|✕|✖)")


def _cut(line: str) -> str:
    return line if len(line) <= LINE_CHARS else line[:LINE_CHARS] + " …(줄임)"


def excerpt(text: str) -> list[str]:
    """The end of a log, plus the lines before it that name a failure, with their line numbers."""
    lines = _ANSI.sub("", text).splitlines()
    head, tail = lines[:-TAIL_LINES], lines[-TAIL_LINES:]
    if not head:
        return [_cut(line) for line in tail]
    found = [f"{n}: {_cut(line)}" for n, line in enumerate(head, 1) if _FAILURE.search(line)]
    shown = [f"(앞 {len(head)}줄 생략, 그중 실패로 보이는 줄 {len(found)}개)"]
    shown += found[:FAILURE_LINES]
    if len(found) > FAILURE_LINES:
        shown.append(f"(실패로 보이는 줄 {len(found) - FAILURE_LINES}개 더 있음)")
    return [*shown, f"(마지막 {len(tail)}줄)", *(_cut(line) for line in tail)]


def _read(root: Path, log: str) -> str:
    """The log's text, or nothing when it is not a file in the project's own log folder."""
    folder = (root / STATE_DIR / "logs").resolve()
    path = (root / log).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def render_logs(root: Path, evidence: Evidence, *, github: bool) -> str:
    """Logs of the checks that did not pass, for a CI run whose files are gone afterwards."""
    out: list[str] = []
    for name, result in evidence.results.items():
        if result.status == "passed" or not result.log or name in SECURITY_CHECKS:
            continue  # a secret scanner may quote what it found
        text = _read(root, result.log)
        if not text.strip():
            continue
        title = f"{name} 로그 ({result.status})"
        if github:
            # The log is the project's output: the runner must not take a line of it as a command.
            token = secrets.token_hex(16)
            out += [f"::group::{title}", f"::stop-commands::{token}", *excerpt(text)]
            out += [f"::{token}::", "::endgroup::"]
        else:
            out += [f"--- {title}", *excerpt(text), f"--- {name} 로그 끝"]
    return "\n".join(out)
