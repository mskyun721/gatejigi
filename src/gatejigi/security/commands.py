import argparse
import contextlib
import dataclasses
import json
import sys
from pathlib import Path

from gatejigi.checks.commands import render_gate
from gatejigi.core.config import CONFIG_NAME, load_criteria
from gatejigi.core.gate import evaluate
from gatejigi.core.git import current_branch, git
from gatejigi.errors import GatejigiError
from gatejigi.hosts import HOSTS
from gatejigi.hosts.base import GuardRequest
from gatejigi.security.guard import (
    Finding,
    check_command,
    check_glob,
    check_path,
    load_rules,
)
from gatejigi.security.skills_lock import LOCK_PATH, check_lock
from gatejigi.security.vet import content_hash, render_report, vet_path
from gatejigi.usage import guard_log

PREFIX = "gatejigi guard"


def _project_root(cwd: Path) -> tuple[Path, tuple[Path, ...]]:
    """The repository top and its real git hooks directory (a worktree keeps hooks elsewhere)."""
    try:
        top = git(cwd, "rev-parse", "--show-toplevel", check=False)
        hooks = git(cwd, "rev-parse", "--git-path", "hooks", check=False) if top else ""
    except GatejigiError:
        return cwd, ()
    if not top:
        return cwd, ()
    folder = (cwd / hooks).resolve() if hooks else None
    if folder is None or (folder.exists() and not folder.is_dir()):  # hooks off: /dev/null
        return Path(top), ()
    return Path(top), (folder,)


def _gate(root: Path) -> tuple[str, str]:
    """Run the push gate. A project that never set gatejigi up is only asked about."""
    if not (root / CONFIG_NAME).is_file():
        return "ask", f"{CONFIG_NAME} 없음: gate 없이 진행"
    try:
        criteria = load_criteria(root)
        result = evaluate(root, criteria, branch=current_branch(root), ci=False, pushing=True)
    except GatejigiError as exc:
        return "deny", f"gate 를 실행하지 못함: {exc}"
    text = render_gate(result)
    if not result.passed:
        return "deny", f"{text}\ngatejigi verify 로 증거를 만든 뒤 다시 시도"
    return "ask", text


def decide(request: GuardRequest, fallback_cwd: Path) -> tuple[str, str] | None:
    """('deny' | 'ask', reason), or None to leave the call to the host's own permission flow."""
    if request.kind == "other":
        return None
    cwd = Path(request.cwd) if request.cwd else fallback_cwd
    root, hook_dirs = _project_root(cwd)
    rules = dataclasses.replace(load_rules(root), protected_dirs=hook_dirs)
    if request.kind == "command":
        findings = check_command(rules, root, cwd, request.command)
    else:
        findings = check_path(rules, root, cwd, request.path, write=request.kind == "write")
        findings += check_glob(rules, request.glob)
    verdict = _verdict(findings, root)
    if findings:
        with contextlib.suppress(Exception):  # the decision stands whether or not it is recorded
            decision = verdict[0] if verdict else guard_log.OBSERVE
            guard_log.record(root, request, decision, {f.rule: f.action for f in findings})
    return verdict


def _verdict(findings: list[Finding], root: Path) -> tuple[str, str] | None:
    denied = [f.reason for f in findings if f.action == "deny"]
    if denied:
        return "deny", f"{PREFIX}: " + "; ".join(denied)
    reasons = [f.reason for f in findings if f.action in ("ask", "gate")]
    if not reasons:
        return None
    if any(f.action == "gate" for f in findings):
        decision, text = _gate(root)
        return decision, f"{PREFIX}: " + "; ".join(reasons) + f"\n{text}"
    return "ask", f"{PREFIX}: " + "; ".join(reasons)


def cmd_guard(args: argparse.Namespace) -> int:
    spec = HOSTS.get(args.host or "")
    if spec is None or spec.guard is None:
        raise GatejigiError("guard hook 을 지원하는 호스트를 --host 로 지정")
    codec = spec.guard
    try:
        request = codec.parse(json.loads(sys.stdin.read()))
        verdict = decide(request, Path(args.root))
    except Exception as exc:  # a guard that cannot decide must refuse, not allow
        verdict = ("deny", f"{PREFIX}: 판별 실패 ({type(exc).__name__}: {exc})")
    if verdict:
        decision, reason = verdict
        # The reason can quote text from the event; keep it printable whatever that was.
        print(codec.render(decision, reason.encode("utf-8", "replace").decode("utf-8")))
    return 0


def cmd_skill(args: argparse.Namespace) -> int:
    if args.action == "check":
        problems = check_lock(Path(args.path or "."))
        for problem in problems:
            print(problem)
        if not problems:
            print(f"{LOCK_PATH}: 일치")
        return 1 if problems else 0
    if not args.path:
        raise GatejigiError(f"경로 필요: gatejigi skill {args.action} <경로>")
    target = Path(args.path)
    if args.action == "hash":
        print(content_hash(target))
        return 0
    report = vet_path(target)
    print(render_report(report))
    return 1 if report.count("high") else 0
