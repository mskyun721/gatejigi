"""Compare case scores with the recorded baseline."""

import json
from dataclasses import dataclass
from pathlib import Path

from gatejigi.errors import GatejigiError
from gatejigi.evals.grade import CaseScore

BASELINE_PATH = "evals/baseline.json"
SCHEMA = 1
DEFAULT_ALLOWED_DROP = 0.15
MIN_RUNS = 3  # fewer runs than this decide nothing


@dataclass(frozen=True)
class Baseline:
    allowed_drop: float
    cases: dict[str, dict]


@dataclass(frozen=True)
class Verdict:
    name: str
    status: str  # passed | regressed | unjudged
    score: float
    runs: int
    base: float | None = None
    note: str = ""


def parse_baseline(text: str | None) -> Baseline:
    if text is None:
        return Baseline(DEFAULT_ALLOWED_DROP, {})
    try:
        raw = json.loads(text)
        drop = float(raw.get("allowed_drop", DEFAULT_ALLOWED_DROP))
        cases = {str(k): dict(v) for k, v in (raw.get("cases") or {}).items()}
        for entry in cases.values():
            entry["score"] = float(entry["score"])
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise GatejigiError(f"{BASELINE_PATH}: 형식 오류 ({type(exc).__name__}: {exc})") from exc
    if raw.get("schema") != SCHEMA or not 0 <= drop <= 1:
        raise GatejigiError(f"{BASELINE_PATH}: schema 는 {SCHEMA}, allowed_drop 은 0~1")
    return Baseline(drop, cases)


def judge(
    scores: list[CaseScore], baseline: Baseline, expected: list[str], model: str = ""
) -> list[Verdict]:
    """One verdict per expected case. A case the host never ran is unjudged, not passed."""
    by_name = {s.name: s for s in scores}
    verdicts = []
    for name in sorted(set(expected) | set(by_name)):
        got, entry = by_name.get(name), baseline.cases.get(name)
        if got is None:
            verdicts.append(Verdict(name, "unjudged", 0.0, 0, note="실행되지 않음"))
            continue
        runs = len(got.run_scores)
        base = entry["score"] if entry else None
        if entry is None:
            status, note = "unjudged", "기준선 없음"
        elif runs < MIN_RUNS:
            status, note = "unjudged", f"실행 {runs}회: {MIN_RUNS}회 미만은 판정하지 않음"
        elif got.errors == runs:
            status, note = "unjudged", "끝난 실행이 없어 판정하지 않음"
        elif got.score < base - baseline.allowed_drop:
            status, note = "regressed", f"허용 하락 {baseline.allowed_drop:g} 초과"
        else:
            status, note = "passed", ""
            if got.score > base + baseline.allowed_drop:
                note = "기준선보다 높음: 기준선 갱신 검토"
        if entry and model and entry.get("model") and entry["model"] != model:
            note = f"{note}; 기준선 모델 {entry['model']} 과 다름".lstrip("; ")
        if got.failed:
            note = f"{note}; 실패 항목 {', '.join(got.failed)}".lstrip("; ")
        if got.errors:
            note = f"{note}; 끝나지 못한 실행 {got.errors}회".lstrip("; ")
        verdicts.append(Verdict(name, status, got.score, runs, base, note))
    return verdicts


def exit_code(verdicts: list[Verdict]) -> int:
    if any(v.status == "regressed" for v in verdicts):
        return 1
    return 2 if any(v.status == "unjudged" for v in verdicts) else 0


def update_baseline(
    path: Path, scores: list[CaseScore], model: str, host: str, host_version: str
) -> list[str]:
    """Record measured cases, keeping the others. Returns the names written."""
    short = [s.name for s in scores if len(s.run_scores) < MIN_RUNS or s.errors]
    if short:
        raise GatejigiError(
            f"기준선으로 기록하지 않음: {MIN_RUNS}회 미만이거나 끝나지 못한 실행이 있는 케이스 "
            + ", ".join(short)
        )
    current = parse_baseline(path.read_text("utf-8") if path.is_file() else None)
    cases = dict(current.cases)
    for s in scores:
        cases[s.name] = {
            "score": s.score,
            "runs": len(s.run_scores),
            "model": model or "default",
            "host": host,
            "host_version": host_version,
        }
    document = {
        "schema": SCHEMA,
        "allowed_drop": current.allowed_drop,
        "cases": dict(sorted(cases.items())),
    }
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return [s.name for s in scores]
