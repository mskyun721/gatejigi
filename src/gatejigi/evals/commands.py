"""`gatejigi eval`: run tagged cases through the host's eval command and judge the scores."""

import argparse
import fnmatch
import json
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from gatejigi.core.config import DEFAULT_BASE, read_worktree_config
from gatejigi.core.git import STATE_DIR, changed_paths, merge_base, show_file
from gatejigi.core.paths import safe_dest
from gatejigi.errors import GatejigiError
from gatejigi.evals.baseline import (
    BASELINE_PATH,
    Verdict,
    exit_code,
    judge,
    parse_baseline,
    update_baseline,
)
from gatejigi.evals.cases import Case, load_cases, select, tags_for
from gatejigi.evals.compare import Difference, compare, describe, prepare, recommend
from gatejigi.evals.grade import CaseScore, score_case
from gatejigi.hosts import HOSTS, eval_hosts
from gatejigi.hosts.base import EvalReport, EvalRequest

ACTIONS = ("run", "check", "compare")
RESULT_NAME = "result.json"
RESULT_SCHEMA = 1
ERROR_CHARS = 500
_LABELS = {"passed": "통과", "regressed": "하락", "unjudged": "판정 불가"}


def execute(argv: list[str], cwd: Path) -> int:
    """Run the host command with the caller's terminal. Tests replace this."""
    try:
        return subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, check=False).returncode  # noqa: S603
    except OSError as exc:
        raise GatejigiError(f"{argv[0]} 를 실행할 수 없음: {exc.strerror or exc}") from exc


def _worktree_baseline(root: Path) -> str | None:
    path = root / BASELINE_PATH
    return path.read_text("utf-8") if path.is_file() else None


def _changed(root: Path, base_name: str | None) -> tuple[tuple[str, ...], str | None, list[str]]:
    """Tags asked for by the change, and the baseline of the revision it is judged against."""
    config = read_worktree_config(root)
    name = base_name or (config[0].base if config else DEFAULT_BASE)
    since = merge_base(root, name)
    if since is None:
        raise GatejigiError(f"base {name} 를 찾을 수 없음")
    notes = []
    current, based = _worktree_baseline(root), show_file(root, since, BASELINE_PATH)
    if based is None:
        based = current
        notes.append(f"base 에 {BASELINE_PATH} 없음: 현재 파일로 판정")
    elif based != current:
        notes.append(f"사람 확인 필요: {BASELINE_PATH} 변경. base 의 기준선으로 판정")
    return tags_for(changed_paths(root, since)), based, notes


def _out_dir(root: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = safe_dest(root, f"{STATE_DIR}/evals/{stamp}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _run_host(
    root: Path,
    args: argparse.Namespace,
    tags: tuple[str, ...],
    out_dir: Path,
    max_cost_usd: float | None,
) -> EvalReport:
    name = args.host or next(iter(eval_hosts()), "")
    spec = HOSTS.get(name)
    if spec is None or spec.evals is None:
        raise GatejigiError("평가 명령을 지원하는 호스트를 --host 로 지정")
    if shutil.which(spec.executable) is None:
        raise GatejigiError(f"{spec.executable} 실행 파일 없음: 평가를 실행할 수 없음")
    request = EvalRequest(
        root=root,
        out_dir=out_dir,
        tags=tags,
        case=args.case or "",
        runs=args.runs,
        model=args.model or "",
        max_cost_usd=max_cost_usd,
    )
    code = execute([spec.executable, *spec.evals.argv(request)], root)
    result = out_dir / spec.evals.result_name
    if not result.is_file():
        raise GatejigiError(f"평가 명령이 결과를 남기지 않음 (종료 코드 {code})")
    try:
        data = json.loads(result.read_text("utf-8"))
    except ValueError as exc:
        raise GatejigiError(f"평가 결과가 JSON 이 아님: {result}") from exc
    return spec.evals.parse(data)


def _score(
    root: Path, report: EvalReport, cases: dict[str, Case], host: str, keep: bool
) -> list[CaseScore]:
    codec = HOSTS[host].evals
    scores = []
    for result in report.cases:
        scores.append(score_case(root, cases.get(result.name), result, codec))
        if not keep:
            for run in result.runs:
                codec.discard(run.trace)
    return scores


def _unfinished(report: EvalReport) -> list[str]:
    """Why runs did not finish, one line per reason. The text is the host's: kept on one line."""
    reasons = Counter(
        " ".join("".join(c if c.isprintable() else " " for c in run.error).split())[:ERROR_CHARS]
        for case in report.cases
        for run in case.runs
        if run.error
    )
    return [f"끝나지 못한 이유 ({n}회): {reason}" for reason, n in reasons.most_common()]


def _document(report: EvalReport, scores: list[CaseScore], host: str) -> dict:
    return {
        "schema": RESULT_SCHEMA,
        "host": host,
        "host_version": report.host_version,
        "model": report.model,
        "cost_usd": report.cost_usd,
        "partial": report.partial,
        "cases": {s.name: {k: v for k, v in asdict(s).items() if k != "name"} for s in scores},
    }


def _load_document(path: Path) -> tuple[list[CaseScore], dict]:
    try:
        raw = json.loads(path.read_text("utf-8"))
        scores = [
            CaseScore(
                name,
                float(c["score"]),
                tuple(float(x) for x in c["run_scores"]),
                tuple(c.get("failed", ())),
                int(c.get("errors", 0)),
            )
            for name, c in raw["cases"].items()
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise GatejigiError(f"{path}: 결과 파일을 읽을 수 없음 ({type(exc).__name__})") from exc
    return scores, raw


def _line(v: Verdict) -> str:
    base = "없음" if v.base is None else f"{v.base:.2f}"
    text = f"[{_LABELS[v.status]}] {v.name} {v.score:.2f} (기준 {base}, {v.runs}회)"
    return f"{text} — {v.note}" if v.note else text


def _side(d: CaseScore | None) -> dict | None:
    return None if d is None else {k: v for k, v in asdict(d).items() if k != "name"}


def _compare_document(differences: list[Difference], reports: list[EvalReport], what: str) -> dict:
    return {
        "schema": RESULT_SCHEMA,
        "compared": what,
        "model": reports[0].model,
        "host_version": reports[0].host_version,
        "cost_usd": sum(r.cost_usd for r in reports),
        "partial": "; ".join(r.partial for r in reports if r.partial),
        "cases": {
            d.name: {"status": d.status, "before": _side(d.before), "after": _side(d.after)}
            for d in differences
        },
    }


def _compare(root: Path, args: argparse.Namespace) -> int:
    if args.drop and args.base:
        raise GatejigiError("--drop 은 현재 트리끼리 비교함: --base 와 함께 쓸 수 없음")
    config = read_worktree_config(root)
    name = args.base or (config[0].base if config else DEFAULT_BASE)
    since = None if args.drop else merge_base(root, name)
    if since is None and not args.drop:
        raise GatejigiError(f"base {name} 를 찾을 수 없음")
    margin = args.allowed_drop
    if margin is None:
        margin = parse_baseline(_worktree_baseline(root)).allowed_drop
    with tempfile.TemporaryDirectory() as tmp:
        before, after, dropped = prepare(root, Path(tmp), since, args.drop)
        changed = dropped if args.drop else changed_paths(root, since)
        # A dropped folder is named with a trailing slash; any file in it selects its tag.
        about = tags_for([f"{p}x" if p.endswith("/") else p for p in changed])
        cases = load_cases(after)
        tags = tuple(args.tag) or (() if args.case else about)
        if not tags and not args.case:
            raise GatejigiError("비교할 스킬·agent·hook 변경 없음: --tag 또는 --case 로 지정")
        selected = select(cases, tags)
        if args.case:
            selected = [c for c in selected if fnmatch.fnmatchcase(c.name, args.case)]
        if not selected:
            raise GatejigiError("조건에 맞는 케이스 없음")
        out_dir, host = _out_dir(root), args.host or next(iter(eval_hosts()), "")
        reports, scores, left = [], [], args.max_cost_usd
        for side, plugin in (("before", before), ("after", after)):
            if left is not None and left <= 0:
                raise GatejigiError("비용 상한에 닿아 비교를 끝내지 못함")
            folder = out_dir / side
            folder.mkdir(exist_ok=True)
            report = _run_host(plugin, args, tags, folder, left)
            reports.append(report)
            scores.append(_score(after, report, cases, host, args.keep_temp))
            left = None if left is None else left - report.cost_usd
    what = f"{', '.join(args.drop)} 제거" if args.drop else f"{name} 대 현재"
    differences = compare(scores[0], scores[1], [c.name for c in selected], margin)
    document = _compare_document(differences, reports, what)
    target = Path(args.out) if args.out else out_dir / RESULT_NAME
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"비교: {what} (허용 폭 {margin:g})")
    print(f"결과: {target} (비용 ${document['cost_usd']:.2f})")
    for side, report in zip(("전", "후"), reports, strict=True):
        for line in _unfinished(report):
            print(f"{side}: {line}")
    for difference in differences:
        print("\n".join(describe(difference)))
    if about and all(set(c.tags) & set(about) for c in selected):
        print("음성 대조 없음: 이 변경과 무관한 케이스도 --tag 로 함께 실행하는 것을 권장")
    if any(p.startswith("src/") for p in changed):
        print("src/ 변경은 비교되지 않음: 두 쪽 모두 PATH 의 gatejigi 를 사용")
    advice, code = recommend(differences)
    if document["partial"]:
        print(f"실행이 중간에 멈춤: {document['partial']}")
        advice, code = "미완: 끝나지 않은 실행 있음", 2
    print(f"권고: {advice}")
    return code


def cmd_eval(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if args.action == "compare":
        return _compare(root, args)
    baseline_text = _worktree_baseline(root)
    notes: list[str] = []
    if args.action == "check":
        if not args.result:
            raise GatejigiError("결과 파일 필요: gatejigi eval check --result <파일>")
        scores, raw = _load_document(Path(args.result))
        expected, model, partial = [s.name for s in scores], str(raw.get("model", "")), ""
        partial = str(raw.get("partial", ""))
    else:
        cases = load_cases(root)
        tags = tuple(args.tag)
        if args.changed:
            tags, baseline_text, notes = _changed(root, args.base)
            if not tags:
                print("평가 대상 변경 없음 (skills/, agents/, hooks/)")
                return 0
        selected = select(cases, tags)
        if args.case:
            selected = [c for c in selected if fnmatch.fnmatchcase(c.name, args.case)]
        for tag in tags:
            if not any(tag in c.tags for c in cases.values()):
                notes.append(f"태그 {tag} 에 연결된 케이스 없음")
        if not selected:
            for note in notes:
                print(note)
            if args.changed:
                print("실행할 케이스 없음")
                return 0
            raise GatejigiError("조건에 맞는 케이스 없음")
        out_dir = _out_dir(root)
        report = _run_host(root, args, tags, out_dir, args.max_cost_usd)
        host = args.host or eval_hosts()[0]
        scores = _score(root, report, cases, host, args.keep_temp)
        document = _document(report, scores, host)
        target = Path(args.out) if args.out else out_dir / RESULT_NAME
        target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(f"결과: {target} (비용 ${report.cost_usd:.2f})")
        for line in _unfinished(report):
            print(line)
        expected, model, partial = [c.name for c in selected], report.model, report.partial
        if args.write_baseline:
            if partial:
                raise GatejigiError(f"기준선으로 기록하지 않음: 실행이 중간에 멈춤 ({partial})")
            written = update_baseline(
                root / BASELINE_PATH, scores, model, host, report.host_version
            )
            print(f"{BASELINE_PATH}: {len(written)}개 케이스 기록. diff 를 확인한 뒤 별도 커밋")
            return 0
    baseline = parse_baseline(baseline_text)
    if args.allowed_drop is not None:
        baseline = type(baseline)(args.allowed_drop, baseline.cases)
    verdicts = judge(scores, baseline, expected, model)
    for verdict in verdicts:
        print(_line(verdict))
    for note in notes:
        print(note)
    code = exit_code(verdicts)
    if partial:
        print(f"실행이 중간에 멈춤: {partial}")
        code = code or 2
    summary = {0: "통과", 1: "실패: 기준선보다 하락", 2: "미완: 판정하지 못한 케이스 있음"}
    print(f"평가 판정: {summary[code]}")
    return code
