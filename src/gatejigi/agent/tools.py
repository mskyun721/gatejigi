"""The tools an API run gives the model. Every call passes the guard rules before it runs."""

import contextlib
import os
import re
import signal
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from gatejigi.core.git import git
from gatejigi.core.paths import match_path
from gatejigi.errors import GatejigiError
from gatejigi.hosts.base import GuardRequest
from gatejigi.security.commands import decide
from gatejigi.security.guard import classify_path, load_rules

MAX_OUTPUT = 60_000  # characters of one tool result
MAX_READ_LINES = 2000
MAX_LISTED = 500
MAX_MATCHES = 200
MAX_MATCH_LINE = 300
MAX_SEARCH_BYTES = 1_000_000
DEFAULT_TIMEOUT_SEC = 120
MAX_TIMEOUT_SEC = 600
# Credentials of the model API. A command the model runs has no use for them.
CREDENTIAL_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_IDENTITY_TOKEN")

Approve = Callable[[str], bool]


@dataclass(frozen=True)
class ToolResult:
    text: str
    is_error: bool = False
    refused: bool = False  # stopped by the guard or by the person asked


class ToolError(Exception):
    """A problem the model can read and act on."""


def _spec(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


_STR = {"type": "string"}
_INT = {"type": "integer"}
SPECS = (
    _spec(
        "read_file",
        "프로젝트 안의 텍스트 파일을 줄 번호와 함께 읽음. 긴 파일은 offset(시작 줄, 1부터)과 "
        f"limit(줄 수, 기본 {MAX_READ_LINES})으로 나눠 읽음.",
        {"path": _STR, "offset": _INT, "limit": _INT},
        ["path"],
    ),
    _spec(
        "list_files",
        "프로젝트의 파일 경로 목록. git 이 무시하는 파일은 제외. pattern 은 "
        "'src/**/*.py' 같은 glob 이며 생략하면 전부.",
        {"pattern": _STR},
        [],
    ),
    _spec(
        "search",
        "파일 내용을 정규식으로 검색해 '경로:줄: 내용' 을 반환. glob 으로 대상 파일을 좁힘.",
        {"pattern": _STR, "glob": _STR},
        ["pattern"],
    ),
    _spec(
        "write_file",
        "파일을 새로 만들거나 전체를 바꿈. 일부만 고칠 때는 edit_file 을 사용.",
        {"path": _STR, "content": _STR},
        ["path", "content"],
    ),
    _spec(
        "edit_file",
        "파일에서 old 와 정확히 같은 부분 한 곳을 new 로 바꿈. old 는 파일에 한 번만 있어야 함.",
        {"path": _STR, "old": _STR, "new": _STR},
        ["path", "old", "new"],
    ),
    _spec(
        "run_command",
        "프로젝트 최상위에서 셸 명령을 실행하고 종료 코드와 출력을 반환. 테스트·빌드·git·"
        f"gatejigi 실행에 사용. timeout_sec 기본 {DEFAULT_TIMEOUT_SEC}, 최대 {MAX_TIMEOUT_SEC}.",
        {"command": _STR, "timeout_sec": _INT},
        ["command"],
    ),
)


def _text(args: dict, key: str, *, required: bool = True, empty: bool = False) -> str:
    value = args.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not (value or empty):
        raise ToolError(f"{key} 는 {'' if empty else '비어 있지 않은 '}문자열이어야 함")
    return value


def _number(args: dict, key: str, default: int, low: int, high: int) -> int:
    value = args.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError(f"{key} 는 정수여야 함")
    return max(low, min(high, value))


def _clip(text: str, note: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return f"{text[:MAX_OUTPUT]}\n[출력이 {len(text)}자라 앞 {MAX_OUTPUT}자만 표시. {note}]"


class Toolbox:
    def __init__(self, root: Path, approve: Approve) -> None:
        self.root = root.resolve()
        self.approve = approve
        self._rules = load_rules(self.root)
        self._handlers = {
            "read_file": self._read_file,
            "list_files": self._list_files,
            "search": self._search,
            "write_file": self._write_file,
            "edit_file": self._edit_file,
            "run_command": self._run_command,
        }

    def specs(self) -> list[dict]:
        return list(SPECS)

    def call(self, name: str, args: object) -> ToolResult:
        handler = self._handlers.get(name)
        if handler is None:
            return ToolResult(f"없는 도구: {name}", is_error=True)
        if not isinstance(args, dict):
            return ToolResult("입력이 객체가 아님", is_error=True)
        try:
            return ToolResult(handler(args))
        except _Refused as exc:
            return ToolResult(str(exc), is_error=True, refused=True)
        except (ToolError, GatejigiError) as exc:
            return ToolResult(str(exc), is_error=True)
        except OSError as exc:
            return ToolResult(f"{exc.strerror or exc}: {exc.filename or ''}", is_error=True)

    def _guard(self, request: GuardRequest) -> None:
        try:
            verdict = decide(request, self.root)
        except Exception as exc:  # a guard that cannot decide must refuse, not allow
            verdict = ("deny", f"판별 실패 ({type(exc).__name__}: {exc})")
        if verdict is None:
            return
        decision, reason = verdict
        if decision == "ask":
            if self.approve(reason):
                return
            raise _Refused(f"사용자가 승인하지 않음: {reason}")
        raise _Refused(f"거부됨: {reason}")

    def _inside(self, raw: str) -> Path:
        path = Path(raw)
        target = (path if path.is_absolute() else self.root / path).resolve()
        if target != self.root and self.root not in target.parents:
            raise ToolError(f"프로젝트 밖 경로: {raw}")
        return target

    def _rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def _files(self) -> list[str]:
        try:
            out = git(self.root, "ls-files", "-co", "--exclude-standard", "-z")
            names = [name for name in out.split("\0") if name]
        except GatejigiError:
            names = []
            for folder, dirs, files in os.walk(self.root):
                dirs[:] = [d for d in dirs if d != ".git"]
                names += [self._rel(Path(folder) / name) for name in files]
        return sorted(n for n in names if (self.root / n).is_file())

    def _read_file(self, args: dict) -> str:
        raw = _text(args, "path")
        path = self._inside(raw)
        self._guard(GuardRequest("read", str(self.root), path=str(path)))
        offset = _number(args, "offset", 1, 1, 10**9)
        limit = _number(args, "limit", MAX_READ_LINES, 1, MAX_READ_LINES)
        data = path.read_bytes()
        if b"\0" in data[:8192]:
            raise ToolError(f"텍스트 파일이 아님: {raw}")
        lines = data.decode("utf-8", "replace").splitlines()
        chosen = lines[offset - 1 : offset - 1 + limit]
        body = "\n".join(f"{offset + i}\t{line}" for i, line in enumerate(chosen))
        last = offset - 1 + len(chosen)
        if last < len(lines):
            body += f"\n[{len(lines)}줄 중 {offset}~{last}줄. 이어서 읽으려면 offset={last + 1}]"
        return _clip(body, "limit 을 줄여 나눠 읽을 것") or "(빈 파일)"

    def _list_files(self, args: dict) -> str:
        pattern = _text(args, "pattern", required=False)
        names = [n for n in self._files() if not pattern or match_path(pattern, n)]
        if not names:
            return "(없음)"
        more = f"\n[{len(names)}개 중 {MAX_LISTED}개만 표시. pattern 으로 좁힐 것]"
        return "\n".join(names[:MAX_LISTED]) + (more if len(names) > MAX_LISTED else "")

    def _search(self, args: dict) -> str:
        try:
            regex = re.compile(_text(args, "pattern"))
        except re.error as exc:
            raise ToolError(f"정규식 오류: {exc}") from exc
        glob = _text(args, "glob", required=False)
        found: list[str] = []
        for name in self._files():
            if glob and not match_path(glob, name):
                continue
            # Secret files are skipped without a word, as if they were not there.
            if classify_path(self._rules, self.root, self.root, name) == "secret":
                continue
            path = self.root / name
            try:
                if path.stat().st_size > MAX_SEARCH_BYTES:
                    continue
                data = path.read_bytes()
            except OSError:
                continue
            if b"\0" in data[:8192]:
                continue
            for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                if regex.search(line):
                    found.append(f"{name}:{number}: {line.strip()[:MAX_MATCH_LINE]}")
                    if len(found) > MAX_MATCHES:
                        note = f"[{MAX_MATCHES}건을 넘어 중단. pattern 이나 glob 으로 좁힐 것]"
                        return _clip("\n".join([*found[:MAX_MATCHES], note]), "")
        return _clip("\n".join(found), "glob 으로 좁힐 것") or "(일치 없음)"

    def _write_file(self, args: dict) -> str:
        raw, content = _text(args, "path"), _text(args, "content", empty=True)
        path = self._inside(raw)
        self._guard(GuardRequest("write", str(self.root), path=str(path)))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"쓰기 완료: {self._rel(path)} ({len(content.splitlines())}줄)"

    def _edit_file(self, args: dict) -> str:
        raw, old, new = _text(args, "path"), _text(args, "old"), _text(args, "new", empty=True)
        path = self._inside(raw)
        self._guard(GuardRequest("write", str(self.root), path=str(path)))
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            raise ToolError(f"old 가 파일에 {count}번 있음: 정확히 한 번이어야 함")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        return f"수정 완료: {self._rel(path)}"

    def _run_command(self, args: dict) -> str:
        command = _text(args, "command")
        timeout = _number(args, "timeout_sec", DEFAULT_TIMEOUT_SEC, 1, MAX_TIMEOUT_SEC)
        self._guard(GuardRequest("command", str(self.root), command=command))
        env = {k: v for k, v in os.environ.items() if k not in CREDENTIAL_ENV}
        # Its own process group, so a timeout can stop whatever the command started.
        proc = subprocess.Popen(  # noqa: S603
            ["/bin/sh", "-c", command],
            cwd=self.root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            output, _ = proc.communicate(timeout=timeout)
            head = f"종료 코드 {proc.returncode}"
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            output, _ = proc.communicate()
            head = f"시간 초과: {timeout}초 (중단함)"
        text = (output or b"").decode("utf-8", "replace")
        if len(text) > MAX_OUTPUT:
            text = f"[출력이 {len(text)}자라 끝 {MAX_OUTPUT}자만 표시]\n{text[-MAX_OUTPUT:]}"
        return f"{head}\n{text}".rstrip()


class _Refused(Exception):
    pass
