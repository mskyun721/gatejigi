from pathlib import Path

from gatejigi.errors import GatejigiError

_SOURCES = ("skills", "agents", "hooks", "templates")


def data_root() -> Path:
    """Directory that holds the shipped skills, agents, hooks and templates."""
    here = Path(__file__).resolve()
    for candidate in (here.parent / "_data", here.parents[2]):
        if all((candidate / name).is_dir() for name in _SOURCES):
            return candidate
    raise GatejigiError("패키지 데이터를 찾을 수 없음")


def iter_files(rel: str) -> list[tuple[str, Path]]:
    """Files under data_root()/rel as (posix path relative to data_root, absolute path)."""
    root = data_root()
    found = [
        (path.relative_to(root).as_posix(), path)
        for path in (root / rel).rglob("*")
        if path.is_file() and path.name != ".gitkeep"
    ]
    return sorted(found)
