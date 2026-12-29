import io
import json

import pytest
from helpers import commit, py, run

from gatejigi.cli import main
from gatejigi.errors import GatejigiError
from gatejigi.hosts.base import GuardRequest
from gatejigi.security.commands import decide
from gatejigi.security.guard import load_rules
from gatejigi.usage import guard_log

OK = py("pass")
SECRET = "do-not-store-this-text"  # noqa: S105
RULES = """
[[guard.rule]]
id = "billing"
target = "command"
pattern = 'billing-cli'
action = "observe"
reason = "청구 도구 사용"
[[guard.rule]]
id = "ledger"
target = "path"
pattern = "ledger/**"
action = "observe"
reason = "원장 접근"
"""


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "feat/a")
    (project / "gatejigi.toml").write_text(
        f'[project]\nbase = "main"\n[checks.static]\nargv = {OK}\n'
        f"[checks.unit]\nargv = {OK}\n{RULES}"
    )
    (project / ".gitignore").write_text(".gatejigi/\n")
    commit(project)
    return project


@pytest.fixture
def session(tmp_path_factory):
    return tmp_path_factory.mktemp("sessions") / "s1.jsonl"


def guard(monkeypatch, capsys, repo, command="", *, call="t1", **tool_input):
    payload = {
        "session_id": "s1",
        "tool_use_id": call,
        "tool_name": "Bash" if command else "Read",
        "tool_input": {"command": command} if command else tool_input,
        "cwd": str(repo),
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    capsys.readouterr()
    assert main(["hook", "guard", "--host", "claude"]) == 0
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else None


def end_turn(monkeypatch, repo, session, *results):
    session.write_text(
        "".join(
            json.dumps(
                {
                    "type": "user",
                    "message": {
                        "content": [{"type": "tool_result", "tool_use_id": call, "content": SECRET}]
                    },
                    **({"toolDenialKind": denial} if denial else {}),
                }
            )
            + "\n"
            for call, denial in results
        )
    )
    payload = {
        "session_id": "s1",
        "transcript_path": str(session),
        "cwd": str(repo),
        "hook_event_name": "Stop",
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert main(["hook", "usage", "--host", "claude"]) == 0


def report(capsys, repo):
    capsys.readouterr()
    assert main(["report", "--root", str(repo)]) == 0
    return capsys.readouterr().out


def lines(repo):
    path = repo / ".gatejigi/guard.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_an_observed_command_runs_and_is_recorded(repo, monkeypatch, capsys):
    assert guard(monkeypatch, capsys, repo, f"billing-cli sync {SECRET}") is None
    (line,) = lines(repo)
    assert (line["decision"], line["rules"]) == ("observe", {"billing": "observe"})
    assert line["work"] == "feat/a"
    assert "billing: 1 (관찰 1)" in report(capsys, repo)


def test_an_observed_path_is_recorded_for_file_tools_and_commands(repo, monkeypatch, capsys):
    assert guard(monkeypatch, capsys, repo, file_path="ledger/a.txt") is None
    assert guard(monkeypatch, capsys, repo, "cat ledger/a.txt", call="t2") is None
    assert guard(monkeypatch, capsys, repo, "cat other/a.txt", call="t3") is None
    assert [line["rules"] for line in lines(repo)] == [{"ledger": "observe"}] * 2


def test_observing_never_weakens_another_rule(repo, monkeypatch, capsys):
    assert guard(monkeypatch, capsys, repo, "billing-cli x; cat .env") == "deny"
    assert guard(monkeypatch, capsys, repo, "billing-cli x; git reset --hard", call="t2") == "ask"
    (repo / "gatejigi.toml").write_text(
        (repo / "gatejigi.toml").read_text().replace('"ledger/**"', '"**/.env"')
    )
    assert guard(monkeypatch, capsys, repo, file_path=".env", call="t3") == "deny"


def test_the_record_holds_no_command_or_path(repo, monkeypatch, capsys, session):
    guard(monkeypatch, capsys, repo, f"git reset --hard {SECRET}")
    guard(monkeypatch, capsys, repo, f"cat {SECRET}.pem", call="t2")
    end_turn(monkeypatch, repo, session, ("t1", None))
    text = (repo / ".gatejigi/guard.jsonl").read_text()
    assert len(lines(repo)) == 3 and SECRET not in text


def test_answers_are_filled_in_when_the_turn_ends(repo, monkeypatch, capsys, session):
    for call in ("ran", "refused", "blocked", "open"):
        assert guard(monkeypatch, capsys, repo, "git reset --hard", call=call) == "ask"
    guard(monkeypatch, capsys, repo, "cat .env", call="denied")
    results = [("ran", None), ("refused", "user-rejected"), ("blocked", "permission-rule")]
    end_turn(monkeypatch, repo, session, *results, ("denied", None), ("unrelated", None))
    out = report(capsys, repo)
    assert "hard-reset: 4 (확인 4: 실행 1, 승인 안 됨 1, 다른 규칙이 차단 1, 응답 모름 1)" in out
    assert "secret-file: 1 (거부 1)" in out
    end_turn(monkeypatch, repo, session, *results)
    assert len(lines(repo)) == 8  # five decisions and three answers, each once


def test_a_call_that_no_rule_matches_leaves_no_file(repo, monkeypatch, capsys):
    assert guard(monkeypatch, capsys, repo, "ls -la") is None
    assert not (repo / ".gatejigi").exists()
    assert "guard 규칙별: 기록 없음" in report(capsys, repo)


def test_a_repository_without_the_ignore_rule_gets_no_file(project, monkeypatch, capsys):
    assert guard(monkeypatch, capsys, project, "cat .env") == "deny"
    assert not (project / ".gatejigi").exists()


def test_a_failing_record_does_not_change_the_decision(repo, monkeypatch):
    def broken(*args):
        raise OSError("disk full")

    monkeypatch.setattr(guard_log, "append_history", broken)
    assert decide(GuardRequest("command", str(repo), command="cat .env"), repo)[0] == "deny"
    assert decide(GuardRequest("command", str(repo), command="billing-cli"), repo) is None


def test_damaged_lines_are_skipped_and_counted(repo, monkeypatch, capsys):
    guard(monkeypatch, capsys, repo, "cat .env")
    with (repo / ".gatejigi/guard.jsonl").open("a") as handle:
        handle.write('{"at": 3}\nnot json\n[]\n')
    decisions, broken = guard_log.load(repo)
    assert (len(decisions), broken) == (1, 3)


def test_control_characters_in_the_log_do_not_reach_the_terminal(repo, monkeypatch, capsys):
    guard(monkeypatch, capsys, repo, "cat .env")
    path = repo / ".gatejigi/guard.jsonl"
    path.write_text(path.read_text().replace("secret-file", "x\\u001b[31mred"))
    assert "\x1b" not in report(capsys, repo)


def test_an_unknown_action_is_refused(repo):
    text = (repo / "gatejigi.toml").read_text()
    (repo / "gatejigi.toml").write_text(text.replace('"observe"', '"allow"', 1))
    with pytest.raises(GatejigiError, match="observe"):
        load_rules(repo)
