import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from gatejigi.checks.runner import run_command
from gatejigi.checks.verify import run_verify
from gatejigi.core.config import (
    REGRESSION,
    CheckDef,
    Criteria,
    load_criteria,
    parse_config,
    read_worktree_config,
)
from gatejigi.core.evidence import Evidence, append_run
from gatejigi.core.gate import GateResult, evaluate
from gatejigi.core.git import STATE_DIR, current_branch, require_top_level
from gatejigi.core.paths import safe_dest
from gatejigi.core.workdoc import work_key


def _work_label(branch: str | None) -> str | None:
    key = work_key(branch)
    return "/".join(key) if key else None


def _render_evidence(evidence: Evidence) -> str:
    lines = []
    for name, result in evidence.results.items():
        line = f"[{result.status}] {name} ({result.duration_ms / 1000:.1f}s)"
        if result.note:
            line += f" {result.note}"
        if result.log:
            line += f" — 로그 {result.log}"
        lines.append(line)
    return "\n".join(lines)


def render_gate(result: GateResult) -> str:
    lines = ["gate: 통과" if result.passed else "gate: 실패"]
    for title, items in (
        ("실패", result.failures),
        ("사람 확인 필요", result.acks),
        ("경고", result.warnings),
    ):
        if items:
            lines.append(f"{title}:")
            lines += [f"  - {item}" for item in items]
    return "\n".join(lines)


def _verify(
    root: Path, criteria: Criteria, only: list[str], branch: str | None, prove: bool = False
) -> int:
    evidence = run_verify(root, criteria, only=only, prove=prove)
    append_run(root, evidence, _work_label(branch), datetime.now(UTC).isoformat(timespec="seconds"))
    print(_render_evidence(evidence))
    quarantined = {q.check for q in criteria.config.quarantine}
    failing = [
        name
        for name, r in evidence.results.items()
        if r.status == "failed" or (r.status == "flaky" and name not in quarantined)
    ]
    return 1 if failing else 0


def cmd_verify(args: argparse.Namespace) -> int:
    root = Path(args.root)
    require_top_level(root)
    criteria = load_criteria(root, args.base)
    return _verify(root, criteria, args.only, current_branch(root), args.prove_regression)


def _gate(
    root: Path, criteria: Criteria, branch: str | None, ci: bool, pushing: bool = False
) -> tuple[int, str]:
    result = evaluate(root, criteria, branch=branch, ci=ci, pushing=pushing)
    return (0 if result.passed else 1), render_gate(result)


def cmd_gate(args: argparse.Namespace) -> int:
    root = Path(args.root)
    require_top_level(root)
    criteria = load_criteria(root, args.base)
    code, text = _gate(root, criteria, args.branch or current_branch(root), args.ci)
    print(text)
    return code


def _pre_commit(root: Path) -> int:
    current = read_worktree_config(root)
    config = current[0] if current else parse_config("")
    check = CheckDef(
        "secrets", config.staged_secrets_argv, config.checks["secrets"].timeout_sec, True
    )
    log_path = safe_dest(root, f"{STATE_DIR}/logs/pre-commit/secrets.log")
    result = run_command(root, check, log_path)
    if result.status == "passed":
        return 0
    if result.status == "blocked":
        print(f"경고: 비밀 스캔을 실행하지 못함 ({result.note}). 도구 설치 필요", file=sys.stderr)
        return 0
    print(log_path.read_text(encoding="utf-8", errors="replace"), file=sys.stderr)
    print("비밀 스캔 실패: 위 항목을 제거한 뒤 다시 커밋", file=sys.stderr)
    return 1


def _ci(root: Path) -> int:
    base_ref = os.environ.get("GITHUB_BASE_REF", "")
    branch = os.environ.get("GITHUB_HEAD_REF", "") or current_branch(root)
    criteria = load_criteria(root, f"origin/{base_ref}" if base_ref else None)
    # CI reruns the proof itself for fix work; a local result is not carried over.
    key = work_key(branch)
    prove = bool(key and key[0] == "fix" and REGRESSION in criteria.config.checks)
    verify_code = _verify(root, criteria, [], branch, prove)
    gate_code, text = _gate(root, criteria, branch, True)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"```\n{text}\n```\n")
    return 1 if verify_code or gate_code else 0


def cmd_hook(args: argparse.Namespace) -> int:
    root = Path(args.root)
    require_top_level(root)
    if args.stage == "pre-commit":
        return _pre_commit(root)
    if args.stage == "ci":
        return _ci(root)
    criteria = load_criteria(root)
    code, text = _gate(root, criteria, current_branch(root), False, pushing=True)
    print(text)
    return code
