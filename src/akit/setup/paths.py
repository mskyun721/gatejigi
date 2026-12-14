from pathlib import Path

from akit.errors import AkitError


def safe_dest(root: Path, dest: str) -> Path:
    """Resolve dest under root, refusing anything that lands outside the project."""
    base = root.resolve()
    target = (base / dest).resolve()
    if target != base and base not in target.parents:
        raise AkitError(f"프로젝트 밖 경로에는 쓰지 않음: {dest}")
    return target
