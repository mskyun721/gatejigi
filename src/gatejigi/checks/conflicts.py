from pathlib import Path

_OURS = b"<<<<<<< "
_THEIRS = b">>>>>>> "
_MIDDLE = b"======="


def _has_markers(data: bytes) -> bool:
    kinds = set()
    for line in data.splitlines():
        if line.startswith(_OURS):
            kinds.add("ours")
        elif line.startswith(_THEIRS):
            kinds.add("theirs")
        elif line == _MIDDLE:
            kinds.add("middle")
    # A lone "=======" is ordinary text (a heading rule); two kinds mean a leftover conflict.
    return len(kinds) >= 2


def find_conflict_markers(root: Path, paths: list[str]) -> list[str]:
    found = []
    for rel in paths:
        path = root / rel
        if not path.is_file() or path.is_symlink():
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data:
            continue
        if _has_markers(data):
            found.append(rel)
    return found
