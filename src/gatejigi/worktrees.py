"""Clean up worktrees whose pull request was merged. Nothing is forced and nothing is guessed."""

import argparse
import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from gatejigi.core.evidence import RUNS_NAME
from gatejigi.core.git import git, resolve_rev
from gatejigi.core.history import hand_over_history
from gatejigi.errors import GatejigiError
from gatejigi.security.guard import is_secret, load_rules
from gatejigi.usage.guard_log import GUARD_NAME
from gatejigi.usage.log import USAGE_NAME

ACTIONS = ("list", "prune-merged")
HEADS = "refs/heads/"
FORGE_TIMEOUT = 30


@dataclass(frozen=True)
class Worktree:
    path: Path
    head: str
    branch: str = ""  # empty when detached
    locked: bool = False
    missing: bool = False  # registered, but the folder is gone


@dataclass(frozen=True)
class Verdict:
    tree: Worktree
    removable: bool
    reason: str


# Asks the forge for the pull requests of a branch. Each has state, headRefOid and number.
Forge = Callable[[Path, str], list[dict]]


def list_worktrees(root: Path) -> list[Worktree]:
    """Registered worktrees, the main one first."""
    found = []
    for block in git(root, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        fields = dict(line.partition(" ")[::2] for line in block.split("\0") if line)
        if "worktree" in fields:
            found.append(
                Worktree(
                    path=Path(fields["worktree"]),
                    head=fields.get("HEAD", ""),
                    branch=fields.get("branch", "").removeprefix(HEADS),
                    locked="locked" in fields,
                    missing="prunable" in fields,
                )
            )
    return found


def ask_forge(root: Path, branch: str) -> list[dict]:
    argv = ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "50"]
    argv += ["--json", "number,state,headRefOid"]
    try:
        done = subprocess.run(  # noqa: S603
            argv, cwd=root, capture_output=True, text=True, timeout=FORGE_TIMEOUT, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GatejigiError(f"gh 를 실행하지 못함 ({type(exc).__name__})") from exc
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines()
        raise GatejigiError(f"gh 가 PR 을 조회하지 못함: {lines[-1] if lines else '사유 없음'}")
    try:
        found = json.loads(done.stdout)
        if not all(isinstance(pr["state"], str) and pr["headRefOid"] for pr in found):
            raise ValueError("missing field")
    except (ValueError, KeyError, TypeError) as exc:
        raise GatejigiError("gh 의 PR 목록을 읽지 못함") from exc
    return found


def _ignored_secret(path: Path) -> str | None:
    """A secret file git ignores: removing the worktree would delete the only copy unseen."""
    rules = load_rules()
    out = git(path, "ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    return next((name for name in out.split("\0") if name and is_secret(rules, Path(name))), None)


def _local_reason(tree: Worktree, main: Path, here: Path) -> str:
    """Why this worktree has to stay, as far as this machine can tell. Empty when nothing does."""
    if tree.path == main:
        return "주 worktree"
    if tree.missing:
        return "폴더가 없음 (git worktree prune 대상)"
    if here == tree.path.resolve() or tree.path.resolve() in here.parents:
        return "현재 작업 중"
    if tree.locked:
        return "잠김"
    if not tree.branch:
        return "브랜치 없음"
    if git(tree.path, "status", "--porcelain", "--untracked-files=all"):
        return "커밋하지 않은 변경 또는 미추적 파일 있음"
    secret = _ignored_secret(tree.path)
    return f"비밀 파일 있음: {secret}" if secret else ""


def _forge_verdict(tree: Worktree, prs: list[dict]) -> Verdict:
    if any(pr["state"] == "OPEN" for pr in prs):
        return Verdict(tree, False, "PR 이 열려 있음")
    merged = [pr for pr in prs if pr["state"] == "MERGED"]
    for pr in merged:
        if pr["headRefOid"] == tree.head:
            return Verdict(tree, True, f"PR #{pr.get('number')} 병합됨")
    if merged:
        return Verdict(tree, False, "끝 커밋이 병합된 PR 과 다름")
    return Verdict(tree, False, "병합되지 않고 닫힌 PR" if prs else "PR 없음")


def judge(root: Path, here: Path, forge: Forge = ask_forge) -> list[Verdict]:
    trees = list_worktrees(root)
    verdicts, failure = [], ""
    for tree in trees:
        reason = _local_reason(tree, trees[0].path, here.resolve())
        if not reason and not failure:
            try:
                verdicts.append(_forge_verdict(tree, forge(root, tree.branch)))
                continue
            except GatejigiError as exc:
                failure = f"PR 상태를 확인하지 못함: {exc}"
        verdicts.append(Verdict(tree, False, reason or failure))
    # One unanswered question means the forge cannot be trusted now: remove nothing at all.
    if failure:
        return [Verdict(v.tree, False, failure) if v.removable else v for v in verdicts]
    return verdicts


def prune(root: Path, verdict: Verdict) -> str:
    """Remove one worktree and its branch. git itself refuses when files changed meanwhile."""
    tree = verdict.tree
    if resolve_rev(root, HEADS + tree.branch) != tree.head:
        raise GatejigiError("확인한 뒤 브랜치가 바뀜")
    for name in (RUNS_NAME, USAGE_NAME, GUARD_NAME):
        hand_over_history(tree.path, name)
    git(root, "worktree", "remove", "--", str(tree.path))
    # The merged pull request holds this commit, which a squash merge hides from `branch -d`.
    git(root, "update-ref", "-d", HEADS + tree.branch, tree.head)
    git(root, "config", "--remove-section", f"branch.{tree.branch}", check=False)
    return f"삭제  {tree.path}  [{tree.branch}] {verdict.reason}, 끝 커밋 {tree.head[:12]}"


def cmd_worktrees(args: argparse.Namespace) -> int:
    root = Path(args.root)
    top = Path(git(root, "rev-parse", "--show-toplevel"))
    # Work from the main worktree, so that the one the command was started in can be told apart.
    main = list_worktrees(top)[0].path
    here = root.resolve()
    code = 0
    for verdict in judge(main, here):
        tree = verdict.tree
        if not verdict.removable:
            print(f"유지  {tree.path}  [{tree.branch or tree.head[:12]}] {verdict.reason}")
        elif args.action == "list":
            print(f"대상  {tree.path}  [{tree.branch}] {verdict.reason}")
        else:
            try:
                print(prune(main, verdict))
            except GatejigiError as exc:
                print(f"유지  {tree.path}  [{tree.branch}] 삭제하지 못함: {exc}")
                code = 1
    if args.action == "prune-merged":
        git(main, "worktree", "prune")
    return code
