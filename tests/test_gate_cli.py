import json
import os
import shutil
import stat

import pytest
from helpers import commit, py, run

from gatejigi.cli import main

OK = py("pass")
FAIL = py("import sys; print('테스트 실패 출력'); sys.exit(1)")


def write_config(root, unit=OK):
    (root / "gatejigi.toml").write_text(
        '[project]\nbase = "main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {unit}\n"
        f"[checks.secrets]\nargv = {OK}\n"
    )
    (root / ".gitignore").write_text(".gatejigi/\n")


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    write_config(project)
    commit(project)
    return project


def fake_scanner(directory, exit_code):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "gitleaks"
    path.write_text(f"#!/bin/sh\necho 'finding: REDACTED'\nexit {exit_code}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return directory


def test_verify_then_gate_pass_end_to_end(repo, capsys):
    (repo / "a.py").write_text("x = 1\n")
    assert main(["verify", "--root", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "[passed] unit" in out and "[passed] conflicts" in out
    assert main(["gate", "--root", str(repo)]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "gate: 통과"
    runs = [json.loads(x) for x in (repo / ".gatejigi/runs.jsonl").read_text().splitlines()]
    assert [run.get("gate") for run in runs] == [None, "passed"]


def test_gate_without_verify_exits_1_and_tells_what_to_run(repo, capsys):
    assert main(["gate", "--root", str(repo)]) == 1
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "gate: 실패" and "gatejigi verify 실행" in out


def test_verify_exits_1_when_a_check_fails_and_prints_log_path(repo, capsys):
    write_config(repo, unit=FAIL)
    commit(repo)
    assert main(["verify", "--root", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "[failed] unit" in out and ".gatejigi/logs/" in out
    assert "테스트 실패 출력" not in out


def test_verify_only_runs_the_named_check(repo, capsys):
    assert main(["verify", "--root", str(repo), "--only", "unit"]) == 0
    out = capsys.readouterr().out
    assert "[passed] unit" in out and "static" not in out


def test_pre_push_hook_is_the_gate(repo, capsys):
    assert main(["hook", "pre-push", "--root", str(repo)]) == 1
    assert main(["verify", "--root", str(repo)]) == 0
    capsys.readouterr()
    assert main(["hook", "pre-push", "--root", str(repo)]) == 0
    assert "gate: 통과" in capsys.readouterr().out


def test_pre_commit_blocks_on_scanner_failure(repo, tmp_path_factory, monkeypatch, capsys):
    bin_dir = fake_scanner(tmp_path_factory.mktemp("bin"), 1)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    assert main(["hook", "pre-commit", "--root", str(repo)]) == 1
    err = capsys.readouterr().err
    assert "finding: REDACTED" in err and "비밀 스캔 실패" in err


def test_pre_commit_passes_when_scanner_is_clean(repo, tmp_path_factory, monkeypatch):
    bin_dir = fake_scanner(tmp_path_factory.mktemp("bin"), 0)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    assert main(["hook", "pre-commit", "--root", str(repo)]) == 0


def test_pre_commit_warns_and_allows_when_scanner_missing(
    repo, tmp_path_factory, monkeypatch, capsys
):
    only_git = tmp_path_factory.mktemp("onlygit")
    (only_git / "git").symlink_to(shutil.which("git"))
    monkeypatch.setenv("PATH", str(only_git))
    assert main(["hook", "pre-commit", "--root", str(repo)]) == 0
    assert "비밀 스캔을 실행하지 못함" in capsys.readouterr().err


def test_hook_ci_uses_base_and_branch_from_environment(repo, monkeypatch, capsys):
    # origin/release holds a stricter config than main, so the outcome shows which base was read.
    write_config(repo, unit=FAIL)
    commit(repo)
    run(repo, "update-ref", "refs/remotes/origin/release", "HEAD")
    write_config(repo, unit=OK)
    commit(repo)
    (repo / "src.py").write_text("a = 1\n" * 80)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.setenv("GITHUB_HEAD_REF", "fix/login")
    assert main(["hook", "ci", "--root", str(repo)]) == 1
    without_base = capsys.readouterr().out
    assert "[passed] unit" in without_base
    assert "docs/work/fix/login/WORK.md" in without_base

    monkeypatch.setenv("GITHUB_BASE_REF", "release")
    assert main(["hook", "ci", "--root", str(repo)]) == 1
    assert "[failed] unit" in capsys.readouterr().out


def test_pre_push_rejects_uncommitted_changes(repo, capsys):
    (repo / "a.py").write_text("x = 1\n")
    assert main(["verify", "--root", str(repo)]) == 0
    capsys.readouterr()
    assert main(["hook", "pre-push", "--root", str(repo)]) == 1
    assert "push 대상(HEAD)과 작업 트리가 다름" in capsys.readouterr().out
    assert main(["gate", "--root", str(repo)]) == 0


def test_subdirectory_root_is_one_line_error(repo, capsys):
    (repo / "svc").mkdir()
    assert main(["gate", "--root", str(repo / "svc")]) == 1
    assert "저장소 최상위가 아님" in capsys.readouterr().err


def test_hook_ci_fails_when_base_is_missing(repo, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_BASE_REF", "gone")
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    assert main(["hook", "ci", "--root", str(repo)]) == 1
    assert "fetch-depth" in capsys.readouterr().out


def test_hook_ci_writes_step_summary(repo, tmp_path_factory, monkeypatch):
    summary = tmp_path_factory.mktemp("summary") / "summary.md"
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert main(["hook", "ci", "--root", str(repo)]) == 0
    assert "gate: 통과" in summary.read_text()


@pytest.mark.parametrize("command", [["verify"], ["gate"], ["hook", "pre-push"]])
def test_not_a_git_repository_is_one_line_error_exit_1(tmp_path, command, capsys):
    assert main([*command, "--root", str(tmp_path)]) == 1
    err = capsys.readouterr().err.strip()
    assert err.startswith("오류: git 저장소 아님") and "\n" not in err


def test_missing_config_is_one_line_error(project, capsys):
    assert main(["verify", "--root", str(project)]) == 1
    assert "gatejigi setup" in capsys.readouterr().err


def missing_scanner(root):
    (root / "gatejigi.toml").write_text(
        '[project]\nbase = "main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n"
        '[checks.secrets]\nargv = ["no-such-scanner"]\n'
    )
    commit(root)


def test_gate_that_could_not_decide_exits_2_and_push_still_goes_through(repo, capsys):
    missing_scanner(repo)
    assert main(["verify", "--root", str(repo)]) == 0
    capsys.readouterr()
    assert main(["gate", "--root", str(repo)]) == 2
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "gate: 미완" and "판정하지 못함:" in out
    assert main(["hook", "pre-push", "--root", str(repo)]) == 0
    assert "gate: 미완" in capsys.readouterr().out


def test_gate_json_carries_the_verdict_and_exit_code(repo, capsys):
    missing_scanner(repo)
    main(["verify", "--root", str(repo)])
    capsys.readouterr()
    assert main(["gate", "--root", str(repo), "--format", "json"]) == 2
    data = json.loads(capsys.readouterr().out)
    assert (data["verdict"], data["exit_code"]) == ("incomplete", 2)
    assert data["failures"] == [] and data["incomplete"][0].startswith("secrets:")


def test_ci_summary_is_a_table_and_failures_are_annotated(
    repo, tmp_path_factory, monkeypatch, capsys
):
    write_config(repo, unit=FAIL)
    commit(repo)
    summary = tmp_path_factory.mktemp("summary") / "summary.md"
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert main(["hook", "ci", "--root", str(repo)]) == 1
    text = summary.read_text()
    assert "### gatejigi gate: 실패" in text and "| unit | failed |" in text
    assert "::error title=gatejigi gate::unit: failed" in capsys.readouterr().out
