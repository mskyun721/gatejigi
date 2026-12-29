import contextlib
import os
import signal
import subprocess
import time
from pathlib import Path

from gatejigi.core.config import CheckDef
from gatejigi.core.evidence import CheckResult


def _write_log(log_path: Path, output: bytes) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_bytes(output)


def run_command(
    root: Path,
    check: CheckDef,
    log_path: Path,
    *,
    argv: tuple[str, ...] | None = None,
    cwd: Path | None = None,
) -> CheckResult:
    """Run one check without a shell. A check that could not run is blocked, never passed."""
    command = list(argv or check.argv)
    started = time.monotonic()
    status, note, output = "passed", "", b""
    try:
        # Its own process group, so a timeout can stop whatever the check started.
        proc = subprocess.Popen(  # noqa: S603
            command,
            cwd=cwd or root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except FileNotFoundError:
        proc, status, note = None, "blocked", f"실행 파일 없음: {command[0]}"
    except PermissionError:
        proc, status, note = None, "blocked", f"실행 권한 없음: {command[0]}"
    if proc is not None:
        try:
            output, _ = proc.communicate(timeout=check.timeout_sec)
            if proc.returncode != 0:
                status, note = "failed", f"종료 코드 {proc.returncode}"
        except subprocess.TimeoutExpired:
            status, note = "blocked", f"시간 초과: {check.timeout_sec}초"
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            output, _ = proc.communicate()
        output = output or b""
    duration_ms = int((time.monotonic() - started) * 1000)
    log = None
    if status != "passed":
        _write_log(log_path, output)
        resolved_root = root.resolve()
        resolved_log = log_path.resolve()
        log = (
            resolved_log.relative_to(resolved_root).as_posix()
            if resolved_log.is_relative_to(resolved_root)
            else str(log_path)
        )
    return CheckResult(check.id, status, check.command_hash, duration_ms, {}, log, note)
