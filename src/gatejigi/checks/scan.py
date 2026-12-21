"""Turn a scanner run into a check result: new findings decide, the exit code does not."""

from dataclasses import replace
from pathlib import Path

from gatejigi.checks.sarif import MAX_BYTES, parse_sarif
from gatejigi.core.baseline import Baseline
from gatejigi.core.config import SEVERITIES, CheckDef, scan_hash
from gatejigi.core.evidence import CheckResult, Finding

MAX_SHOWN = 3


def _blocks(finding: Finding, check: CheckDef) -> bool:
    if finding.state != "new" or finding.severity not in SEVERITIES:
        return finding.state == "new"  # an unknown severity is not a reason to let it through
    return SEVERITIES.index(finding.severity) >= SEVERITIES.index(check.fail_on)


def _where(finding: Finding) -> str:
    place = f"{finding.path}:{finding.line}" if finding.line else finding.path
    return f"{finding.rule} {place}".strip()


def _write_log(root: Path, log_path: Path, findings: list[Finding]) -> str:
    lines = [f"{f.severity}\t{f.state}\t{_where(f)}\t{f.fingerprint}" for f in findings]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return log_path.resolve().relative_to(root.resolve()).as_posix()


def judge_scan(
    root: Path,
    check: CheckDef,
    ran: CheckResult,
    sarif_path: Path,
    tree_dir: Path | None,
    baseline: Baseline,
    log_path: Path,
) -> CheckResult:
    """A scanner that left no readable result is blocked, never passed."""
    ran = replace(ran, command_hash=scan_hash(check, baseline.digest(check.id)))
    if ran.status == "blocked":
        return ran
    exit_note = f" ({ran.note})" if ran.note else ""
    if not sarif_path.is_file():
        return replace(ran, status="blocked", note=f"SARIF 결과 없음{exit_note}")
    try:
        if sarif_path.stat().st_size > MAX_BYTES:
            raise ValueError("too large")
        scan = parse_sarif(sarif_path.read_text(encoding="utf-8"), root, tree_dir)
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return replace(ran, status="blocked", note=f"SARIF 2.1.0 으로 읽을 수 없음{exit_note}")
    if not scan.succeeded:
        return replace(ran, status="blocked", note=f"스캐너가 실행 실패를 보고함{exit_note}")

    findings = [replace(f, state=baseline.state(check.id, f.fingerprint)) for f in scan.findings]
    blocking = [f for f in findings if _blocks(f, check)]
    accepted = [f for f in findings if f.state == "accepted"]
    summary = {
        "findings": len(findings),
        "new": sum(f.state == "new" for f in findings),
        "known": sum(f.state == "known" for f in findings),
        "accepted": len(accepted),
        "blocking": len(blocking),
        "suppressed": scan.suppressed,
    }
    note, log = "", None
    if blocking:
        more = f" 외 {len(blocking) - MAX_SHOWN}건" if len(blocking) > MAX_SHOWN else ""
        shown = "; ".join(_where(f) for f in blocking[:MAX_SHOWN])
        note = f"새 지적 {len(blocking)}건({check.fail_on} 이상): {shown}{more}"
    elif accepted:
        note = f"기준선에 새로 넣은 지적 {len(accepted)}건"
    unsettled = [f for f in findings if f.state != "known"]
    if unsettled:
        log = _write_log(root, log_path, unsettled)
    return replace(
        ran,
        status="failed" if blocking else "passed",
        summary=summary,
        note=note,
        log=log,
        findings=tuple(findings),
    )
