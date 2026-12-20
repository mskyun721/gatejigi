"""Static look at skill, hook and subagent files before an agent is allowed to read them.

The rules are data (templates/defaults/vet.toml). A finding is either `high` (fails) or
`review` (a person decides). This reads text only: it cannot tell what a script does when run.
"""

import hashlib
import os
import re
import stat
import tomllib
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from gatejigi.core.config import VetAllow
from gatejigi.core.paths import match_path
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

Severity = Literal["high", "review"]
MAX_EXCERPT = 80
SKIP_DIRS = frozenset({".git"})
# Characters a reader does not see but a model does.
_HIDDEN = (
    (0x00AD, 0x00AD),
    (0x061C, 0x061C),
    (0x180E, 0x180E),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x2064),
    (0x2066, 0x206F),
    (0xFEFF, 0xFEFF),
    (0xFFF9, 0xFFFB),
    (0xE0000, 0xE007F),
    (0xE0100, 0xE01EF),
)
_JOINER = 0x200D  # joins emoji; hidden only next to plain text
_FRONT_KEY = re.compile(r"^([A-Za-z][\w-]*)[ \t]*:[ \t]*(.*)$")


@dataclass(frozen=True)
class Rule:
    id: str
    severity: Severity
    message: str
    pattern: re.Pattern[str]
    flow: bool = False


@dataclass(frozen=True)
class Rules:
    rules: tuple[Rule, ...]
    script_suffixes: frozenset[str]
    tool_keys: frozenset[str]
    broad_tools: tuple[re.Pattern[str], ...]
    max_bytes: int
    max_line: int


@dataclass(frozen=True)
class Finding:
    severity: Severity
    rule: str
    path: str
    line: int  # 0 when the finding is about the file as a whole
    message: str
    excerpt: str = ""

    def render(self) -> str:
        path = _printable(self.path)
        where = f"{path}:{self.line}" if self.line else path
        tail = f" — {self.excerpt}" if self.excerpt else ""
        return f"[{self.severity}] {self.rule} {where} {self.message}{tail}"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    tools: dict[str, list[str]] = field(default_factory=dict)  # file -> tools it asks for
    files: int = 0

    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity == severity)


@lru_cache(maxsize=1)
def load_rules() -> Rules:
    path = data_root() / "templates" / "defaults" / "vet.toml"
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        files = raw["files"]
        rules = tuple(
            Rule(
                id=str(body["id"]),
                severity=body["severity"],
                message=str(body["message"]),
                pattern=re.compile(body["pattern"]),
                flow=bool(body.get("flow", False)),
            )
            for body in raw["rule"]
        )
        if any(rule.severity not in ("high", "review") for rule in rules):
            raise ValueError("unknown severity")
        return Rules(
            rules=rules,
            script_suffixes=frozenset(files["script_suffixes"]),
            tool_keys=frozenset(files["tool_keys"]),
            broad_tools=tuple(re.compile(p) for p in files["broad_tools"]),
            max_bytes=int(files["max_bytes"]),
            max_line=int(files["max_line"]),
        )
    except (OSError, KeyError, TypeError, ValueError, re.error) as exc:
        raise GatejigiError(f"스킬 점검 규칙을 읽을 수 없음: {exc}") from exc


def _printable(text: str) -> str:
    """Excerpts go to a terminal and a log: nothing invisible or steering may pass through."""
    shown = "".join(ch if ch.isprintable() else f"<U+{ord(ch):04X}>" for ch in text.strip())
    return shown if len(shown) <= MAX_EXCERPT else shown[: MAX_EXCERPT - 1] + "…"


def _is_hidden(code: int) -> bool:
    return any(low <= code <= high for low, high in _HIDDEN)


def _hidden_characters(text: str, rel: str) -> list[Finding]:
    found: list[Finding] = []
    for number, line in enumerate(text.split("\n"), 1):
        codes = set()
        for index, ch in enumerate(line):
            code = ord(ch)
            if code == 0xFEFF and number == 1 and index == 0:
                continue  # a byte order mark at the very start is ordinary
            if code == _JOINER:
                near = line[max(index - 1, 0) : index + 2]
                if all(ord(c) > 0x2000 for c in near):
                    continue
                codes.add(code)
            elif _is_hidden(code) or (code < 0x20 and ch not in "\t\r") or code == 0x7F:
                codes.add(code)
        if codes:
            names = ", ".join(f"U+{code:04X}" for code in sorted(codes))
            message = f"보이지 않는 문자·제어 문자 ({names})"
            found.append(Finding("high", "hidden-unicode", rel, number, message, _printable(line)))
    return found


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _front_matter(text: str) -> list[tuple[int, str, str]]:
    """(line number, key, value) of a leading '---' block. List items join their key."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return []
    entries: list[tuple[int, str, str]] = []
    for number, line in enumerate(lines[1:], 2):
        if line.strip() == "---":
            return entries
        match = _FRONT_KEY.match(line)
        if match:
            entries.append((number, match[1].lower(), match[2].strip()))
        elif entries and line.strip().startswith("- "):
            last = entries[-1]
            joined = f"{last[2]}, {line.strip()[2:].strip()}".strip(", ")
            entries[-1] = (last[0], last[1], joined)
    return []  # never closed: not front matter


def _split_tools(value: str) -> list[str]:
    """Tool names from 'A, B(x, y), C' or '[A, B]'; commas inside parentheses stay."""
    value = value.strip().strip("[]")
    tools, depth, current = [], 0, ""
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        if ch == "," and depth == 0:
            tools.append(current)
            current = ""
        else:
            current += ch
    tools.append(current)
    return [t.strip().strip("\"'") for t in tools if t.strip().strip("\"'")]


def _tools(text: str, rel: str, rules: Rules, report: Report) -> None:
    for number, key, value in _front_matter(text):
        if key not in rules.tool_keys:
            continue
        tools = _split_tools(value)
        report.tools[rel] = tools
        broad = [t for t in tools if any(p.search(t) for p in rules.broad_tools)]
        if broad:
            message = "범위 없이 허용한 도구"
            excerpt = _printable(", ".join(broad))
            report.findings.append(Finding("review", "broad-tools", rel, number, message, excerpt))


def scan_text(text: str, rel: str, rules: Rules, report: Report) -> None:
    """Apply every rule to one file's text."""
    report.findings += _hidden_characters(text, rel)
    _tools(text, rel, rules, report)
    lines = text.split("\n")
    clipped = [line[: rules.max_line] for line in lines]
    for number, line in enumerate(lines, 1):
        if len(line) > rules.max_line:
            message = f"매우 긴 줄 ({len(line)}자): 앞 {rules.max_line}자만 살핌"
            report.findings.append(Finding("review", "long-line", rel, number, message))
    joined = "\n".join(clipped)
    flowing = joined.replace("\n", " ")  # same offsets, sentences no longer end at a line break
    seen: set[tuple[str, int]] = set()
    for rule in rules.rules:
        if rule.flow:
            hits = [
                (_line_of(joined, m.start()), m.group(0)) for m in rule.pattern.finditer(flowing)
            ]
        else:
            hits = [
                (number, match.group(0))
                for number, line in enumerate(clipped, 1)
                for match in [rule.pattern.search(line)]
                if match
            ]
        for number, matched in hits:
            if (rule.id, number) in seen:
                continue
            seen.add((rule.id, number))
            report.findings.append(
                Finding(rule.severity, rule.id, rel, number, rule.message, _printable(matched))
            )


def _scan_file(path: Path, rel: str, rules: Rules, report: Report) -> None:
    report.files += 1
    if path.is_symlink():
        target = _printable(os.readlink(path))
        report.findings.append(Finding("review", "symlink", rel, 0, "심볼릭 링크", target))
        return
    try:
        info = path.stat()
        data = path.read_bytes() if info.st_size <= rules.max_bytes else None
    except OSError as exc:
        message = f"읽을 수 없음 ({exc.strerror or exc})"
        report.findings.append(Finding("high", "unreadable", rel, 0, message))
        return
    executable = bool(info.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
    if executable or path.suffix.lower() in rules.script_suffixes or (data or b"")[:2] == b"#!":
        report.scripts.append(rel)
    if data is None:
        message = f"큰 파일 ({info.st_size}바이트): 살피지 않음"
        report.findings.append(Finding("review", "large-file", rel, 0, message))
        return
    if b"\0" in data:
        report.findings.append(Finding("review", "binary", rel, 0, "바이너리 파일: 살피지 않음"))
        if rel not in report.scripts:
            report.scripts.append(rel)
        return
    scan_text(data.decode("utf-8", "replace"), rel, rules, report)


def vet_files(root: Path, paths: list[str]) -> Report:
    """Vet the named files (posix paths relative to root). Missing ones are skipped."""
    rules, report = load_rules(), Report()
    for rel in sorted(paths):
        path = root / rel
        if path.is_symlink() or path.is_file():
            _scan_file(path, rel, rules, report)
    report.findings.sort(key=lambda f: (f.severity != "high", f.path, f.line, f.rule))
    return report


def vet_path(target: Path) -> Report:
    """Vet one file, or every file under a directory."""
    if target.is_file() or (target.is_symlink() and not target.is_dir()):
        return vet_files(target.parent, [target.name])
    if not target.is_dir():
        raise GatejigiError(f"파일 또는 디렉터리가 아님: {target}")
    return vet_files(target, _walk(target))


def _walk(base: Path) -> list[str]:
    """Files under base as posix paths. Links are listed, never followed."""
    found = []
    for current, dirs, files in os.walk(base, followlinks=False):
        here = Path(current)
        links = [d for d in dirs if (here / d).is_symlink()]
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and d not in links)
        for name in (*files, *links):
            found.append((here / name).relative_to(base).as_posix())
    return sorted(found)


def drop_allowed(report: Report, allow: tuple[VetAllow, ...], today: date) -> list[Finding]:
    """Findings left once the unexpired accepted ones are taken out."""
    live = [a for a in allow if date.fromisoformat(a.expires) >= today]
    return [
        f
        for f in report.findings
        if not any(a.rule == f.rule and match_path(a.path, f.path) for a in live)
    ]


def render_report(report: Report, findings: list[Finding] | None = None) -> str:
    shown = report.findings if findings is None else findings
    lines = [f.render() for f in shown]
    if report.scripts:
        lines.append("스크립트·실행 파일: " + ", ".join(_printable(s) for s in report.scripts))
    for rel, tools in sorted(report.tools.items()):
        lines.append(f"도구 허용 범위 ({_printable(rel)}): " + _printable(", ".join(tools)))
    high = sum(1 for f in shown if f.severity == "high")
    review = sum(1 for f in shown if f.severity == "review")
    lines.append(f"결과: 파일 {report.files}개, high {high}건, review {review}건")
    return "\n".join(lines)


def content_hash(target: Path) -> str:
    """Hash of a skill directory (or one file): names, executable bits and bytes."""
    if not target.exists():
        raise GatejigiError(f"없음: {target}")
    base, names = (target, _walk(target)) if target.is_dir() else (target.parent, [target.name])
    digest = hashlib.sha256()
    for rel in names:
        path = base / rel
        if path.is_symlink():
            kind, body = "l", os.readlink(path).encode("utf-8", "surrogateescape")
        else:
            kind = "x" if path.stat().st_mode & stat.S_IXUSR else "-"
            body = path.read_bytes()
        digest.update(f"{kind} {hashlib.sha256(body).hexdigest()} {rel}\n".encode())
    return "sha256:" + digest.hexdigest()
