"""The built-in skills check: vet changed skill files and compare vendored ones with their lock."""

import time
from datetime import date
from pathlib import Path

from gatejigi.core.config import Criteria
from gatejigi.core.evidence import CheckResult
from gatejigi.core.git import changed_paths
from gatejigi.core.paths import matching
from gatejigi.security.skills_lock import check_lock
from gatejigi.security.vet import drop_allowed, render_report, vet_files

SKILLS = "skills"
SKILLS_HASH = "builtin:skills:1"
MAX_SHOWN = 3


def _brief(items: list[str]) -> str:
    more = f" 외 {len(items) - MAX_SHOWN}건" if len(items) > MAX_SHOWN else ""
    return "; ".join(items[:MAX_SHOWN]) + more


def run_skills(
    root: Path,
    criteria: Criteria,
    since: str | None,
    tree: str,
    log_path: Path,
    today: date | None = None,
) -> CheckResult:
    started = time.monotonic()
    paths = matching(criteria.config.vet_paths, changed_paths(root, since, tree))
    report = vet_files(root, paths)
    findings = drop_allowed(report, criteria.config.vet_allow, today or date.today())
    high = [f for f in findings if f.severity == "high"]
    review = [f for f in findings if f.severity == "review"]
    lock = check_lock(root)

    status = "failed" if high or lock else "passed"
    if status == "failed":
        note = _brief([*lock, *(f"{f.rule} {f.path}:{f.line} {f.message}" for f in high)])
    elif review:
        note = f"사람 확인 {len(review)}건: " + _brief(
            [f"{f.rule} {f.path}:{f.line}" for f in review]
        )
    else:
        note = ""
    log = None
    if findings or lock:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        text = "\n".join([*lock, render_report(report, findings)])
        log_path.write_text(text + "\n", encoding="utf-8")
        log = log_path.resolve().relative_to(root.resolve()).as_posix()
    summary = {"files": report.files, "high": len(high), "review": len(review), "lock": len(lock)}
    duration_ms = int((time.monotonic() - started) * 1000)
    return CheckResult(SKILLS, status, SKILLS_HASH, duration_ms, summary, log, note)
