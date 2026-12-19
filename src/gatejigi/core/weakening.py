"""Signs that a change lowers the bar it is judged by. Each one needs a human to look."""

import re
from pathlib import Path

from gatejigi.core.config import REGRESSION, Config, Patterns
from gatejigi.core.git import read_blob, read_text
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
                acks.append(f"테스트 파일을 읽을 수 없게 됨 (크기 또는 형식): {path}")
            continue
        if old is None:
            if _count(patterns.skip, new):
                acks.append(f"건너뛰기 표시가 있는 테스트 추가: {path}")
            moved_in += _count(patterns.assertion, new)
            continue
        gone = sorted(_names(patterns.function, old) - kept)
        if new is None:
            if gone or not _names(patterns.function, old):
                acks.append(f"테스트 파일 삭제: {path}")
            else:
                moved_out += _count(patterns.assertion, old)
            continue
        if gone:
            acks.append(f"테스트 함수 삭제: {path} ({_shown(gone)})")
        if _count(patterns.skip, new) > _count(patterns.skip, old):
            acks.append(f"건너뛰기 표시 추가: {path}")
        had, has = _count(patterns.assertion, old), _count(patterns.assertion, new)
        if has < had:
            acks.append(f"단언 감소: {path} ({had} → {has})")

    if moved_in < moved_out:
        acks.append(f"단언 감소: 옮겨진 테스트 ({moved_out} → {moved_in})")

    for path in paths:
        if _count(patterns.suppress, after[path]) > _count(patterns.suppress, before[path]):
            acks.append(f"억제 주석 추가: {path}")
    return acks


def find_config_weakening(judged: Config, current: Config) -> list[str]:
    """Compare the config a change is judged by with the one it proposes."""
    acks: list[str] = []
    for name, check in judged.checks.items():
        proposed = current.checks.get(name)
        if proposed is None:
            if not check.security:
                acks.append(f"검사 삭제: {name}")
            continue
        if proposed.timeout_sec < check.timeout_sec:
            acks.append(f"timeout 축소: {name} ({check.timeout_sec} → {proposed.timeout_sec}초)")
        if proposed.retries > check.retries:
            acks.append(f"재시도 증가: {name} ({check.retries} → {proposed.retries})")
        if name == REGRESSION and check.build_argv and not proposed.build_argv:
            acks.append(f"빌드 확인 삭제: {name}")
    known = {(q.check, q.reason, q.date) for q in judged.quarantine}
    for entry in current.quarantine:
        if (entry.check, entry.reason, entry.date) not in known:
            acks.append(f"격리 목록 추가: {entry.check} ({entry.reason}, {entry.date})")
    if current.patterns != judged.patterns:
        acks.append("테스트 인식 패턴 변경: [tests]")
    return acks
