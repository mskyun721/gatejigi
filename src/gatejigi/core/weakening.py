"""Signs that a change lowers the bar it is judged by. Each one needs a human to look."""

import re
from pathlib import Path

from gatejigi.core.config import (
    REGRESSION,
    SECURITY_CHECKS,
    SEVERITIES,
    Config,
    Patterns,
    SecurityPatterns,
)
from gatejigi.core.git import read_blob, read_text
from gatejigi.core.notes import Note, first_new_match
from gatejigi.core.paths import matching

MAX_SHOWN = 5


def _names(pattern: re.Pattern[str], text: str) -> set[str]:
    names = set()
    for match in pattern.finditer(text):
        groups = [g for g in match.groups() if g]
        names.add(groups[0] if groups else match.group(0).strip())
    return names


def _count(pattern: re.Pattern[str], text: str | None) -> int:
    return sum(1 for _ in pattern.finditer(text)) if text else 0


def _shown(items: list[str]) -> str:
    more = f" 외 {len(items) - MAX_SHOWN}개" if len(items) > MAX_SHOWN else ""
    return ", ".join(items[:MAX_SHOWN]) + more


def find_test_weakening(
    root: Path, since: str, tree: str, paths: list[str], patterns: Patterns
) -> list[str]:
    """Compare changed files between the base and the snapshot tree."""
    acks: list[str] = []
    tests = set(matching(patterns.paths, paths))
    before = {path: read_text(root, since, path) for path in paths}
    after = {path: read_text(root, tree, path) for path in paths}

    # A test that moved to another file is not a deleted test.
    kept: set[str] = set()
    for path in tests:
        if after[path]:
            kept |= _names(patterns.function, after[path])

    moved_out = moved_in = 0  # assertions in files that left and in files that arrived
    for path in sorted(tests):
        old, new = before[path], after[path]
        if new is None and read_blob(root, tree, path) is not None:
            # Too large or binary now: its tests cannot be counted, which hides any weakening.
            if old and _names(patterns.function, old):
                acks.append(Note(f"테스트 파일을 읽을 수 없게 됨 (크기 또는 형식): {path}", path))
            continue
        if old is None:
            if _count(patterns.skip, new):
                line = first_new_match(patterns.skip, None, new)
                acks.append(Note(f"건너뛰기 표시가 있는 테스트 추가: {path}", path, line))
            moved_in += _count(patterns.assertion, new)
            continue
        gone = sorted(_names(patterns.function, old) - kept)
        if new is None:
            if gone or not _names(patterns.function, old):
                acks.append(Note(f"테스트 파일 삭제: {path}", path))
            else:
                moved_out += _count(patterns.assertion, old)
            continue
        if gone:
            acks.append(Note(f"테스트 함수 삭제: {path} ({_shown(gone)})", path))
        if _count(patterns.skip, new) > _count(patterns.skip, old):
            line = first_new_match(patterns.skip, old, new)
            acks.append(Note(f"건너뛰기 표시 추가: {path}", path, line))
        had, has = _count(patterns.assertion, old), _count(patterns.assertion, new)
        if has < had:
            acks.append(Note(f"단언 감소: {path} ({had} → {has})", path))

    if moved_in < moved_out:
        acks.append(f"단언 감소: 옮겨진 테스트 ({moved_out} → {moved_in})")

    for path in paths:
        if _count(patterns.suppress, after[path]) > _count(patterns.suppress, before[path]):
            line = first_new_match(patterns.suppress, before[path], after[path])
            acks.append(Note(f"억제 주석 추가: {path}", path, line))
    return acks


def find_security_weakening(
    root: Path,
    since: str,
    tree: str,
    paths: list[str],
    tests: Patterns,
    security: SecurityPatterns,
) -> list[str]:
    """Fewer security controls, or more switches that turn one off, in code that is not a test."""
    acks: list[str] = []
    skipped = set(matching(tests.paths, paths))
    for path in sorted(set(paths) - skipped):
        old, new = read_text(root, since, path), read_text(root, tree, path)
        had, has = _count(security.controls, old), _count(security.controls, new)
        if has < had:
            what = "파일 삭제" if new is None else f"{had} → {has}"
            acks.append(Note(f"보안 통제 표현 감소: {path} ({what})", path))
        if _count(security.disables, new) > _count(security.disables, old):
            line = first_new_match(security.disables, old, new)
            acks.append(Note(f"보안 해제 표현 추가: {path}", path, line))
    return acks


def find_silent_failures(
    root: Path, since: str, tree: str, paths: list[str], tests: Patterns
) -> list[str]:
    """More places that take an error and carry on, in code that is not a test."""
    acks: list[str] = []
    skipped = set(matching(tests.paths, paths))
    for path in sorted(set(paths) - skipped):
        old, new = read_text(root, since, path), read_text(root, tree, path)
        had, has = _count(tests.swallow, old), _count(tests.swallow, new)
        if has > had:
            line = first_new_match(tests.swallow, old, new)
            acks.append(Note(f"조용한 실패 표현 추가: {path} ({had} → {has})", path, line))
    return acks


def find_config_weakening(judged: Config, current: Config) -> list[str]:
    """Compare the config a change is judged by with the one it proposes."""
    acks: list[str] = []
    for name, check in judged.checks.items():
        proposed = current.checks.get(name)
        if proposed is None:
            if name not in SECURITY_CHECKS:  # those exist whether or not they are written
                acks.append(f"검사 삭제: {name}")
            continue
        if proposed.timeout_sec < check.timeout_sec:
            acks.append(f"timeout 축소: {name} ({check.timeout_sec} → {proposed.timeout_sec}초)")
        if proposed.retries > check.retries:
            acks.append(f"재시도 증가: {name} ({check.retries} → {proposed.retries})")
        if check.sarif and not proposed.sarif:
            acks.append(f"스캐너 결과 판정 삭제: {name}")
        elif check.sarif and SEVERITIES.index(proposed.fail_on) > SEVERITIES.index(check.fail_on):
            acks.append(f"차단 기준 완화: {name} ({check.fail_on} → {proposed.fail_on})")
        if name == REGRESSION and check.build_argv and not proposed.build_argv:
            acks.append(f"빌드 확인 삭제: {name}")
    known = {(q.check, q.reason, q.date) for q in judged.quarantine}
    for entry in current.quarantine:
        if (entry.check, entry.reason, entry.date) not in known:
            acks.append(f"격리 목록 추가: {entry.check} ({entry.reason}, {entry.date})")
    if current.patterns != judged.patterns:
        acks.append("테스트 인식 패턴 변경: [tests]")
    if current.security != judged.security:
        acks.append("보안 통제 패턴 변경: [security]")
    if current.dependencies != judged.dependencies:
        acks.append("의존성 파일 패턴 변경: [dependencies]")
    if current.db.version != judged.db.version:
        acks.append("마이그레이션 버전 패턴 변경: [db] version")
    for label, before, after in (
        ("경로", judged.db.paths, current.db.paths),
        ("검사", judged.db.checks, current.db.checks),
    ):
        removed = [item for item in before if item not in after]
        if removed:
            acks.append(f"DB {label} 삭제: {', '.join(removed)}")
    # A check moved into this list stops running for every other change.
    moved = [n for n in current.db.checks if n in judged.checks and n not in judged.db.checks]
    if moved:
        acks.append(f"항상 실행하던 검사를 DB 변경 때만 실행: {', '.join(moved)}")
    proposed_rules = {rule.id: rule for rule in current.guard}
    for rule in judged.guard:
        if rule.id not in proposed_rules:
            acks.append(f"guard 규칙 삭제: {rule.id}")
    known_rules = {rule.id: rule for rule in judged.guard}
    for rule in current.guard:
        if known_rules.get(rule.id) != rule:
            verb = "변경" if rule.id in known_rules else "추가"
            acks.append(f"guard 규칙 {verb}: {rule.id} ({rule.action}, {rule.reason})")
    accepted = set(judged.vet_allow)
    for allow in current.vet_allow:
        if allow not in accepted:
            acks.append(
                f"스킬 점검 예외 추가: {allow.path} {allow.rule} ({allow.reason}, ~{allow.expires})"
            )
    return acks
