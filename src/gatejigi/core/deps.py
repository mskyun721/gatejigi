"""Rules for changes to dependency declarations: pinned versions, a lock file, a human look."""

from pathlib import Path

from gatejigi.core.config import Dependencies
from gatejigi.core.git import added_lines, file_modes
from gatejigi.core.notes import Note
from gatejigi.core.paths import match_path, matching

MAX_SHOWN = 5
MAX_EXCERPT = 80


def needs_lookup(deps: Dependencies, since: str | None, paths: list[str]) -> bool:
    """Whether this change has to have its new packages looked up."""
    return deps.registry_check and since is not None and bool(matching(deps.manifests, paths))


def find_dependency_issues(
    root: Path, since: str, tree: str, paths: list[str], deps: Dependencies
) -> tuple[list[str], list[str]]:
    """(failures, acks) for the dependency files a change touches."""
    present = file_modes(root, tree)
    changed = [p for p in matching(deps.manifests, paths) if p in present]
    if not changed:
        return [], []
    failures: list[str] = []
    for path in changed:
        for line in added_lines(root, since, tree, path):
            if deps.floating.search(line):
                excerpt = " ".join(line.split())[:MAX_EXCERPT]
                failures.append(
                    Note(f"범위 지정 버전: {path} ({excerpt}) — 정확한 버전으로 고정", path)
                )
    if not any(match_path(pattern, p) for p in present for pattern in deps.locks):
        failures.append(
            "의존성 잠금 파일 없음: 의존성 파일을 바꾸려면 잠금 파일을 함께 커밋 "
            f"({', '.join(changed[:MAX_SHOWN])})"
        )
    more = f" 외 {len(changed) - MAX_SHOWN}개" if len(changed) > MAX_SHOWN else ""
    shown = ", ".join(changed[:MAX_SHOWN]) + more
    acks = [f"의존성 파일 변경: {shown} — 추가·변경한 의존성의 이름·출처·이유를 PR 본문에 기록"]
    return failures, acks
