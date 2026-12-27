"""`gatejigi eval`: run tagged cases through the host's eval command and judge the scores."""

import argparse
import fnmatch
import json
import shutil
import subprocess
import sys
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
from gatejigi.evals.grade import CaseScore, score_case
from gatejigi.hosts import HOSTS, eval_hosts
from gatejigi.hosts.base import EvalReport, EvalRequest

ACTIONS = ("run", "check", "compare")
RESULT_NAME = "result.json"
RESULT_SCHEMA = 1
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


def _run_host(
    root: Path, args: argparse.Namespace, tags: tuple[str, ...]
) -> tuple[EvalReport, Path]:
    name = args.host or next(iter(eval_hosts()), "")
    spec = HOSTS.get(name)
    if spec is None or spec.evals is None:
        raise GatejigiError("평가 명령을 지원하는 호스트를 --host 로 지정")
    if shutil.which(spec.executable) is None:
        raise GatejigiError(f"{spec.executable} 실행 파일 없음: 평가를 실행할 수 없음")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = safe_dest(root, f"{STATE_DIR}/evals/{stamp}")
    out_dir.mkdir(parents=True, exist_ok=True)
    request = EvalRequest(
        root=root,
        out_dir=out_dir,
        tags=tags,
        case=args.case or "",
        runs=args.runs,
        model=args.model or "",
        max_cost_usd=args.max_cost_usd,
    )
    code = execute([spec.executable, *spec.evals.argv(request)], root)
    result = out_dir / spec.evals.result_name
    if not result.is_file():
        raise GatejigiError(f"평가 명령이 결과를 남기지 않음 (종료 코드 {code})")
    try:
        data = json.loads(result.read_text("utf-8"))
    except ValueError as exc:
        raise GatejigiError(f"평가 결과가 JSON 이 아님: {result}") from exc
    return spec.evals.parse(data), out_dir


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


def cmd_eval(args: argparse.Namespace) -> int:
    if args.action == "compare":
        print("미구현: eval compare (P3 잔여)", file=sys.stderr)
        return 2
    root = Path(args.root).resolve()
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
        report, out_dir = _run_host(root, args, tags)
        host = args.host or eval_hosts()[0]
        scores = _score(root, report, cases, host, args.keep_temp)
        document = _document(report, scores, host)
        target = Path(args.out) if args.out else out_dir / RESULT_NAME
        target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(f"결과: {target} (비용 ${report.cost_usd:.2f})")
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
