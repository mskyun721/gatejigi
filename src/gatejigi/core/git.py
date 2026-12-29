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
            stdin=subprocess.DEVNULL,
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


def _registered_submodules(root: Path) -> set[str]:
    done = _run(root, ("config", "-f", ".gitmodules", "--get-regexp", r"\.path$"), None)
    if done.returncode != 0:
        return set()
    lines = done.stdout.decode("utf-8", "replace").splitlines()
    return {line.split(" ", 1)[1] for line in lines if " " in line}


def _reject_nested_repositories(root: Path, env: dict[str, str]) -> None:
    # A nested repository is stored as one commit id, so edits inside it would be invisible.
    entries = git(root, "ls-files", "-s", "-z", env=env).split("\0")
    links = [e.split("\t", 1)[1] for e in entries if e.startswith("160000 ") and "\t" in e]
    nested = sorted(set(links) - _registered_submodules(root))
    if nested:
        raise GatejigiError(
            f"중첩 git 저장소는 지원하지 않음: {', '.join(nested[:5])} "
            "(submodule 로 등록하거나 .gitignore 에 추가)"
        )


def _with_snapshot_index(root: Path, work):
    # A throwaway index keeps the user's staging area untouched.
    require_top_level(root)
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        if resolve_rev(root, "HEAD"):
            # Seeding from HEAD keeps tracked files tracked. The real index is not copied: its
            # stat cache can report a file rewritten within the same second as unchanged.
            git(root, "read-tree", "HEAD", env=env)
        done = _run(root, ("add", "-A"), env)
        if done.returncode != 0:
            detail = done.stderr.decode("utf-8", "replace")
            if "does not have a commit checked out" in detail:
                raise GatejigiError(
                    "중첩 git 저장소는 지원하지 않음 "
                    "(커밋이 없는 하위 저장소: submodule 로 등록하거나 .gitignore 에 추가)"
                )
            lines = detail.strip().splitlines()
            raise GatejigiError(f"git add 실패: {lines[-1] if lines else done.returncode}")
        # An exclude pathspec errors out when the directory is gitignored, so drop it afterwards.
        git(root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", STATE_DIR, env=env)
        _reject_nested_repositories(root, env)
        return work(env)


def require_top_level(root: Path) -> None:
    """Criteria and paths are read relative to the repository top, so root must be the top."""
    top = git(root, "rev-parse", "--show-toplevel")
    if Path(top).resolve() != root.resolve():
        raise GatejigiError(f"저장소 최상위가 아님: {root} (최상위에서 실행)")


def is_ignored(root: Path, path: str) -> bool:
    return _run(root, ("check-ignore", "-q", "--", path), None).returncode == 0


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


MAX_BLOB = 1_000_000


def read_blob(root: Path, rev: str, path: str) -> bytes | None:
    """File content at a commit or tree. None when absent."""
    done = _run(root, ("cat-file", "blob", f"{rev}:{path}"), None)
    return done.stdout if done.returncode == 0 else None


def read_text(root: Path, rev: str, path: str) -> str | None:
    """Text content at a commit or tree. None when absent, binary or too large to scan."""
    data = read_blob(root, rev, path)
    if data is None or len(data) > MAX_BLOB or b"\0" in data[:8000]:
        return None
    return data.decode("utf-8", "replace")


def file_modes(root: Path, rev: str) -> dict[str, str]:
    """Git file mode of every path in a commit or tree, e.g. 100644, 100755, 120000."""
    out = git(root, "ls-tree", "-r", "-z", rev)
    modes = {}
    for entry in out.split("\0"):
        head, sep, path = entry.partition("\t")
        if sep:
            modes[path] = head.split(" ", 1)[0]
    return modes


def export_rev(root: Path, rev: str, dest: Path) -> None:
    """Write the files of a commit or tree into dest."""
    prefix = str(dest.resolve()) + os.sep
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git(root, "read-tree", rev, env=env)
        git(root, "checkout-index", "-a", f"--prefix={prefix}", env=env)


def head_tree(root: Path) -> str | None:
    """Tree of the commit a push would send, or None before the first commit."""
    done = _run(root, ("rev-parse", "--verify", "--quiet", "HEAD^{tree}"), None)
    value = done.stdout.decode().strip()
    return value if done.returncode == 0 and value else None


def _empty_tree(root: Path) -> str:
    return git(root, "hash-object", "-t", "tree", "--stdin")


def is_remote_ref(root: Path, name: str) -> bool:
    done = _run(root, ("rev-parse", "--verify", "--quiet", f"refs/remotes/{name}"), None)
    return done.returncode == 0


# Renames stay visible as a delete plus an add, and no attribute or driver can hide lines.
_DIFF_FLAGS = ("--no-renames", "--no-ext-diff", "--no-textconv", "--text")


def changed_paths(root: Path, since: str | None, tree: str | None = None) -> list[str]:
    """Paths that differ between since and the working-tree snapshot. All files when since is None.

    The snapshot tree is compared, not the real index, so index flags cannot hide a file.
    """
    target = tree or tree_hash(root)
    origin = since or _empty_tree(root)
    out = git(root, "diff", "--name-only", "-z", *_DIFF_FLAGS, origin, target, "--")
    return sorted({p for p in out.split("\0") if p})


def _blob_lines(root: Path, rev: str, path: str) -> int:
    done = _run(root, ("cat-file", "blob", f"{rev}:{path}"), None)
    if done.returncode != 0 or b"\0" in done.stdout[:8000]:
        return 0
    return len(done.stdout.splitlines())


def changed_lines(root: Path, since: str | None, tree: str | None = None) -> dict[str, int]:
    """Added plus deleted lines per path between since and the working-tree snapshot."""
    target = tree or tree_hash(root)
    origin = since or _empty_tree(root)
    out = git(root, "diff", "--numstat", "-z", *_DIFF_FLAGS, origin, target, "--")
    counts: dict[str, int] = {}
    for field in out.split("\0"):
        added, deleted, path = (field.split("\t", 2) + ["", ""])[:3]
        if not path:
            continue
        if added.isdigit() and deleted.isdigit():
            counts[path] = int(added) + int(deleted)
        else:
            # Git calls the file binary. An attribute can say that about plain text, so the
            # content decides: real binaries count 0, text counts every line on both sides.
            counts[path] = _blob_lines(root, origin, path) + _blob_lines(root, target, path)
    return dict(sorted(counts.items()))


def added_lines(root: Path, since: str, tree: str, path: str) -> list[str]:
    """Lines the change adds to one file. Every line when the file is new."""
    out = git(root, "diff", "-U0", *_DIFF_FLAGS, since, tree, "--", path)
    return [
        line[1:]
        for line in out.splitlines()
        if line.startswith("+") and not line.startswith("+++ ")
    ]


def current_branch(root: Path) -> str | None:
    done = _run(root, ("symbolic-ref", "--quiet", "--short", "HEAD"), None)
    value = done.stdout.decode().strip()
    return value if done.returncode == 0 and value else None
