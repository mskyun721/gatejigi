"""Quality figures over the run history: what happened, not which tool or model is better."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median

from gatejigi.core.config import BEHAVIOR
from gatejigi.core.evidence import RUNS_NAME
from gatejigi.core.git import git
from gatejigi.core.history import read_history
from gatejigi.core.workdoc import WORK_TYPES, parse_workdoc
from gatejigi.errors import GatejigiError
from gatejigi.usage.log import Row
from gatejigi.usage.summary import total_by

FEW = 5  # below this many works a rate says little
UNMEASURED = (
    "차단 규칙의 수와 추가된 규칙, 억제 주석 수: 규칙의 위치가 프로젝트마다 다름",
    "교훈 반영 경로: 교훈을 기록하는 절차가 아직 없음",
)
_COMMIT_TIME = re.compile(r"^@(\S+)$")


@dataclass(frozen=True)
class Run:
    at: datetime
    work: str
    gate: str  # verdict of a gate run, empty for a verify run
    partial: bool
    checks: dict[str, str]
    rules: dict[str, int]
    signals: int


def load_runs(root: Path) -> tuple[list[Run], int]:
    """Verify and gate runs that belong to a work, oldest first, and the count of broken lines."""
    runs, broken = [], 0
    for text in read_history(root, RUNS_NAME):
        try:
            raw = json.loads(text)
            at = datetime.fromisoformat(raw["at"])
            if at.tzinfo is None:
                raise ValueError("time without a zone")
            if raw.get("work"):
                runs.append(
                    Run(
                        at=at,
                        work=str(raw["work"]),
                        gate=str(raw.get("gate", "")),
                        partial=bool(raw.get("partial")),
                        # An unproven behavior asks for a person; it is not a failed check.
                        checks={
                            str(k): str(v)
                            for k, v in raw.get("checks", {}).items()
                            if k != BEHAVIOR
                        },
                        rules={str(k): int(v) for k, v in raw.get("rules", {}).items()},
                        signals=int(raw.get("signals", 0)),
                    )
                )
        except (ValueError, KeyError, TypeError, AttributeError):
            broken += 1
    return sorted(runs, key=lambda run: run.at), broken


def _escaped(root: Path, since: datetime) -> list[str]:
    """Fix works that name the earlier work their defect slipped through."""
    out = git(
        root, "log", "--diff-filter=A", "--format=@%cI", "--name-only", "--", "docs/work/fix",
        check=False,
    )  # fmt: skip
    added: dict[str, datetime] = {}
    at = None
    for line in out.splitlines():
        match = _COMMIT_TIME.match(line)
        if match:
            at = datetime.fromisoformat(match[1])
        elif line and at:
            added[line] = at
    found = []
    for path in sorted((root / "docs/work/fix").glob("*/WORK.md")):
        name = path.relative_to(root).as_posix()
        if name in added and added[name] < since:
            continue
        try:
            origin = parse_workdoc(path.read_text(encoding="utf-8")).escaped_from
        except (GatejigiError, OSError, UnicodeDecodeError):
            continue
        if origin:
            found.append(f"fix/{path.parent.name} ← {origin}")
    return found


def _counts(items: dict[str, int]) -> str:
    ordered = sorted(items.items(), key=lambda item: (-item[1], item[0]))
    return ", ".join(f"{name} {count}" for name, count in ordered[:10]) or "없음"


def _add(into: dict[str, int], name: str, count: int = 1) -> None:
    into[name] = into.get(name, 0) + count


def build_report(
    root: Path, runs: list[Run], rows: list[Row], since: datetime, prices: dict[str, dict]
) -> list[str]:
    first: dict[str, Run] = {}
    for run in runs:
        # A check whose tool is missing says nothing about the work: wait for a run that has it.
        ran = not {"blocked", "not_run"} & set(run.checks.values())
        if not run.gate and not run.partial and ran:
            first.setdefault(run.work, run)
    started = [run for run in first.values() if run.at >= since]
    clean = [run for run in started if all(s == "passed" for s in run.checks.values())]

    failed_checks: dict[str, int] = {}
    rules: dict[str, int] = {}
    retries: dict[str, int] = {}
    signals: dict[str, int] = {}
    after_failure: set[str] = set()
    gated = set()
    for run in runs:
        recent = run.at >= since
        if not run.gate:
            if recent:
                for name in (n for n, status in run.checks.items() if status == "failed"):
                    _add(failed_checks, name)
                for name, count in run.rules.items():
                    _add(rules, name, count)
            continue
        if recent:
            gated.add(run.work)
            if run.work in after_failure:
                _add(retries, run.work)
            # The same signals show again on every run of a work: keep the most seen at once.
            if run.signals:
                signals[run.work] = max(signals.get(run.work, 0), run.signals)
        if run.gate == "failed":
            after_failure.add(run.work)
        else:
            after_failure.discard(run.work)

    lines = []
    if started:
        few = ", 표본 적음" if len(started) < FEW else ""
        rate = len(clean) / len(started)
        lines.append(f"첫 시도 통과율: {rate:.0%} (작업 {len(started)}개 중 {len(clean)}개{few})")
    else:
        lines.append("첫 시도 통과율: 기록 없음")
    if gated:
        lines.append(
            f"gate 실패 후 재실행 (gate 를 실행한 작업 {len(gated)}개): {_counts(retries)}"
        )
        lines.append(f"약화 신호: {_counts(signals)}")
    else:
        lines.append("gate 실패 후 재실행, 약화 신호: gate 실행 기록 없음")
    lines.append(f"검사별 실패 횟수: {_counts(failed_checks)}")
    lines.append(f"규칙별 지적 수: {_counts(rules)}")
    escaped = _escaped(root, since)
    lines.append(f"놓친 결함: {len(escaped)}건" + (f" ({', '.join(escaped)})" if escaped else ""))

    works = total_by([r for r in rows if r.work and r.at >= since and not r.note], "work", prices)
    if not works:
        lines.append("작업당 토큰: 기록 없음")
    for kind in WORK_TYPES:
        mine = [total for name, total in works.items() if name.startswith(f"{kind}/")]
        if mine:
            lines.append(
                f"작업당 토큰 중앙값 ({kind}, {len(mine)}개): "
                f"전체 {median(t.all_tokens for t in mine):,.0f}, "
                f"출력 {median(t.tokens.get('output', 0) for t in mine):,.0f}"
            )
    lines.append("측정하지 않음:")
    lines += [f"  - {text}" for text in UNMEASURED]
    return lines
