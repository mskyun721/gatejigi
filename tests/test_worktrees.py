import json

import pytest
from helpers import commit, run

from gatejigi import worktrees
from gatejigi.cli import main
from gatejigi.errors import GatejigiError
from gatejigi.worktrees import judge


def head(root):
    return run(root, "rev-parse", "HEAD").stdout.strip()


@pytest.fixture
def repo(project):
    (project / ".gitignore").write_text("build/\n.env\n.gatejigi/\n")
    commit(project)
    return project


@pytest.fixture
def linked(repo, tmp_path_factory):
    path = tmp_path_factory.mktemp("trees") / "a"
    run(repo, "worktree", "add", "-q", "-b", "feat/a", str(path))
    (path / "a.txt").write_text("a\n")
    commit(path)
    return path


def pr(tree, state="MERGED", oid=None):
    return {"number": 7, "state": state, "headRefOid": oid or head(tree)}


def reason_for(repo, linked, *prs, here=None):
    verdicts = judge(repo, here or repo, lambda root, branch: list(prs))
    (found,) = [v for v in verdicts if v.tree.branch == "feat/a"]
    return found.removable, found.reason


def answers(monkeypatch, *prs):
    monkeypatch.setattr(worktrees.judge, "__defaults__", (lambda root, branch: list(prs),))


def branches(repo):
    return run(repo, "branch", "--format=%(refname:short)").stdout.split()


def test_a_merged_worktree_and_its_branch_are_removed(repo, linked, monkeypatch, capsys):
    (linked / "build").mkdir()
    (linked / "build/out").write_text("x")
    answers(monkeypatch, pr(linked))
    assert main(["worktrees", "prune-merged", "--root", str(repo)]) == 0
    assert "삭제" in capsys.readouterr().out
    assert not linked.exists() and "feat/a" not in branches(repo)


def test_history_kept_in_the_worktree_moves_to_the_main_one(repo, linked, monkeypatch):
    for root, line in ((repo, "1"), (linked, "2")):
        (root / ".gatejigi").mkdir()
        (root / ".gatejigi/runs.jsonl").write_text(line + "\n")
    answers(monkeypatch, pr(linked))
    main(["worktrees", "prune-merged", "--root", str(repo)])
    assert not linked.exists()
    assert (repo / ".gatejigi/runs.jsonl").read_text() == "1\n2\n"


def test_listing_removes_nothing(repo, linked, monkeypatch, capsys):
    answers(monkeypatch, pr(linked))
    assert main(["worktrees", "--root", str(repo)]) == 0
    assert "대상" in capsys.readouterr().out and linked.exists()


@pytest.mark.parametrize(
    ("states", "reason"),
    [
        ([], "PR 없음"),
        (["OPEN"], "열려 있음"),
        (["CLOSED"], "닫힌 PR"),
        (["MERGED", "OPEN"], "열려 있음"),
    ],
)
def test_a_branch_that_is_not_merged_stays(repo, linked, states, reason):
    removable, text = reason_for(repo, linked, *(pr(linked, state) for state in states))
    assert not removable and reason in text


def test_commits_after_the_merge_keep_the_worktree(repo, linked):
    merged = pr(linked)
    (linked / "b.txt").write_text("b\n")
    commit(linked)
    removable, text = reason_for(repo, linked, merged)
    assert not removable and "끝 커밋" in text


@pytest.mark.parametrize("name", ["a.txt", "new.txt"])
def test_uncommitted_work_keeps_the_worktree(repo, linked, name):
    (linked / name).write_text("changed\n")
    removable, text = reason_for(repo, linked, pr(linked))
    assert not removable and "커밋하지 않은" in text


def test_an_ignored_secret_file_keeps_the_worktree(repo, linked):
    (linked / ".env").write_text("")
    removable, text = reason_for(repo, linked, pr(linked))
    assert not removable and ".env" in text


def test_the_worktree_in_use_and_a_locked_one_stay(repo, linked):
    assert "현재 작업 중" in reason_for(repo, linked, pr(linked), here=linked)[1]
    run(repo, "worktree", "lock", str(linked))
    assert "잠김" in reason_for(repo, linked, pr(linked))[1]


def test_the_main_worktree_is_never_a_target(repo, linked):
    verdicts = judge(repo, linked, lambda root, branch: [pr(repo)])
    assert (verdicts[0].removable, verdicts[0].reason) == (False, "주 worktree")


def test_one_failed_lookup_keeps_everything(repo, linked, tmp_path_factory):
    other = tmp_path_factory.mktemp("trees") / "b"
    run(repo, "worktree", "add", "-q", "-b", "feat/b", str(other))

    def forge(root, branch):
        if branch == "feat/b":
            raise GatejigiError("접속 실패")
        return [pr(linked)]

    assert not any(v.removable for v in judge(repo, repo, forge))


def fake_gh(tmp_path, monkeypatch, body):
    tool = tmp_path / "bin" / "gh"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text(f"#!/bin/sh\n{body}\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tool.parent}:/usr/bin:/bin")


def test_the_forge_answer_is_read_through_gh(repo, linked, tmp_path_factory, monkeypatch):
    folder = tmp_path_factory.mktemp("gh")
    fake_gh(folder, monkeypatch, f"echo '{json.dumps([pr(linked)])}'")
    assert [v.removable for v in judge(repo, repo)] == [False, True]
    for body in ("echo HTTP 403 >&2; exit 1", "echo oops", "echo '[{}]'"):
        fake_gh(folder, monkeypatch, body)
        assert not any(v.removable for v in judge(repo, repo)), body
