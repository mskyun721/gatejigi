import difflib
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from gatejigi import __version__
from gatejigi.core.config import CONFIG_NAME, parse_config
from gatejigi.errors import GatejigiError
from gatejigi.hosts import HOSTS
from gatejigi.resources import data_root, iter_files
from gatejigi.setup.apply import prune_empty_parents, write_atomic
from gatejigi.setup.lock import Lock, LockEntry, sha256_bytes, write_lock
from gatejigi.setup.paths import safe_dest
from gatejigi.setup.plan import VERSION_MARK, render

_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_SECTION = re.compile(r"\s*\[")
_OWN_SECTION = re.compile(r"\s*\[\s*gatejigi\s*\]")
_VERSION_LINE = re.compile(r"""(\s*version\s*=\s*)(?:"[^"]*"|'[^']*')""")


@dataclass(frozen=True)
class Step:
    dest: str
    status: str
    before: bytes | None  # what the plan was based on; None when there is no file
    after: bytes | None  # what the file becomes; None when it goes away
    entry: LockEntry | None = None  # the record afterwards; None drops it
    reason: str = ""
    diff: str = ""


@dataclass(frozen=True)
class UpdatePlan:
    old_version: str
    steps: tuple[Step, ...]
    lock: Lock

    @property
    def writes(self) -> tuple[Step, ...]:
        return tuple(step for step in self.steps if step.before != step.after)


def _version_key(version: str) -> tuple[int, ...]:
    found = _VERSION.fullmatch(version)
    if not found:
        raise GatejigiError(f"버전 형식을 읽을 수 없음: {version}")
    return tuple(int(part) for part in found.groups())


def _with_version(text: str) -> str:
    """The config with [gatejigi].version replaced and every other character kept."""
    lines = text.splitlines(keepends=True)
    inside = False
    for index, line in enumerate(lines):
        if _SECTION.match(line):
            inside = _OWN_SECTION.match(line) is not None
        elif inside and _VERSION_LINE.match(line):
            lines[index] = _VERSION_LINE.sub(rf'\g<1>"{__version__}"', line, count=1)
            break
    return "".join(lines)


def _config_step(root: Path) -> tuple[Step, str, str]:
    """The config change, the version it was pinned to, and its profile."""
    path = safe_dest(root, CONFIG_NAME)
    if not path.is_file():
        raise GatejigiError(f"{CONFIG_NAME} 없음: gatejigi setup 을 실행")
    before = path.read_bytes()
    try:
        text = before.decode("utf-8")
        raw = tomllib.loads(text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: {exc}") from exc
    parse_config(text)  # a config this version rejects stops the update before any write
    section = raw.get("gatejigi")
    if not isinstance(section, dict) or not isinstance(section.get("version"), str):
        raise GatejigiError(f"{CONFIG_NAME} 에 [gatejigi].version 없음")
    pinned = section["version"]
    after = _with_version(text)
    section["version"] = __version__
    if tomllib.loads(after) != raw:
        raise GatejigiError(
            f"{CONFIG_NAME} 의 버전을 고칠 수 없음: "
            '[gatejigi] 아래에 version = "..." 한 줄로 적을 것'
        )
    status = "unchanged" if pinned == __version__ else "update"
    content = before if pinned == __version__ else after.encode("utf-8")
    return Step(CONFIG_NAME, status, before, content), pinned, str(section.get("profile", ""))


def _shipped(source: str) -> Path | None:
    base = data_root().resolve()
    path = (base / source).resolve()
    return path if base in path.parents and path.is_file() else None


def _repin(source: str, text: str) -> str | None:
    """text with the lines that pin a version moved to this one; None if a pin is not found."""
    template = (data_root() / source).read_text(encoding="utf-8")
    for line in template.splitlines():
        if VERSION_MARK not in line:
            continue
        head, tail = (re.escape(part) for part in line.strip().split(VERSION_MARK))
        text, count = re.subn(
            f"({head}){_VERSION.pattern}({tail})",
            lambda m: f"{m.group(1)}{__version__}{m.groups()[-1]}",
            text,
        )
        if not count:
            return None
    return text


def _diff(dest: str, mine: bytes, shipped: bytes) -> str:
    lines = difflib.unified_diff(
        mine.decode("utf-8", "replace").splitlines(),
        shipped.decode("utf-8", "replace").splitlines(),
        f"{dest} (현재)",
        f"{dest} ({__version__})",
        lineterm="",
    )
    return "\n".join(lines)


def _edited(
    dest: str, before: bytes, shipped: bytes, recorded: LockEntry, entry: LockEntry, original: bytes
) -> Step:
    """The user changed this file: only its version pin moves, the rest is theirs to merge."""
    reason, after = "직접 고친 파일", before
    if VERSION_MARK in (data_root() / entry.source).read_text(encoding="utf-8"):
        try:
            text = _repin(entry.source, before.decode("utf-8"))
        except UnicodeDecodeError:
            text = None
        if text is None:
            reason += ": 버전 표기를 찾지 못함, 직접 수정 필요"
        else:
            after = text.encode("utf-8")
            reason += ": 버전 표기만 변경" if after != before else ""
    if sha256_bytes(original) == recorded.sha256 or after == shipped:
        return Step(dest, "edited", before, after, entry, reason)
    reason += ", 새 배포본의 변경은 아래 차이를 보고 직접 반영"
    return Step(dest, "edited", before, after, entry, reason, _diff(dest, after, shipped))


def _file_step(root: Path, dest: str, recorded: LockEntry, profile: str, was: str) -> Step:
    path = safe_dest(root, dest)
    before = path.read_bytes() if path.is_file() else None
    untouched = before is not None and sha256_bytes(before) == recorded.sha256
    if _shipped(recorded.source) is None:
        if untouched:
            return Step(dest, "delete", before, None, reason="더 이상 배포하지 않음")
        reason = "더 이상 배포하지 않음: 관리 목록에서만 제외"
        return Step(dest, "release", before, before, reason=reason)
    content = render(recorded.source, profile=profile)
    entry = LockEntry(sha256_bytes(content), recorded.source)
    if before is None:
        return Step(dest, "missing", None, None, entry, "파일 없음: gatejigi setup 으로 설치")
    if before == content:
        return Step(dest, "unchanged", before, before, entry)
    if untouched:
        return Step(dest, "update", before, content, entry)
    original = render(recorded.source, profile=profile, version=was)
    return _edited(dest, before, content, recorded, entry, original)


def _new_skills(root: Path, lock: Lock) -> Iterator[Step]:
    """Skills added since, for the hosts this project already installs skills for."""
    skills = [(s, s.removeprefix("skills/"), path) for s, path in iter_files("skills")]
    for spec in HOSTS.values():
        if not any(
            entry.source.startswith("skills/")
            and dest == f"{spec.skills_dir}/{entry.source.removeprefix('skills/')}"
            for dest, entry in lock.files.items()
        ):
            continue
        for source, rel, path in skills:
            dest = f"{spec.skills_dir}/{rel}"
            if dest in lock.files:
                continue
            content = path.read_bytes()
            entry = LockEntry(sha256_bytes(content), source)
            target = safe_dest(root, dest)
            if not target.exists():
                yield Step(dest, "create", None, content, entry)
            elif target.is_file() and target.read_bytes() == content:
                yield Step(dest, "unchanged", content, content, entry)
            else:
                before = target.read_bytes() if target.is_file() else None
                yield Step(
                    dest, "conflict", before, before, reason="같은 이름의 다른 파일이 이미 있음"
                )


def plan_update(root: Path, lock: Lock) -> UpdatePlan:
    """Decide what moving to this version would do. Reads the project, writes nothing."""
    config, pinned, profile = _config_step(root)
    newest = max(pinned, lock.gatejigi_version, key=_version_key)
    if _version_key(newest) > _version_key(__version__):
        raise GatejigiError(
            f"프로젝트는 {newest}, 설치된 gatejigi 는 {__version__}: gatejigi 를 먼저 올릴 것"
        )
    steps = [config]
    for dest, entry in sorted(lock.files.items()):
        steps.append(_file_step(root, dest, entry, profile, lock.gatejigi_version))
    steps.extend(_new_skills(root, lock))
    files = {step.dest: step.entry for step in steps if step.entry}
    return UpdatePlan(pinned, tuple(steps), Lock(__version__, files, list(lock.gitignore_lines)))


def apply_update(root: Path, plan: UpdatePlan, lock: Lock) -> None:
    """Write the plan. The lock follows each file so that a failure can simply be run again."""
    targets = [(step, safe_dest(root, step.dest)) for step in plan.writes]
    for step, target in targets:
        if (target.read_bytes() if target.is_file() else None) != step.before:
            raise GatejigiError(f"확인하는 사이에 바뀜: {step.dest}. 다시 실행할 것")
    progress = Lock(lock.gatejigi_version, dict(lock.files), list(lock.gitignore_lines))
    try:
        for step, target in targets:
            if step.after is None:
                target.unlink()
                prune_empty_parents(root, target)
                progress.files.pop(step.dest, None)
                continue
            mode = target.stat().st_mode & 0o777 if step.before is not None else 0o644
            write_atomic(target, step.after, mode)
            if step.entry:
                progress.files[step.dest] = step.entry
    except OSError as exc:
        write_lock(root, progress)
        detail = f"{exc.strerror or exc}: {exc.filename or ''}".rstrip(": ")
        raise GatejigiError(f"쓰기 실패 ({detail}). 해결한 뒤 다시 실행할 것") from exc
    write_lock(root, plan.lock)


def render_update(plan: UpdatePlan) -> str:
    width = max(len(step.status) for step in plan.steps)
    rows = [f"버전: {plan.old_version} -> {__version__}"]
    for step in plan.steps:
        row = f"  {step.status:<{width}}  {step.dest}"
        rows.append(f"{row}  ({step.reason})" if step.reason else row)
    rows.extend(f"\n{step.diff}" for step in plan.steps if step.diff)
    return "\n".join(rows)
