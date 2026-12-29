import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from gatejigi.hosts import HOSTS
from gatejigi.resources import data_root
from gatejigi.setup.lock import LOCK_NAME, Lock, LockEntry, sha256_bytes
from gatejigi.setup.paths import safe_dest
from gatejigi.setup.plan import (
    HOOK_STAGES,
    IGNORE_FILE,
    PR_TEMPLATE,
    PR_TEMPLATE_SOURCE,
    THREAT_MODEL,
    THREAT_MODEL_SOURCE,
    Action,
)

__all__ = [
    "UninstallResult",
    "apply_plan",
    "check",
    "prune_empty_parents",
    "safe_dest",
    "uninstall",
    "write_atomic",
]


def write_atomic(target: Path, data: bytes, mode: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".gatejigi-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def apply_plan(root: Path, actions: Sequence[Action], lock: Lock) -> None:
    """Perform the create/append actions, recording each managed file in lock as it lands.

    lock is updated in place so that a failure part-way still leaves an accurate record.
    """
    pending = [a for a in actions if a.status in ("create", "append")]
    # Validate every destination before the first write so a refusal leaves nothing half-done.
    targets = {a.dest: safe_dest(root, a.dest) for a in pending}

    for action in actions:
        if action.managed and action.status == "unchanged" and action.source:
            lock.files[action.dest] = LockEntry(sha256_bytes(action.content), action.source)
    for action in pending:
        target = targets[action.dest]
        if action.status == "append":
            existing = target.read_bytes() if target.is_file() else b""
            if existing and not existing.endswith(b"\n"):
                existing += b"\n"
            write_atomic(target, existing + action.content, action.mode)
            if action.dest == IGNORE_FILE:
                line = action.content.decode("utf-8").rstrip("\n")
                if line not in lock.gitignore_lines:
                    lock.gitignore_lines.append(line)
        else:
            write_atomic(target, action.content, action.mode)
            if action.managed and action.source:
                lock.files[action.dest] = LockEntry(sha256_bytes(action.content), action.source)


def check(root: Path, lock: Lock) -> list[str]:
    """Managed files that are missing or no longer match the recorded hash."""
    drifted = []
    for dest, entry in sorted(lock.files.items()):
        path = root / dest
        if not path.is_file() or sha256_bytes(path.read_bytes()) != entry.sha256:
            drifted.append(dest)
    return drifted


@dataclass
class UninstallResult:
    removed: list[str] = field(default_factory=list)
    kept_modified: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def prune_empty_parents(root: Path, path: Path) -> None:
    base = root.resolve()
    parent = path.parent
    while parent != base and base in parent.parents:
        try:
            parent.rmdir()
        except OSError:
            return
        parent = parent.parent


def uninstall(root: Path, lock: Lock) -> UninstallResult:
    """Remove what setup wrote. Anything the user changed since is kept."""
    # Resolve every path first: one that escapes the project aborts before anything is removed.
    files = {dest: safe_dest(root, dest) for dest in sorted(lock.files)}
    hooks = {f".git/hooks/{stage}": stage for stage in HOOK_STAGES}
    hook_paths = {dest: safe_dest(root, dest) for dest in hooks}
    guards = {
        spec.guard.settings: (safe_dest(root, spec.guard.settings), spec.guard)
        for spec in HOSTS.values()
        if spec.guard
    }
    ignore = safe_dest(root, IGNORE_FILE)
    lock_path = safe_dest(root, LOCK_NAME)
    frame = safe_dest(root, THREAT_MODEL)

    result = UninstallResult()
    for dest, path in files.items():
        if not path.is_file():
            result.missing.append(dest)
        elif sha256_bytes(path.read_bytes()) != lock.files[dest].sha256:
            result.kept_modified.append(dest)
        else:
            path.unlink()
            prune_empty_parents(root, path)
            result.removed.append(dest)

    for dest, stage in hooks.items():
        hook = hook_paths[dest]
        if not hook.is_file():
            continue
        shipped = (data_root() / "templates" / "githooks" / stage).read_bytes()
        if hook.read_bytes() == shipped:
            hook.unlink()
            result.removed.append(dest)
        elif b"gatejigi hook" in hook.read_bytes():
            result.kept_modified.append(dest)

    for dest, (path, codec) in guards.items():
        if not path.is_file():
            continue
        if path.read_bytes() == (data_root() / codec.source).read_bytes():
            path.unlink()
            prune_empty_parents(root, path)
            result.removed.append(dest)
        elif codec.registered(path.read_text("utf-8", "replace")):
            result.kept_modified.append(dest)

    # The threat model frame goes only while nobody has written in it.
    if frame.is_file() and frame.read_bytes() == (data_root() / THREAT_MODEL_SOURCE).read_bytes():
        frame.unlink()
        result.removed.append(THREAT_MODEL)

    template = safe_dest(root, PR_TEMPLATE)
    shipped = (data_root() / PR_TEMPLATE_SOURCE).read_bytes()
    if template.is_file() and template.read_bytes() == shipped:
        template.unlink()
        prune_empty_parents(root, template)
        result.removed.append(PR_TEMPLATE)

    if lock.gitignore_lines and ignore.is_file():
        lines = ignore.read_text(encoding="utf-8").splitlines()
        kept = [line for line in lines if line not in lock.gitignore_lines]
        if kept != lines:
            if kept:
                ignore.write_text("\n".join(kept) + "\n", encoding="utf-8")
            else:
                ignore.unlink()
            result.removed.append(f"{IGNORE_FILE} 의 {', '.join(lock.gitignore_lines)}")

    lock_path.unlink(missing_ok=True)
    return result
