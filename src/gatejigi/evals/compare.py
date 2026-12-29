"""Decide a change to instructions by running the same cases before and after it."""

import re
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from gatejigi.core.git import export_rev, export_tree
from gatejigi.core.paths import safe_dest
from gatejigi.errors import GatejigiError
from gatejigi.evals.baseline import MIN_RUNS
from gatejigi.evals.cases import EVAL_DIR
from gatejigi.evals.grade import CaseScore

_DROP = re.compile(r"^(?P<path>[^:]+)(?::(?P<first>\d+)(?:-(?P<last>\d+))?)?$")
LABELS = {
    "better": "나아짐",
    "worse": "나빠짐",
    "same": "차이 없음",
    "untested": "시험 안 됨",
    "unjudged": "판정 불가",
}


@dataclass(frozen=True)
class Difference:
    name: str
    status: str  # one of LABELS
    before: CaseScore | None
    after: CaseScore | None
    checks: tuple[tuple[str, int, int], ...] = ()  # name, passed before, passed after
    note: str = ""


def _remove(root: Path, spec: str) -> str:
    """Take a file, or some of its lines, out of the exported tree. Returns the path."""
    match = _DROP.match(spec)
    if match is None:
        raise GatejigiError(f"--drop {spec}: <경로> 또는 <경로>:<줄>[-<줄>] 형식")
    path = match["path"]
    target = safe_dest(root, path)
    if path.split("/")[0] == EVAL_DIR:
        raise GatejigiError(f"--drop {path}: {EVAL_DIR}/ 는 두 쪽이 같아야 함")
    if match["first"] is None and target.is_dir():
        shutil.rmtree(target)
        return f"{path}/"
    if not target.is_file():
        raise GatejigiError(f"--drop {path}: 파일 없음")
    if match["first"] is None:
        target.unlink()
        return path
    first, last = int(match["first"]), int(match["last"] or match["first"])
    lines = target.read_text("utf-8").splitlines(keepends=True)
    if not 1 <= first <= last <= len(lines):
        raise GatejigiError(f"--drop {spec}: 1~{len(lines)} 줄 안에서 지정")
    target.write_text("".join(lines[: first - 1] + lines[last:]), "utf-8")
    return path


def prepare(
    root: Path, folder: Path, rev: str | None, drops: Iterable[str]
) -> tuple[Path, Path, list[str]]:
    """Two copies of the plugin that differ only in what is compared, and the dropped paths.

    With drops the first copy is the present tree and the second lacks the dropped text.
    Without them the first copy is the base revision. Both use the present cases, so that
    a score difference cannot come from a changed task or grader.
    """
    before, after = folder / "before", folder / "after"
    for path in (before, after):
        path.mkdir(parents=True)
    export_tree(root, after)
    if rev is None:
        export_tree(root, before)
        return before, after, [_remove(after, spec) for spec in drops]
    export_rev(root, rev, before)
    shutil.rmtree(before / EVAL_DIR, ignore_errors=True)
    if (after / EVAL_DIR).is_dir():
        shutil.copytree(after / EVAL_DIR, before / EVAL_DIR, symlinks=True)
    return before, after, []


def compare(
    before: list[CaseScore], after: list[CaseScore], expected: list[str], margin: float
) -> list[Difference]:
    old, new = {s.name: s for s in before}, {s.name: s for s in after}
    out = []
    for name in sorted(expected):
        a, b = old.get(name), new.get(name)
        if a is None or b is None:
            out.append(Difference(name, "unjudged", a, b, note="한쪽이 실행되지 않음"))
            continue
        runs = min(len(a.run_scores), len(b.run_scores))
        passed_a, passed_b = dict(a.passed), dict(b.passed)
        checks = tuple((k, passed_a.get(k, 0), passed_b.get(k, 0)) for k in passed_a | passed_b)
        note, moved = "", b.score - a.score
        if runs < MIN_RUNS:
            status, note = "unjudged", f"실행 {runs}회: {MIN_RUNS}회 미만은 판정하지 않음"
        elif a.errors or b.errors:
            status, note = "unjudged", f"끝나지 못한 실행: 전 {a.errors}회, 후 {b.errors}회"
        elif abs(moved) > margin + 1e-9:
            status = "better" if moved > 0 else "worse"
        elif a.score == b.score and a.score in (0.0, 1.0):
            # Not evidence that the text is useless: this task leaves no room to see it.
            status = "untested"
            note = "양쪽 만점" if a.score else "양쪽 0점"
            note += ": 이 과제로는 효과를 알 수 없음"
        else:
            status = "same"
        out.append(Difference(name, status, a, b, checks, note))
    return out


def recommend(differences: list[Difference]) -> tuple[str, int]:
    """One line of advice and the exit code. A person decides."""
    found = {d.status for d in differences}
    if "unjudged" in found or not differences:
        return "미완: 판정하지 못한 케이스 있음", 2
    if found >= {"better", "worse"}:
        return "일부만 채택: 나아진 케이스와 나빠진 케이스가 함께 있음", 1
    if "worse" in found:
        return "기각", 1
    if "better" in found:
        return "채택", 0
    if "same" in found:
        return "효과 확인 안 됨: 허용 폭을 넘는 차이 없음", 0
    return "시험 안 됨: 차이가 드러날 수 있는 과제로 바꿔 다시 비교", 2


def _runs(score: CaseScore | None) -> str:
    if score is None:
        return "없음"
    spread = f"{min(score.run_scores):.2f}~{max(score.run_scores):.2f}" if score.run_scores else "-"
    return f"{score.score:.2f} ({spread}, {len(score.run_scores)}회)"


def describe(difference: Difference) -> list[str]:
    d = difference
    line = f"[{LABELS[d.status]}] {d.name} 전 {_runs(d.before)} → 후 {_runs(d.after)}"
    lines = [f"{line} — {d.note}" if d.note else line]
    moved = [c for c in d.checks if c[1] != c[2]]
    lines += [f"  {name}: 통과 {old}회 → {new}회" for name, old, new in moved]
    return lines
