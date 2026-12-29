"""Score runs: the host's own graders plus this repository's code checks on the files left."""

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from gatejigi.evals.cases import EVAL_DIR, Case, Check
from gatejigi.hosts.base import EvalCase, EvalCodec

CHECK_TIMEOUT_SEC = 60
MAX_COPY_BYTES = 20_000_000
_KEPT_ENV = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TMPDIR")


@dataclass(frozen=True)
class CaseScore:
    name: str
    score: float  # mean of the run scores, 0..1
    run_scores: tuple[float, ...]
    failed: tuple[str, ...]  # graders and checks that failed in any run
    errors: int  # runs the host could not finish
    passed: tuple[tuple[str, int], ...] = ()  # how many runs passed each grader and check


def _copy(source: Path, dest: Path) -> None:
    """Copy regular files only. Links and oversized trees are not followed into the checks."""
    total = 0
    for folder, dirs, files in os.walk(source, followlinks=False):
        here = Path(folder)
        dirs[:] = [d for d in dirs if not (here / d).is_symlink()]
        target = dest / here.relative_to(source)
        target.mkdir(parents=True, exist_ok=True)
        for name in files:
            item = here / name
            if item.is_symlink() or not item.is_file():
                continue
            total += item.stat().st_size
            if total > MAX_COPY_BYTES:
                return
            shutil.copyfile(item, target / name)


def run_check(check: Check, root: Path, case_dir: Path, workspace: Path) -> bool:
    """Exit code 0 passes. The check sees a copy of the files and none of the caller's secrets."""
    with tempfile.TemporaryDirectory() as tmp:
        copy, home = Path(tmp) / "files", Path(tmp) / "home"
        home.mkdir()
        _copy(workspace, copy)
        values = {
            "{python}": sys.executable,
            "{evals}": str(root / EVAL_DIR),
            "{case}": str(case_dir),
            "{workspace}": str(copy),
        }
        argv = list(check.argv)
        for key, value in values.items():
            argv = [arg.replace(key, value) for arg in argv]
        env = {key: os.environ[key] for key in _KEPT_ENV if key in os.environ}
        env["HOME"] = str(home)
        try:
            done = subprocess.run(  # noqa: S603
                argv,
                cwd=home,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=CHECK_TIMEOUT_SEC,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return done.returncode == 0


def score_case(root: Path, case: Case | None, result: EvalCase, codec: EvalCodec) -> CaseScore:
    checks = case.checks if case else ()
    run_scores, failed, errors = [], [], 0
    counts: dict[str, int] = {}
    for run in result.runs:
        items = list(run.graders)
        if run.error:
            # A run that did not finish counts as a failed run, it is not dropped.
            errors += 1
            run_scores.append(0.0)
            continue
        workspace = codec.workspace(run.trace) if checks else None
        for check in checks:
            passed = workspace is not None and run_check(check, root, case.directory, workspace)
            items.append((check.name, check.weight, passed))
        weight = sum(w for _, w, _ in items)
        run_scores.append(sum(w for _, w, ok in items if ok) / weight if weight else 0.0)
        for name, _, ok in items:
            counts[name] = counts.get(name, 0) + bool(ok)
        failed += [name for name, _, ok in items if not ok and name not in failed]
    mean = sum(run_scores) / len(run_scores) if run_scores else 0.0
    return CaseScore(
        result.name,
        round(mean, 4),
        tuple(run_scores),
        tuple(failed),
        errors,
        tuple(counts.items()),
    )
