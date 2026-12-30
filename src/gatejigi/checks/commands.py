import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from gatejigi.checks.excerpt import render_logs
from gatejigi.checks.runner import run_command
from gatejigi.checks.verify import run_verify
from gatejigi.core.baseline import BASELINE_NAME, write_baseline
from gatejigi.core.config import (
    REGRESSION,
    CheckDef,
    Criteria,
    load_criteria,
    parse_config,
    read_worktree_config,
)
from gatejigi.core.evidence import Evidence, append_gate, append_run
from gatejigi.core.gate import GateResult, evaluate
from gatejigi.core.git import STATE_DIR, current_branch, require_top_level
from gatejigi.core.notes import location
from gatejigi.core.paths import safe_dest
from gatejigi.core.workdoc import work_key


def _work_label(branch: str | None) -> str | None:
    key = work_key(branch)
    return "/".join(key) if key else None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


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


VERDICTS = {"passed": "통과", "failed": "실패", "incomplete": "미완"}
EXIT_CODES = {"passed": 0, "failed": 1, "incomplete": 2}


def render_gate(result: GateResult) -> str:
    lines = [f"gate: {VERDICTS[result.verdict]}"]
    for title, items in (
        ("실패", result.failures),
        ("판정하지 못함", result.incomplete),
        ("사람 확인 필요", result.acks),
        ("경고", result.warnings),
    ):
        if items:
            lines.append(f"{title}:")
            lines += [f"  - {item}" for item in items]
    return "\n".join(lines)


KINDS = ("failure", "incomplete", "ack", "warning")


def gate_items(result: GateResult) -> list[dict]:
    """Every gate item with its kind and, when it points at one, its file and line."""
    items = []
    groups = (result.failures, result.incomplete, result.acks, result.warnings)
    for kind, group in zip(KINDS, groups, strict=True):
        for message in group:
            file, line = location(message)
            items.append({"kind": kind, "message": str(message), "file": file, "line": line})
    return items


def gate_json(result: GateResult) -> str:
    data = {
        "verdict": result.verdict,
        "exit_code": EXIT_CODES[result.verdict],
        "failures": result.failures,
        "incomplete": result.incomplete,
        "acks": result.acks,
        "warnings": result.warnings,
        "items": gate_items(result),
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def render_summary(result: GateResult, evidence: Evidence) -> str:
    """The gate result as markdown for the CI job summary."""
    lines = [
        f"### gatejigi gate: {VERDICTS[result.verdict]}",
        "",
        "| 검사 | 상태 | 비고 |",
        "|---|---|---|",
    ]
    for name, check in evidence.results.items():
        lines.append(f"| {_cell(name)} | {check.status} | {_cell(check.note)} |")
    for title, items in (
        ("실패", result.failures),
        ("판정하지 못함", result.incomplete),
        ("사람 확인 필요", result.acks),
        ("경고", result.warnings),
    ):
        if items:
            lines += ["", f"**{title}**", ""]
            lines += [f"- {' '.join(item.split())}" for item in items]
    return "\n".join(lines) + "\n"


ANNOTATION_LEVELS = {"failure": "error", "incomplete": "error", "ack": "warning"}


def _annotation(item: dict) -> str | None:
    """A workflow command that shows one item on the pull request, at its line when it has one."""
    level = ANNOTATION_LEVELS.get(item["kind"])
    if level is None or (level == "warning" and not item["file"]):
        return None  # a warning with no place to show adds nothing to the summary table

    def data(text: str) -> str:
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    def prop(text: str) -> str:
        return data(text).replace(":", "%3A").replace(",", "%2C")

    props = []
    if item["file"]:
        props.append(f"file={prop(item['file'])}")
        if item["line"]:
            props.append(f"line={item['line']}")
    props.append("title=gatejigi gate")
    return f"::{level} {','.join(props)}::{data(item['message'])}"


def _verify(
    root: Path,
    criteria: Criteria,
    only: list[str],
    branch: str | None,
    prove: bool = False,
    preserve: bool = False,
) -> tuple[int, Evidence]:
    evidence = run_verify(root, criteria, only=only, prove=prove, preserve=preserve)
    append_run(root, evidence, _work_label(branch), _now(), partial=bool(only))
    print(_render_evidence(evidence))
    quarantined = {q.check for q in criteria.config.quarantine}
    failing = [
        name
        for name, r in evidence.results.items()
        if r.status == "failed" or (r.status == "flaky" and name not in quarantined)
    ]
    return (1 if failing else 0), evidence


def _write_baseline(root: Path, evidence: Evidence, only: list[str]) -> int:
    """Record what the scanners found now as the baseline. It takes effect once it is on base."""
    found: dict[str, list[dict]] = {}
    for name, result in evidence.results.items():
        if (only and name not in only) or "findings" not in result.summary:
            continue
        if result.summary["findings"] != len(result.findings):
            print(f"{name}: 이번 실행의 결과가 아님. --only {name} 로 다시 실행", file=sys.stderr)
            return 1
        found[name] = [
            {"fingerprint": f.fingerprint, "rule": f.rule, "path": f.path} for f in result.findings
        ]
    if not found:
        print(
            "기준선에 넣을 스캐너 결과 없음: argv 에 {sarif} 가 있는 검사가 필요", file=sys.stderr
        )
        return 1
    count = write_baseline(root, found)
    print(f"{BASELINE_NAME} 기록: {', '.join(found)} {count}건. 파일이 바뀌었으니 verify 재실행")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    root = Path(args.root)
    require_top_level(root)
    criteria = load_criteria(root, args.base)
    code, evidence = _verify(
        root,
        criteria,
        args.only,
        current_branch(root),
        args.prove_regression,
        args.prove_behavior,
    )
    if args.write_baseline:
        return _write_baseline(root, evidence, args.only)
    return code


def cmd_gate(args: argparse.Namespace) -> int:
    root = Path(args.root)
    require_top_level(root)
    criteria = load_criteria(root, args.base)
    branch = args.branch or current_branch(root)
    result = evaluate(root, criteria, branch=branch, ci=args.ci)
    append_gate(root, result.verdict, result.signals, _work_label(branch), _now())
    print(gate_json(result) if args.format == "json" else render_gate(result))
    return EXIT_CODES[result.verdict]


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
    # CI reruns the proofs itself; a local result is not carried over.
    key = work_key(branch)
    kind = key[0] if key and REGRESSION in criteria.config.checks else ""
    verify_code, evidence = _verify(
        root, criteria, [], branch, prove=kind == "fix", preserve=kind == "refactor"
    )
    github = os.environ.get("GITHUB_ACTIONS") == "true"
    logs = render_logs(root, evidence, github=github)
    if logs:
        print(logs)
    result = evaluate(root, criteria, branch=branch, ci=True)
    print(render_gate(result))
    if github:
        for item in gate_items(result):
            command = _annotation(item)
            if command:
                print(command)
    summary = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(render_summary(result, evidence))
    return 1 if verify_code or result.verdict != "passed" else 0


def cmd_hook(args: argparse.Namespace) -> int:
    root = Path(args.root)
    require_top_level(root)
    if args.stage == "pre-commit":
        return _pre_commit(root)
    if args.stage == "ci":
        return _ci(root)
    criteria = load_criteria(root)
    # A push goes through when nothing failed. Checks that could not run are shown, not hidden.
    branch = current_branch(root)
    result = evaluate(root, criteria, branch=branch, ci=False, pushing=True)
    append_gate(root, result.verdict, result.signals, _work_label(branch), _now())
    print(render_gate(result))
    return 0 if result.passed else 1
