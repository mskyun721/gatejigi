import tempfile
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from gatejigi import __version__
from gatejigi.checks.conflicts import find_conflict_markers
from gatejigi.checks.packages import run_packages
from gatejigi.checks.regression import run_proof
from gatejigi.checks.runner import run_command
from gatejigi.checks.scan import judge_scan
from gatejigi.checks.skills import SKILLS, run_skills
from gatejigi.core.baseline import Baseline, load_baseline
from gatejigi.core.config import (
    BEHAVIOR,
    BUILTIN_CHECKS,
    PACKAGES,
    REGRESSION,
    SARIF_PLACEHOLDER,
    CheckDef,
    Criteria,
)
from gatejigi.core.db import touched
from gatejigi.core.deps import needs_lookup
from gatejigi.core.evidence import CheckResult, Evidence, read_evidence, write_evidence
from gatejigi.core.git import STATE_DIR, changed_paths, export_tree, merge_base, tree_hash
from gatejigi.core.paths import safe_dest
from gatejigi.errors import GatejigiError

TREE_PLACEHOLDER = "{tree}"
CONFLICTS = "conflicts"
SECRETS = "secrets"
CONFLICTS_HASH = "builtin:conflicts:1"


def _since(root: Path, criteria: Criteria) -> str | None:
    return merge_base(root, criteria.base_rev) if criteria.base_rev else None


def _run_conflicts(root: Path, criteria: Criteria, tree: str) -> CheckResult:
    started = time.monotonic()
    found = find_conflict_markers(root, changed_paths(root, _since(root, criteria), tree))
    duration_ms = int((time.monotonic() - started) * 1000)
    status = "failed" if found else "passed"
    note = ("충돌 표시 남음: " + ", ".join(found[:5])) if found else ""
    return CheckResult(
        CONFLICTS, status, CONFLICTS_HASH, duration_ms, {"files": len(found)}, None, note
    )


def _run_once(root: Path, check: CheckDef, log_path: Path, baseline: Baseline) -> CheckResult:
    snapshot = TREE_PLACEHOLDER in check.argv
    if not snapshot and not check.sarif:
        return run_command(root, check, log_path)
    with tempfile.TemporaryDirectory() as tmp:
        # The scanner sees exactly the content the evidence is keyed on, without ignored files.
        # Its result goes beside that snapshot, not into it.
        tree_dir, sarif_path = Path(tmp) / "tree", Path(tmp) / "out" / "result.sarif"
        sarif_path.parent.mkdir()
        if snapshot:
            tree_dir.mkdir()
            export_tree(root, tree_dir)
        # The secret scanner's ignore list names files by project path, which only matches when it
        # runs inside the snapshot.
        inside = snapshot and check.id == SECRETS and not check.sarif
        argv = tuple(
            ("." if inside else str(tree_dir))
            if arg == TREE_PLACEHOLDER
            else arg.replace(SARIF_PLACEHOLDER, str(sarif_path))
            for arg in check.argv
        )
        result = run_command(root, check, log_path, argv=argv, cwd=tree_dir if inside else None)
        if not check.sarif:
            return result
        return judge_scan(
            root, check, result, sarif_path, tree_dir if snapshot else None, baseline, log_path
        )


def _run_external(root: Path, check: CheckDef, log_path: Path, baseline: Baseline) -> CheckResult:
    first = _run_once(root, check, log_path, baseline)
    if first.status != "failed" or check.sarif:
        return first  # a scanner's findings do not go away on a second run
    for attempt in range(1, check.retries + 1):
        again = _run_once(root, check, log_path, baseline)
        if again.status == "passed":
            # Passing on a retry is not passing: the gate decides what a flaky check is worth.
            duration_ms = first.duration_ms + again.duration_ms
            note = f"재시도 {attempt}회째 통과"
            return replace(first, status="flaky", duration_ms=duration_ms, note=note)
    return first


def run_verify(
    root: Path,
    criteria: Criteria,
    *,
    only: Sequence[str] = (),
    prove: bool = False,
    preserve: bool = False,
) -> Evidence:
    """Run the checks and record evidence. The proofs (prove: regression, preserve: behavior)
    run only when asked for."""
    asked = [name for name, on in ((REGRESSION, prove), (BEHAVIOR, preserve)) if on]
    known = (*BUILTIN_CHECKS, *criteria.config.checks)
    for name in only:
        if name not in known:
            raise GatejigiError(f"알 수 없는 검사: {name} (가능: {', '.join(known)})")
    tree = tree_hash(root)
    results: dict[str, CheckResult] = {}
    previous = read_evidence(root, tree)
    if previous is not None:
        kept = previous.results if only else {}
        proofs = {n: r for n, r in previous.results.items() if n in (REGRESSION, BEHAVIOR)}
        results.update({**kept, **proofs})
    if asked and REGRESSION not in criteria.config.checks:
        raise GatejigiError(
            "회귀 증명 명령이 없음 (동작 보존 확인도 같은 명령을 씀): "
            f"gatejigi.toml 의 [checks.{REGRESSION}]"
        )

    baseline = load_baseline(root, criteria.base_rev)
    wanted = {*only, *asked}
    config = criteria.config
    idle = {REGRESSION, BEHAVIOR}
    since = _since(root, criteria)
    paths = changed_paths(root, since, tree)
    if not needs_lookup(config.dependencies, since, paths):
        idle.add(PACKAGES)
        if PACKAGES in only:
            raise GatejigiError(
                f"{PACKAGES}: 조회할 변경이 없음 (base 의 dependencies.registry_check 가 켜져 있고 "
                "의존성 선언 파일이 바뀐 경우에만 실행)"
            )
    if not touched(config.db, paths):
        idle |= set(config.db.checks)
    selected = [
        name for name in (*known, BEHAVIOR) if (not only and name not in idle) or name in wanted
    ]
    for name in selected:
        if name == CONFLICTS:
            results[name] = _run_conflicts(root, criteria, tree)
        elif name == SKILLS:
            log_path = safe_dest(root, f"{STATE_DIR}/logs/{tree[:12]}/{name}.log")
            results[name] = run_skills(root, criteria, since, tree, log_path)
        elif name == PACKAGES:
            results[name] = run_packages(root, criteria, since, tree, paths)
        elif name in (REGRESSION, BEHAVIOR):
            log_dir = safe_dest(root, f"{STATE_DIR}/logs/{tree[:12]}")
            check = criteria.config.checks[REGRESSION]
            results[name] = run_proof(root, criteria, check, name, tree, log_dir)
        else:
            check = criteria.config.checks[name]
            log_path = safe_dest(root, f"{STATE_DIR}/logs/{tree[:12]}/{name}.log")
            results[name] = _run_external(root, check, log_path, baseline)

    if tree_hash(root) != tree:
        raise GatejigiError("검사가 작업 트리를 바꿈: 변경을 확인한 뒤 다시 실행")
    evidence = Evidence(tree=tree, gatejigi_version=__version__, results=results)
    write_evidence(root, evidence)
    return evidence
