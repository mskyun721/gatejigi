import os
import subprocess
import tempfile
from pathlib import Path

from gatejigi.errors import GatejigiError

STATE_DIR = ".gatejigi"


def _run(
    root: Path, args: tuple[str, ...], env: dict[str, str] | None
) -> subprocess.CompletedProcess:
    full_env = {**os.environ, **(env or {})}
    try:
        return subprocess.run(  # noqa: S603
            ["git", "-C", str(root), *args],  # noqa: S607
            capture_output=True,
            env=full_env,
            check=False,
        )
    except OSError as exc:
        raise GatejigiError(f"git 을 실행할 수 없음: {exc.strerror or exc}") from exc


def git(root: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> str:
    """Run git in root and return stdout without the trailing newline."""
    done = _run(root, args, env)
    if check and done.returncode != 0:
        detail = done.stderr.decode("utf-8", "replace").strip().splitlines()
        if "not a git repository" in " ".join(detail):
            raise GatejigiError(f"git 저장소 아님: {root}")
        raise GatejigiError(f"git {args[0]} 실패: {detail[-1] if detail else done.returncode}")
    return done.stdout.decode("utf-8", "replace").rstrip("\n")


def _with_snapshot_index(root: Path, work):
    # A throwaway index keeps the user's staging area untouched.
    git(root, "rev-parse", "--git-dir")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        if resolve_rev(root, "HEAD"):
            # Seeding from HEAD keeps tracked files tracked. The real index is not copied: its
            # stat cache can report a file rewritten within the same second as unchanged.
            git(root, "read-tree", "HEAD", env=env)
        git(root, "add", "-A", env=env)
        # An exclude pathspec errors out when the directory is gitignored, so drop it afterwards.
        git(root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", STATE_DIR, env=env)
        return work(env)


def tree_hash(root: Path) -> str:
    """Git tree hash of the working tree: tracked and untracked files, ignored ones excluded."""
    return _with_snapshot_index(root, lambda env: git(root, "write-tree", env=env))


def export_tree(root: Path, dest: Path) -> None:
    """Write the same snapshot that tree_hash() hashes into dest."""
    prefix = str(dest.resolve()) + os.sep
    _with_snapshot_index(
        root, lambda env: git(root, "checkout-index", "-a", f"--prefix={prefix}", env=env)
    )


def resolve_rev(root: Path, rev: str) -> str | None:
    done = _run(root, ("rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"), None)
    value = done.stdout.decode().strip()
    return value if done.returncode == 0 and value else None


def merge_base(root: Path, rev: str) -> str | None:
    if resolve_rev(root, "HEAD") is None or resolve_rev(root, rev) is None:
        return None
    done = _run(root, ("merge-base", "HEAD", rev), None)
    value = done.stdout.decode().strip()
    return value if done.returncode == 0 and value else None


def show_file(root: Path, rev: str, path: str) -> str | None:
    done = _run(root, ("show", f"{rev}:{path}"), None)
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", "replace")


def _untracked(root: Path) -> list[str]:
    out = git(root, "ls-files", "-z", "--others", "--exclude-standard")
    return [p for p in out.split("\0") if p and not p.startswith(f"{STATE_DIR}/")]


def changed_paths(root: Path, since: str | None) -> list[str]:
    """Paths that differ from since, plus untracked files. Everything when since is None."""
    if since is None:
        out = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        tracked = [p for p in out.split("\0") if p and not p.startswith(f"{STATE_DIR}/")]
        return sorted(set(tracked))
    out = git(root, "diff", "--name-only", "-z", since, "--")
    tracked = [p for p in out.split("\0") if p]
    return sorted(set(tracked) | set(_untracked(root)))


def _line_count(path: Path) -> int:
    try:
        data = path.read_bytes()
    except OSError:
        return 0
    if b"\0" in data:
        return 0
    return len(data.splitlines())


def changed_lines(root: Path, since: str | None) -> dict[str, int]:
    """Added plus deleted lines per path. Untracked files count every line, binaries count 0."""
    if since is None:
        return {p: _line_count(root / p) for p in changed_paths(root, None)}
    counts: dict[str, int] = {}
    out = git(root, "diff", "--numstat", "-z", since, "--")
    fields = [f for f in out.split("\0") if f]
    index = 0
    while index < len(fields):
        added, deleted, path = (fields[index].split("\t", 2) + ["", ""])[:3]
        if path:
            index += 1
        else:
            # Renames are reported as "added<TAB>deleted<TAB>" followed by old and new path.
            path = fields[index + 2] if index + 2 < len(fields) else ""
            index += 3
        if path:
            counts[path] = (int(added) if added.isdigit() else 0) + (
                int(deleted) if deleted.isdigit() else 0
            )
    for path in _untracked(root):
        counts[path] = _line_count(root / path)
    return dict(sorted(counts.items()))


def current_branch(root: Path) -> str | None:
    done = _run(root, ("symbolic-ref", "--quiet", "--short", "HEAD"), None)
    value = done.stdout.decode().strip()
    return value if done.returncode == 0 and value else None
