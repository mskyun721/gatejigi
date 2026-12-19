import re
from functools import lru_cache
from pathlib import Path

from gatejigi.errors import GatejigiError


def safe_dest(root: Path, dest: str) -> Path:
    """Resolve dest under root, refusing anything that lands outside the project."""
    base = root.resolve()
    target = (base / dest).resolve()
    if target != base and base not in target.parents:
        raise GatejigiError(f"프로젝트 밖 경로에는 쓰지 않음: {dest}")
    return target


@lru_cache(maxsize=256)
def _compile(pattern: str) -> re.Pattern[str]:
    out, index = [], 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            out.append(".*")
            index += 2
        elif pattern[index] == "*":
            out.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            out.append("[^/]")
            index += 1
        else:
            out.append(re.escape(pattern[index]))
            index += 1
    return re.compile("".join(out))


def match_path(pattern: str, path: str) -> bool:
    """Glob match on posix paths: '**/' spans directories, '*' stays inside one segment."""
    return _compile(pattern).fullmatch(path) is not None


def matching(patterns: tuple[str, ...], paths: list[str]) -> list[str]:
    return [p for p in paths if any(match_path(pattern, p) for pattern in patterns)]
