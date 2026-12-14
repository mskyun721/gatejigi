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
) -> CheckResult:
    """Run one check without a shell. A check that could not run is blocked, never passed."""
    command = list(argv or check.argv)
    started = time.monotonic()
    status, note, output = "passed", "", b""
    try:
        done = subprocess.run(  # noqa: S603
            command,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=check.timeout_sec,
            check=False,
        )
        output = done.stdout or b""
        if done.returncode != 0:
            status, note = "failed", f"종료 코드 {done.returncode}"
    except FileNotFoundError:
        status, note = "blocked", f"실행 파일 없음: {command[0]}"
    except PermissionError:
        status, note = "blocked", f"실행 권한 없음: {command[0]}"
    except subprocess.TimeoutExpired as exc:
        status, note = "blocked", f"시간 초과: {check.timeout_sec}초"
        output = exc.stdout or b""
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
