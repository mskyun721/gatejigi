import re

import pytest
from helpers import commit, py, run

from gatejigi.checks.excerpt import excerpt, render_logs
from gatejigi.cli import main
from gatejigi.core.evidence import CheckResult, Evidence

LOG_DIR = ".gatejigi/logs/abc"
OK = py("pass")


def evidence(root, body, *, name="unit", status="failed", log=f"{LOG_DIR}/unit.log"):
    path = root / LOG_DIR / "unit.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return Evidence("t", "0", {name: CheckResult(name, status, "h", 1, {}, log)})


def test_a_short_log_is_shown_whole():
    assert excerpt("a\nb\nc\n") == ["a", "b", "c"]


def test_a_long_log_keeps_its_end_and_the_failure_lines_before_it():
    lines = [f"line {n}" for n in range(5000)]
    lines[10] = "\x1b[31mLoginTests > 잠금() FAILED\x1b[0m"
    shown = excerpt("\n".join(lines))
    assert "11: LoginTests > 잠금() FAILED" in shown
    assert shown[-1] == "line 4999"
    assert "line 100" not in shown
    assert len(shown) < 400


def test_too_many_failure_lines_are_counted_not_listed():
    shown = excerpt("\n".join(["x FAILED"] * 5000))
    assert len(shown) < 400
    assert any("더 있음" in line for line in shown)


def test_error_lines_of_an_application_log_do_not_crowd_out_the_test_name():
    noise = ["2026-01-01T00:00:00 ERROR [app] retry"] * 500
    shown = excerpt("\n".join([*noise, "LoginTests > 잠금() FAILED", *["ok"] * 300]))
    assert "501: LoginTests > 잠금() FAILED" in shown
    assert not any("[app]" in line for line in shown)


def test_a_very_long_line_is_cut():
    assert len(excerpt("x" * 100_000)[0]) < 1000


def test_only_checks_that_did_not_pass_are_shown(tmp_path):
    assert "boom" in render_logs(tmp_path, evidence(tmp_path, "boom"), github=False)
    passed = evidence(tmp_path, "boom", status="passed", log=None)
    assert render_logs(tmp_path, passed, github=False) == ""


def test_the_secret_scan_log_is_never_shown(tmp_path):
    out = render_logs(tmp_path, evidence(tmp_path, "boom", name="secrets"), github=False)
    assert "boom" not in out


@pytest.mark.parametrize("log", ["../outside.log", "app.txt", ".gatejigi/logs/link.log"])
def test_a_file_outside_the_log_folder_is_not_shown(tmp_path, log):
    root = tmp_path / "project"
    result = evidence(root, "x", log=log)
    (tmp_path / "outside.log").write_text("boom")
    (root / "app.txt").write_text("boom")
    (root / ".gatejigi/logs/link.log").symlink_to(tmp_path / "outside.log")
    assert "boom" not in render_logs(root, result, github=False)


def test_a_missing_or_empty_log_shows_nothing(tmp_path):
    gone = evidence(tmp_path, "x", log=f"{LOG_DIR}/gone.log")
    assert render_logs(tmp_path, gone, github=False) == ""
    assert render_logs(tmp_path, evidence(tmp_path, "\n"), github=False) == ""


def test_workflow_commands_in_a_log_are_not_obeyed(tmp_path):
    out = render_logs(tmp_path, evidence(tmp_path, "::error::fake\n"), github=True).splitlines()
    assert out[0].startswith("::group::") and "unit" in out[0]
    token = re.fullmatch(r"::stop-commands::([0-9a-f]{32})", out[1]).group(1)
    assert out[2:] == ["::error::fake", f"::{token}::", "::endgroup::"]
    again = render_logs(tmp_path, evidence(tmp_path, "x"), github=True)
    assert token not in again


def test_hook_ci_prints_the_log_of_a_failed_check_before_the_verdict(project, monkeypatch, capsys):
    fail = py("import sys; print('LoginTests FAILED'); sys.exit(1)")
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(
        '[project]\nbase = "main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {fail}\n"
        f"[checks.secrets]\nargv = {OK}\n"
    )
    (project / ".gitignore").write_text(".gatejigi/\n")
    commit(project)
    for name in ("GITHUB_BASE_REF", "GITHUB_HEAD_REF", "GITHUB_STEP_SUMMARY", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
    assert main(["hook", "ci", "--root", str(project)]) == 1
    out = capsys.readouterr().out
    assert out.index("LoginTests FAILED") < out.index("gate: 실패")
    assert main(["verify", "--root", str(project)]) == 1
    assert "LoginTests FAILED" not in capsys.readouterr().out
