"""Proofs that run the changed tests on the base code and on the current tree.

regression (fix): they fail on the base and pass now.
behavior (refactor): they pass on both, so they pin what the code did before.
"""

import contextlib
import shutil
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from gatejigi.checks.runner import run_command
from gatejigi.core.config import BEHAVIOR, CheckDef, Criteria, Patterns, regression_hash
from gatejigi.core.evidence import CheckResult
from gatejigi.core.git import (
    changed_paths,
    export_rev,
    file_modes,
    merge_base,
    read_blob,
    read_text,
)
from gatejigi.core.paths import matching, safe_dest

TESTS_PLACEHOLDER = "{tests}"


EXECUTABLE = "100755"
REGULAR = ("100644", EXECUTABLE)


def changed_tests(root: Path, since: str, tree: str, patterns: Patterns) -> dict[str, str]:
    """Test files added or changed since the base, with their git mode.

    Only regular files that hold a test count: a deleted file proves nothing, a link would be
    copied as something else, and data files under a test folder are not tests.
    """
    modes = file_modes(root, tree)
    found = {}
    for path in matching(patterns.paths, changed_paths(root, since, tree)):
        if modes.get(path) not in REGULAR:
            continue
        text = read_text(root, tree, path)
        if text and patterns.function.search(text):
            found[path] = modes[path]
    return found


def _expand(argv: tuple[str, ...], tests: list[str]) -> tuple[str, ...]:
    # A leading "./" keeps a file name that starts with "-" from being read as an option.
    safe = [f"./{path}" if path.startswith("-") else path for path in tests]
    out: list[str] = []
    for arg in argv:
        out += safe if arg == TESTS_PLACEHOLDER else [arg]
    return tuple(out)


def _overlay(root: Path, tree: str, tests: dict[str, str], dest: Path) -> None:
    for path, mode in tests.items():
        target = safe_dest(dest, path)
        # The base may hold a file where a folder is needed now, or the other way round.
        for parent in reversed(target.relative_to(dest.resolve()).parents[:-1]):
            blocker = dest.resolve() / parent
            if blocker.is_symlink() or blocker.is_file():
                blocker.unlink()
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            with contextlib.suppress(FileNotFoundError):
                target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_blob(root, tree, path) or b"")
        target.chmod(0o755 if mode == EXECUTABLE else 0o644)


def run_proof(
    root: Path, criteria: Criteria, check: CheckDef, name: str, tree: str, log_dir: Path
) -> CheckResult:
    preserve = name == BEHAVIOR
    started = time.monotonic()

    since = merge_base(root, criteria.base_rev) if criteria.base_rev else None
    proof_hash = regression_hash(check, since)

    def done(status: str, note: str, tests: int = 0, log: str | None = None) -> CheckResult:
        duration_ms = int((time.monotonic() - started) * 1000)
        return CheckResult(name, status, proof_hash, duration_ms, {"tests": tests}, log, note)

    if since is None:
        return done("blocked", "base 를 찾을 수 없음")
    tests = changed_tests(root, since, tree, criteria.config.patterns)
    if not tests and preserve:
        return done("not_run", "추가·변경된 테스트 파일 없음")
    if not tests:
        return done("failed", "추가·변경된 테스트 파일 없음")
    argv = _expand(check.argv, list(tests))

    with tempfile.TemporaryDirectory() as tmp:
        base_dir = Path(tmp)
        export_rev(root, since, base_dir)
        _overlay(root, tree, tests, base_dir)
        if check.build_argv:
            build = replace(check, argv=check.build_argv)
            built = run_command(base_dir, build, log_dir / f"{name}-build.log")
            if built.status != "passed":
                # The tests need code the base does not have; a person has to judge this one.
                note = f"base 에서 빌드되지 않음 ({built.note})"
                return done("blocked", note, len(tests), built.log)
        on_base = run_command(base_dir, check, log_dir / f"{name}-base.log", argv=argv)
    if on_base.status == "blocked":
        return done("blocked", f"base 에서 실행하지 못함 ({on_base.note})", len(tests), on_base.log)
    if preserve and on_base.status != "passed":
        # The behavior may have changed, or the test may only use a new name: a person has to look.
        return done("blocked", f"변경 전 코드에서 실패 ({on_base.note})", len(tests), on_base.log)
    if not preserve and on_base.status == "passed":
        return done("failed", "base 에서도 통과: 회귀를 증명하지 못함", len(tests))

    current = run_command(root, check, log_dir / f"{name}.log", argv=argv)
    if current.status == "blocked":
        return done("blocked", f"실행하지 못함 ({current.note})", len(tests), current.log)
    if current.status != "passed":
        return done("failed", f"현재 트리에서 실패 ({current.note})", len(tests), current.log)
    return done("passed", "", len(tests))
