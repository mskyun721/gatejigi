import argparse
import sys
from pathlib import Path

from gatejigi import __version__
from gatejigi.errors import GatejigiError
from gatejigi.hosts import resolve_hosts
from gatejigi.setup.apply import apply_plan, check, uninstall
from gatejigi.setup.detect import detect
from gatejigi.setup.doctor import render_findings, run_doctor
from gatejigi.setup.lock import LOCK_NAME, Lock, read_lock, write_lock
from gatejigi.setup.permissions import read_permissions, render_suggestions
from gatejigi.setup.plan import build_plan, has_changes, render_plan
from gatejigi.setup.update import apply_update, plan_update, render_update


def confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise GatejigiError("확인이 필요함: --yes 를 지정")
    return input(f"{question} [y/N] ").strip() in ("y", "Y")


def cmd_setup(args: argparse.Namespace) -> int:
    root = Path(args.root)
    det = detect(root, profile=args.profile)
    lock = read_lock(root)

    if args.check:
        if lock is None:
            raise GatejigiError(f"{LOCK_NAME} 없음: 설치된 적이 없음")
        drifted = check(root, lock)
        for dest in drifted:
            print(f"불일치: {dest}")
        if not drifted:
            print("관리 파일 일치")
        return 1 if drifted else 0

    hosts = resolve_hosts(args.host, det.hosts)
    actions = build_plan(
        det, hosts=hosts, no_ci=args.no_ci, no_hooks=args.no_hooks, no_guard=args.no_guard
    )
    print(f"프로필: {det.profile}")
    print(render_plan(actions))
    suggestions = render_suggestions(read_permissions(root, hosts))
    if suggestions:
        print(suggestions)
    if lock and lock.gatejigi_version != __version__:
        print(
            f"관리 파일은 {lock.gatejigi_version} 의 것: gatejigi update 로 {__version__} 에 맞춤"
        )
    if args.dry_run:
        return 0
    changing = has_changes(actions)
    if changing and not confirm("적용할까요?", args.yes):
        print("취소함")
        return 0

    new_lock = Lock(
        # Moving an installation to another version is what update does.
        gatejigi_version=lock.gatejigi_version if lock else __version__,
        files=dict(lock.files) if lock else {},
        gitignore_lines=list(lock.gitignore_lines) if lock else [],
    )
    try:
        apply_plan(root, actions, new_lock)
    except OSError as exc:
        # Record what did land so that uninstall can still undo it.
        write_lock(root, new_lock)
        detail = f"{exc.strerror or exc}: {exc.filename or ''}".rstrip(": ")
        raise GatejigiError(f"쓰기 실패 ({detail}). 적용된 부분은 {LOCK_NAME} 에 기록됨") from exc
    write_lock(root, new_lock)
    if not changing:
        print("변경 없음")
        return 0
    for action in actions:
        if action.status == "conflict":
            print(f"건드리지 않음: {action.dest} ({action.reason})")
    print("적용 완료")
    print(render_findings(run_doctor(root)))
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    root = Path(args.root)
    lock = read_lock(root)
    if lock is None:
        raise GatejigiError(f"{LOCK_NAME} 없음: gatejigi setup 을 먼저 실행")
    plan = plan_update(root, lock)
    print(render_update(plan))
    if args.dry_run:
        return 0
    if not plan.writes and plan.lock == lock:
        print("변경 없음")
        return 0
    if not confirm("적용할까요?", args.yes):
        print("취소함")
        return 0
    apply_update(root, plan, lock)
    print("적용 완료")
    print(render_findings(run_doctor(root)))
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    root = Path(args.root)
    lock = read_lock(root)
    if lock is None:
        raise GatejigiError(f"{LOCK_NAME} 없음: 설치된 적이 없음")
    if not confirm("관리 파일을 제거할까요?", args.yes):
        print("취소함")
        return 0
    result = uninstall(root, lock)
    for dest in result.removed:
        print(f"제거: {dest}")
    for dest in result.kept_modified:
        print(f"남김 (설치 후 수정됨): {dest}")
    for dest in result.missing:
        print(f"이미 없음: {dest}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    findings = run_doctor(Path(args.root))
    print(render_findings(findings))
    return 1 if any(f.level == "error" for f in findings) else 0
