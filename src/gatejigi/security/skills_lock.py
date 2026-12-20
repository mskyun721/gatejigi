"""vendor/skills.lock: the record of every skill brought in unchanged from somewhere else."""

import re
import tomllib
from datetime import date
from pathlib import Path

from gatejigi.core.paths import safe_dest
from gatejigi.errors import GatejigiError
from gatejigi.security.vet import content_hash

LOCK_PATH = "vendor/skills.lock"
VENDOR_DIR = "vendor/skills"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_HASH = re.compile(r"sha256:[0-9a-f]{64}")
_TEXT_FIELDS = ("name", "path", "source", "reviewer")


def _entry_problems(root: Path, index: int, entry: object) -> tuple[list[str], str | None]:
    """Problems with one [[skill]] entry and, when usable, the path it covers."""
    label = f"{LOCK_PATH} 의 {index}번째 항목"
    if not isinstance(entry, dict):
        return [f"{label}: 형식 오류"], None
    missing = [k for k in _TEXT_FIELDS if not (isinstance(entry.get(k), str) and entry[k].strip())]
    if missing:
        return [f"{label}: {', '.join(missing)} 필요"], None
    label = f"{LOCK_PATH} 의 {entry['name']}"
    problems = []
    if not _COMMIT.fullmatch(str(entry.get("commit", ""))):
        problems.append(f"{label}: commit 은 40자리 커밋 SHA")
    reviewed = entry.get("reviewed")
    try:
        if not isinstance(reviewed, date):
            date.fromisoformat(reviewed if isinstance(reviewed, str) else "")
    except ValueError:
        problems.append(f"{label}: reviewed 는 검토 날짜 (YYYY-MM-DD)")
    tools = entry.get("allowed_tools")
    if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
        problems.append(f"{label}: allowed_tools 는 문자열 배열 (없으면 빈 배열)")
    recorded = str(entry.get("hash", ""))
    if not _HASH.fullmatch(recorded):
        problems.append(f"{label}: hash 는 sha256:<64자리> (gatejigi skill hash <경로>)")
    rel = entry["path"].strip().rstrip("/")
    try:
        target = safe_dest(root, rel)
    except GatejigiError:
        return [*problems, f"{label}: path 가 프로젝트 밖"], None
    if not target.exists():
        return [*problems, f"{label}: path 없음 ({rel})"], rel
    if _HASH.fullmatch(recorded) and content_hash(target) != recorded:
        problems.append(f"{label}: 내용이 기록된 해시와 다름 ({rel}) — 다시 검토한 뒤 기록 갱신")
    return problems, rel


def check_lock(root: Path) -> list[str]:
    """Why the lock and the vendored skills disagree. Empty when they agree."""
    lock = root / LOCK_PATH
    covered: set[str] = set()
    problems: list[str] = []
    if lock.is_file():
        try:
            raw = tomllib.loads(lock.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            return [f"{LOCK_PATH} 을 읽을 수 없음: {exc}"]
        entries = raw.get("skill", [])
        if not isinstance(entries, list):
            return [f"{LOCK_PATH}: [[skill]] 배열이어야 함"]
        for index, entry in enumerate(entries, 1):
            found, rel = _entry_problems(root, index, entry)
            problems += found
            if rel:
                covered.add(rel)
    vendor = root / VENDOR_DIR
    if vendor.is_dir():
        for child in sorted(vendor.iterdir()):
            rel = f"{VENDOR_DIR}/{child.name}"
            if child.name == ".gitkeep" or rel in covered:
                continue
            problems.append(f"{rel}: {LOCK_PATH} 에 기록 없음 (출처·커밋·검토자를 기록)")
    return problems
