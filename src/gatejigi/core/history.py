"""History files: lines that outlive the worktree they were written from."""

from pathlib import Path

from gatejigi.core.git import STATE_DIR, git, is_ignored
from gatejigi.core.paths import safe_dest


def _main_worktree(root: Path) -> Path | None:
    """The main worktree when root is a linked one, unless the files would show up untracked."""
    common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    main = common.parent
    if common.name != ".git" or main.resolve() == root.resolve():
        return None
    return main if is_ignored(main, f"{STATE_DIR}/x") else None


def _files(root: Path, name: str) -> list[Path]:
    homes = [home for home in (_main_worktree(root), root) if home]
    return [safe_dest(home, f"{STATE_DIR}/{name}") for home in homes]


def append_history(root: Path, name: str, text: str) -> None:
    """Removing a linked worktree deletes its ignored files, so the main one keeps the history.
    A sandbox may allow writes under root alone; then the line stays there."""
    *others, own = _files(root, name)
    for path in (*others, own):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(text)
            return
        except OSError:
            if path is own:
                raise


def read_history(root: Path, name: str) -> list[str]:
    lines: list[str] = []
    for path in _files(root, name):
        if path.is_file():
            lines += path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines


def hand_over_history(root: Path, name: str) -> None:
    """Move the lines a linked worktree kept to itself to the main one, before it is removed."""
    *others, own = _files(root, name)
    if others and own.is_file():
        others[0].parent.mkdir(parents=True, exist_ok=True)
        with others[0].open("a", encoding="utf-8") as handle:
            handle.write(own.read_text(encoding="utf-8", errors="replace"))
        own.unlink()
