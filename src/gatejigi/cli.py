import argparse
import sys
from collections.abc import Callable
from typing import NamedTuple

from gatejigi import __version__
from gatejigi.agent.commands import DEFAULT_EFFORT, DEFAULT_MAX_TURNS, EFFORTS, PROVIDERS, cmd_run
from gatejigi.checks.commands import cmd_gate, cmd_hook, cmd_verify
from gatejigi.errors import GatejigiError
from gatejigi.evals.commands import ACTIONS as EVAL_ACTIONS
from gatejigi.evals.commands import cmd_eval
from gatejigi.hosts import eval_hosts, guard_hosts, usage_hosts
from gatejigi.security.commands import cmd_guard, cmd_skill
from gatejigi.setup.commands import cmd_doctor, cmd_setup, cmd_uninstall
from gatejigi.usage.commands import GROUP_NAMES, cmd_report, cmd_usage, cmd_usage_hook
from gatejigi.worktrees import ACTIONS as WORKTREE_ACTIONS
from gatejigi.worktrees import cmd_worktrees

Handler = Callable[[argparse.Namespace], int]
GUARD_STAGE = "guard"
USAGE_STAGE = "usage"
HOOK_HOSTS = tuple(dict.fromkeys((*guard_hosts(), *usage_hosts())))


def _hook(args: argparse.Namespace) -> int:
    if args.stage == GUARD_STAGE:
        return cmd_guard(args)
    return cmd_usage_hook(args) if args.stage == USAGE_STAGE else cmd_hook(args)


class CommandSpec(NamedTuple):
    name: str
    summary: str
    phase: str | None
    handler: Handler | None


COMMANDS: dict[str, CommandSpec] = {
    spec.name: spec
    for spec in (
        CommandSpec("setup", "대상 프로젝트에 설정·스킬·hook·CI 를 적용", None, cmd_setup),
        CommandSpec("doctor", "설치 상태와 부족한 도구를 점검", None, cmd_doctor),
        CommandSpec("uninstall", "setup 이 쓴 관리 파일을 제거", None, cmd_uninstall),
        CommandSpec("hook", "git hook, CI, 호스트 hook 이 부르는 진입점", None, _hook),
        CommandSpec("update", "관리 파일을 새 버전으로 갱신", "P0.5", None),
        CommandSpec("verify", "검사를 실행하고 증거를 기록", None, cmd_verify),
        CommandSpec("gate", "증거로 통과 여부를 판정", None, cmd_gate),
        CommandSpec("run", "CLI 호스트 없이 모델 API 로 작업을 실행", None, cmd_run),
        CommandSpec("skill", "스킬 점검과 외부 스킬 기록 확인", None, cmd_skill),
        CommandSpec("eval", "평가 케이스 실행과 기준선 대비 회귀 판정", None, cmd_eval),
        CommandSpec("usage", "토큰·비용 사용량 조회", None, cmd_usage),
        CommandSpec("report", "주간 지표 보고", None, cmd_report),
        CommandSpec("worktrees", "병합된 worktree 정리", None, cmd_worktrees),
    )
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gatejigi", description="기획·검증·보안 gate 를 위한 CLI")
    parser.add_argument("--version", action="version", version=f"gatejigi {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<명령>")
    for spec in COMMANDS.values():
        label = spec.summary if spec.handler else f"{spec.summary} (준비 중)"
        p = sub.add_parser(spec.name, help=label, description=label)
        if spec.name not in ("update", "skill"):
            p.add_argument("--root", default=".", help="대상 프로젝트 경로 (기본: 현재 디렉터리)")
        if spec.name in ("setup", "uninstall"):
            p.add_argument("--yes", action="store_true", help="확인 없이 적용")
        if spec.name == "setup":
            p.add_argument("--dry-run", action="store_true", help="계획만 출력")
            p.add_argument("--check", action="store_true", help="관리 파일의 변경 여부만 확인")
            p.add_argument("--profile", help="프로필 이름 (기본: 자동 탐지)")
            p.add_argument("--host", action="append", default=[], help="스킬을 설치할 호스트")
            p.add_argument("--no-ci", action="store_true", help="CI workflow 를 추가하지 않음")
            p.add_argument("--no-hooks", action="store_true", help="git hook 을 설치하지 않음")
            p.add_argument("--no-guard", action="store_true", help="guard hook 을 설치하지 않음")
        if spec.name in ("verify", "gate"):
            p.add_argument("--base", help="비교 기준 revision (기본: 설정의 project.base)")
        if spec.name == "verify":
            p.add_argument("--only", action="append", default=[], help="이 검사만 실행")
            p.add_argument(
                "--prove-regression",
                action="store_true",
                help="회귀 증명 실행: 바뀐 테스트가 base 에서 실패하고 현재 트리에서 통과하는지",
            )
            p.add_argument(
                "--prove-behavior",
                action="store_true",
                help="동작 보존 확인: 바뀐 테스트가 변경 전 코드와 현재 트리에서 모두 통과하는지",
            )
            p.add_argument(
                "--write-baseline",
                action="store_true",
                help="스캐너가 지금 찾은 지적을 기준선 파일에 기록",
            )
        if spec.name == "run":
            p.add_argument("task", nargs="?", help="시킬 작업")
            p.add_argument("--task-file", help="작업 내용을 담은 파일 ('-' 는 표준 입력)")
            p.add_argument("--provider", choices=tuple(PROVIDERS), default="anthropic")
            p.add_argument("--model", help="모델 ID (기본: GATEJIGI_MODEL 또는 제공자 기본값)")
            p.add_argument("--effort", choices=EFFORTS, default=DEFAULT_EFFORT)
            p.add_argument(
                "--max-turns", type=int, default=DEFAULT_MAX_TURNS, help="모델 요청 횟수 상한"
            )
            p.add_argument("--max-cost-usd", type=float, help="추정 비용 상한 (달러, 기본: 없음)")
        if spec.name == "skill":
            p.add_argument(
                "action",
                choices=("vet", "hash", "check"),
                help="vet: 정적 점검, hash: 내용 해시 출력, check: 외부 스킬 기록과 대조",
            )
            p.add_argument("path", nargs="?", help="vet·hash: 스킬 경로, check: 프로젝트 경로")
        if spec.name == "worktrees":
            p.add_argument(
                "action",
                nargs="?",
                choices=WORKTREE_ACTIONS,
                default="list",
                help="list: 판정만 출력, prune-merged: PR 이 병합된 worktree 와 브랜치 삭제",
            )
        if spec.name == "eval":
            p.add_argument(
                "action",
                choices=EVAL_ACTIONS,
                help="run: 실행 후 기준선 판정, check: 저장된 결과 판정, compare: 수정 전후 비교",
            )
            p.add_argument("--tag", action="append", default=[], help="이 태그의 케이스만 실행")
            p.add_argument("--case", help="케이스 이름 glob")
            p.add_argument(
                "--changed",
                action="store_true",
                help="base 이후 바뀐 스킬·agent·hook 의 케이스만 실행, 기준선은 base 에서 읽음",
            )
            p.add_argument("--base", help="--changed 와 compare 의 비교 기준 revision")
            p.add_argument(
                "--drop",
                action="append",
                default=[],
                metavar="경로[:줄[-줄]]",
                help="compare: 현재 트리에서 이 파일이나 줄을 뺀 것과 비교",
            )
            p.add_argument("--runs", type=int, help="케이스당 실행 횟수 (기본: 케이스 설정)")
            p.add_argument("--model", help="모든 케이스에 쓸 모델")
            p.add_argument("--max-cost-usd", type=float, help="비용 상한(USD)")
            p.add_argument("--allowed-drop", type=float, help="허용 하락 폭 (기본: 기준선 파일)")
            p.add_argument("--write-baseline", action="store_true", help="결과를 기준선에 기록")
            p.add_argument("--result", help="check: 판정할 결과 파일")
            p.add_argument("--out", help="run: 채점 결과를 쓸 파일")
            p.add_argument(
                "--keep-temp", action="store_true", help="실행이 남긴 폴더를 지우지 않음"
            )
            p.add_argument("--host", choices=eval_hosts(), help="평가 명령을 실행할 호스트")
        if spec.name == "gate":
            p.add_argument("--branch", help="작업 문서를 찾을 브랜치 이름 (기본: 현재 브랜치)")
            p.add_argument("--ci", action="store_true", help="CI 기준으로 판정")
            p.add_argument("--format", choices=("text", "json"), default="text", help="출력 형식")
        if spec.name in ("usage", "report"):
            p.add_argument("--since", help="이 날짜(YYYY-MM-DD)부터 집계 (기본: 7일 전)")
        if spec.name == "usage":
            p.add_argument("--by", choices=GROUP_NAMES, default="work", help="묶는 기준")
        if spec.name == "hook":
            p.add_argument(
                "stage", choices=("pre-commit", "pre-push", "ci", GUARD_STAGE, USAGE_STAGE)
            )
            p.add_argument("--host", choices=HOOK_HOSTS, help="guard·usage 단계를 부르는 호스트")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args_in = sys.argv[1:] if argv is None else argv
    if args_in and args_in[0] in COMMANDS and COMMANDS[args_in[0]].handler is None:
        spec = COMMANDS[args_in[0]]
        print(f"미구현: {spec.name} ({spec.phase})", file=sys.stderr)
        return 2
    try:
        args = parser.parse_args(args_in)
    except SystemExit as exc:
        return int(exc.code or 0)
    if args.command is None:
        parser.print_help()
        return 2
    try:
        return COMMANDS[args.command].handler(args)
    except GatejigiError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"오류: {exc.strerror or exc}: {exc.filename or ''}".rstrip(": "), file=sys.stderr)
        return 1
