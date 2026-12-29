"""What a change to the database needs. Nothing here applies while no database path changed."""

import re
from pathlib import Path

from gatejigi.core.config import CONFIG_NAME, Database
from gatejigi.core.evidence import Evidence
from gatejigi.core.git import file_modes
from gatejigi.core.notes import Note
from gatejigi.core.paths import matching

_HEADING = re.compile(r"^##[ \t]+(?:DB 검토|database review)[ \t]*$", re.I)
_OPEN_HIGH = re.compile(r"^[-*+][ \t]+\[ \][ \t]+HIGH\b[ \t]*:?[ \t]*(?P<rest>.*)$")
_DONE_HIGH = re.compile(r"^[-*+][ \t]+HIGH\b")
MAX_SHOWN = 20
REVIEW_HINT = (
    "규모 가정과 발견을 적고, 1초를 넘거나 실행 횟수가 입력에 비례하거나 상한이 없는 조회와 "
    "기존 데이터에서 실패하는 마이그레이션은 '- [ ] HIGH: 경로:줄 내용 — 근거 — 수정' 으로. "
    "실행해서 확인하지 못한 근거에는 (추정)"
)


def touched(db: Database, paths: list[str]) -> list[str]:
    return matching(db.paths, paths)


def _version(db: Database, path: str) -> tuple[str, str] | None:
    """The folder a migration lives in and its number, with 1, 01 and 1.0 read as one number."""
    match = db.version.fullmatch(path.rsplit("/", 1)[-1])
    if match is None:
        return None
    raw = match["version"]
    parts = [p for p in re.split(r"[._]", raw) if p]
    if parts and all(p.isdigit() for p in parts):
        numbers = [int(p) for p in parts]
        while len(numbers) > 1 and numbers[-1] == 0:
            numbers.pop()
        raw = ".".join(map(str, numbers))
    return path.rpartition("/")[0], raw


def find_duplicate_versions(
    root: Path, db: Database, tree: str, base_rev: str | None, since: str | None
) -> list[str]:
    """Two migrations with one number, here or against what the base gained in the meantime."""
    here = matching(db.paths, list(file_modes(root, tree)))
    there: list[str] = []
    if base_rev:
        # A file the base had at the branching point and this change moved is not a second one.
        known = set(here) | (set(file_modes(root, since)) if since else set())
        there = [p for p in matching(db.paths, list(file_modes(root, base_rev))) if p not in known]
    groups: dict[tuple[str, str], list[str]] = {}
    for path in sorted(here) + sorted(there):
        key = _version(db, path)
        if key is not None:
            groups.setdefault(key, []).append(path)
    failures = []
    for (_, number), files in sorted(groups.items()):
        if len(files) > 1:
            names = ", ".join(f"{p} (base)" if p in there else p for p in files)
            failures.append(Note(f"마이그레이션 버전 {number} 중복: {names}", files[0], None))
    return failures


def check_review(text: str, path: str) -> tuple[list[str], list[str]]:
    """The review section of the work document: it must exist, and open HIGH items need a person."""
    failures: list[str] = []
    acks: list[str] = []
    inside, found, body = False, False, 0
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith("## ") or line.startswith("# "):
            inside = _HEADING.match(line) is not None
            found = found or inside
            continue
        if not inside or not line.strip():
            continue
        body += 1
        item = _OPEN_HIGH.match(line)
        if item:
            acks.append(
                Note(f"DB 검토 HIGH 미해결: {item['rest']} — 지정 검토자 확인 필요", path, number)
            )
        elif _DONE_HIGH.match(line):
            failures.append(
                Note("DB 검토 HIGH 항목은 '- [ ] HIGH:' 또는 '- [x] HIGH:' 로 표시", path, number)
            )
    if not found or not body:
        failures.append(
            f"DB 경로 변경인데 {path} 의 '## DB 검토' 절이 없거나 비어 있음: {REVIEW_HINT}"
        )
    return failures, acks


def unblocked_findings(db: Database, evidence: Evidence) -> list[str]:
    """New findings below the level that fails a database check: a person looks at each."""
    acks: list[str] = []
    for name in db.checks:
        result = evidence.results.get(name)
        if result is None or result.status != "passed":
            continue
        new = [f for f in result.findings if f.state == "new"]
        for finding in new[:MAX_SHOWN]:
            acks.append(
                Note(
                    f"{name}: 새 지적 {finding.rule} ({finding.severity})",
                    finding.path or None,
                    finding.line,
                )
            )
        if len(new) > MAX_SHOWN:
            acks.append(f"{name}: 새 지적 {len(new) - MAX_SHOWN}건 더 있음")
    return acks


def empty_slot(db: Database) -> list[str]:
    if db.checks:
        return []
    return [f"DB 경로 변경인데 실행할 DB 검사가 없음 ({CONFIG_NAME} 의 [db] checks)"]
