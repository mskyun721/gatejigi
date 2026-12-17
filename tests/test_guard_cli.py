import io
import json
import pathlib
import shutil
import subprocess

import pytest
from helpers import commit, py, run

from gatejigi.cli import main
from gatejigi.setup.doctor import run_doctor

ROOT = pathlib.Path(__file__).parents[1]
OK = py("pass")
HOOK = ["hook", "guard", "--host", "claude"]


def call(monkeypatch, capsys, payload, argv=HOOK):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    capsys.readouterr()
    code = main(argv)
    out = capsys.readouterr().out.strip()
    if not out:
        return code, None, ""
    body = json.loads(out)["hookSpecificOutput"]
    assert body["hookEventName"] == "PreToolUse"
    return code, body["permissionDecision"], body["permissionDecisionReason"]


def bash(project, command):
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(project)}


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(
        '[project]\nbase = "main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n"
        f"[checks.secrets]\nargv = {OK}\n"
    )
    (project / ".gitignore").write_text(".gatejigi/\n")
    commit(project)
    return project


def test_ordinary_call_prints_nothing_so_the_host_decides(project, monkeypatch, capsys):
    assert call(monkeypatch, capsys, bash(project, "ls -la")) == (0, None, "")
    read = {"tool_name": "Read", "tool_input": {"file_path": "README.md"}, "cwd": str(project)}
    assert call(monkeypatch, capsys, read) == (0, None, "")
    other = {"tool_name": "WebSearch", "tool_input": {"query": "cat .env"}, "cwd": str(project)}
    assert call(monkeypatch, capsys, other) == (0, None, "")


def test_secret_file_is_denied_for_file_tools_and_commands(project, monkeypatch, capsys):
    read = {"tool_name": "Read", "tool_input": {"file_path": ".env"}, "cwd": str(project)}
    code, decision, reason = call(monkeypatch, capsys, read)
    assert (code, decision) == (0, "deny") and "비밀 파일" in reason
    assert call(monkeypatch, capsys, bash(project, "cat .env"))[1] == "deny"


def test_edit_target_sent_as_path_is_understood(project, monkeypatch, capsys):
    edit = {
        "tool_name": "edit",
        "tool_input": {"path": "gatejigi.toml", "old_string": "a", "new_string": "b"},
        "cwd": str(project),
    }
    code, decision, reason = call(monkeypatch, capsys, edit)
    assert decision == "ask" and "gatejigi.toml" in reason
    view = {"tool_name": "view", "tool_input": {"path": "gatejigi.toml"}, "cwd": str(project)}
    assert call(monkeypatch, capsys, view)[1] is None


def test_push_without_setup_is_only_asked(project, monkeypatch, capsys):
    _, decision, reason = call(monkeypatch, capsys, bash(project, "git push"))
    assert decision == "ask" and "gatejigi.toml 없음" in reason


def test_push_without_evidence_is_denied_with_the_gate_output(repo, monkeypatch, capsys):
    _, decision, reason = call(monkeypatch, capsys, bash(repo, "git push origin main"))
    assert decision == "deny"
    assert "gate: 실패" in reason and "gatejigi verify" in reason


def test_push_with_evidence_asks_and_shows_what_a_human_must_check(repo, monkeypatch, capsys):
    assert main(["verify", "--root", str(repo)]) == 0
    _, decision, reason = call(monkeypatch, capsys, bash(repo, "git push origin main"))
    assert decision == "ask"
    assert "원격으로 push" in reason and "gate: 통과" in reason and "사람 확인 필요" in reason


def test_push_with_uncommitted_changes_is_denied(repo, monkeypatch, capsys):
    assert main(["verify", "--root", str(repo)]) == 0
    (repo / "new.py").write_text("x = 1\n")
    assert call(monkeypatch, capsys, bash(repo, "gh pr create --fill"))[1] == "deny"


def test_deny_wins_over_the_gate(repo, monkeypatch, capsys):
    assert main(["verify", "--root", str(repo)]) == 0
    _, decision, reason = call(monkeypatch, capsys, bash(repo, "cat .env && git push"))
    assert decision == "deny" and "gate:" not in reason


def test_project_root_is_found_from_a_subdirectory(repo, monkeypatch, capsys):
    sub = repo / "src"
    sub.mkdir()
    payload = {"tool_input": {"command": "rm ../gatejigi.toml"}, "cwd": str(sub)}
    assert call(monkeypatch, capsys, payload)[1] == "ask"
    assert call(monkeypatch, capsys, bash(sub, "git push"))[1] == "deny"


UNREADABLE = [
    "",
    "not json",
    "[]",
    '{"tool_input": {"command": 1}}',
    '{"tool_input": {"command": ["cat", ".env"]}}',
]


@pytest.mark.parametrize("payload", UNREADABLE)
def test_unreadable_input_is_denied(monkeypatch, capsys, payload):
    code, decision, reason = call(monkeypatch, capsys, payload)
    assert (code, decision) == (0, "deny") and "판별 실패" in reason


def test_reason_is_printable_whatever_the_event_contained(project, monkeypatch, capsys):
    read = {"tool_input": {"file_path": "\udc80.env"}, "cwd": str(project)}
    code, decision, _ = call(monkeypatch, capsys, json.dumps(read))
    assert (code, decision) == (0, "deny")


def test_events_from_the_second_host_are_understood(project, monkeypatch, capsys):
    """Shapes recorded from a real session: Claude tool names with path/old_str/file_text."""
    cwd = str(project)
    view = {"tool_name": "Read", "tool_input": {"path": str(project / ".env")}, "cwd": cwd}
    assert call(monkeypatch, capsys, view, HOOK[:3] + ["copilot"])[1] == "deny"
    create = {
        "tool_name": "Write",
        "tool_input": {"path": str(project / "gatejigi.toml"), "file_text": "x"},
        "cwd": cwd,
    }
    assert call(monkeypatch, capsys, create)[1] == "ask"
    edit = {
        "tool_name": "Edit",
        "tool_input": {"path": str(project / "a.py"), "old_str": "a", "new_str": "b"},
        "cwd": cwd,
    }
    assert call(monkeypatch, capsys, edit)[1] is None
    shell = {"tool_name": "Bash", "tool_input": {"command": "ls", "description": "x"}, "cwd": cwd}
    assert call(monkeypatch, capsys, shell)[1] is None


def test_hooks_of_the_main_repository_are_protected_from_a_worktree(repo, monkeypatch, capsys):
    tree = repo.parent / "tree"
    run(repo, "worktree", "add", "-q", str(tree), "-b", "feat/x")
    target = str(repo / ".git/hooks/pre-commit")
    write = {"tool_name": "Write", "tool_input": {"file_path": target, "content": "x"}}
    assert call(monkeypatch, capsys, {**write, "cwd": str(tree)})[1] == "ask"
    assert call(monkeypatch, capsys, bash(tree, f"chmod -x {target}"))[1] == "ask"


def test_broken_project_rules_deny_instead_of_passing(project, monkeypatch, capsys):
    (project / "gatejigi.toml").write_text("[guard]\nconfirm = ['(']\n")
    _, decision, reason = call(monkeypatch, capsys, bash(project, "ls"))
    assert decision == "deny" and "정규식 오류" in reason


def test_host_is_required(project, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(bash(project, "ls"))))
    assert main(["hook", "guard"]) == 1
    assert "--host" in capsys.readouterr().err


def test_never_emits_an_allow_decision(repo, monkeypatch, capsys):
    assert main(["verify", "--root", str(repo)]) == 0
    for command in ("ls", "git push", "git status", "cat .env"):
        assert call(monkeypatch, capsys, bash(repo, command))[1] in (None, "ask", "deny")


def shipped_hook():
    config = json.loads((ROOT / "hooks/hooks.json").read_text())
    (entry,) = config["hooks"]["PreToolUse"]
    (hook,) = entry["hooks"]
    return entry, hook


def test_shipped_hook_runs_for_every_tool_and_calls_the_guard():
    entry, hook = shipped_hook()
    assert "matcher" not in entry
    assert hook["type"] == "command" and "gatejigi hook guard --host claude" in hook["command"]


def test_shipped_hook_blocks_when_the_guard_cannot_run(tmp_path):
    _, hook = shipped_hook()
    sh = shutil.which("sh")
    done = subprocess.run(
        [sh, "-c", hook["command"]],
        input="{}",
        capture_output=True,
        text=True,
        env={"PATH": str(tmp_path)},
    )
    assert done.returncode == 2 and "gatejigi" in done.stderr


def setup(project, *extra):
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes", *extra]) == 0


def test_setup_registers_the_hook_and_uninstall_removes_it(project):
    setup(project)
    settings = project / ".claude/settings.json"
    assert settings.read_bytes() == (ROOT / "hooks/hooks.json").read_bytes()
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert not (project / ".claude").exists()


def test_setup_leaves_existing_settings_alone(project, capsys):
    settings = project / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text('{"permissions": {}}\n')
    setup(project)
    out = capsys.readouterr().out
    assert settings.read_text() == '{"permissions": {}}\n'
    assert "건드리지 않음: .claude/settings.json" in out and "hooks/hooks.json" in out


def test_settings_edited_after_setup_survive_uninstall(project, capsys):
    setup(project)
    settings = project / ".claude/settings.json"
    edited = settings.read_text().replace('"hooks": {', '"permissions": {}, "hooks": {', 1)
    settings.write_text(edited)
    setup(project)
    assert settings.read_text() == edited
    capsys.readouterr()
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert settings.read_text() == edited
    assert "남김 (설치 후 수정됨): .claude/settings.json" in capsys.readouterr().out


def test_no_guard_flag_and_unsupported_hosts(project, capsys):
    assert main(["setup", "--root", str(project), "--host", "gemini", "--yes", "--no-guard"]) == 0
    assert "guard hook (gemini)" in capsys.readouterr().out
    setup(project, "--no-guard")
    assert not (project / ".claude/settings.json").exists()


def test_one_settings_file_serves_every_host_that_reads_it(project, capsys):
    argv = ["setup", "--root", str(project), "--host", "claude", "--host", "copilot", "--yes"]
    assert main(argv) == 0
    assert capsys.readouterr().out.count("create  .claude/settings.json") == 1
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert main(["setup", "--root", str(project), "--host", "copilot", "--yes"]) == 0
    assert (project / ".claude/settings.json").is_file()


def test_mention_of_the_guard_is_not_a_registration(project, capsys):
    settings = project / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text('{"permissions": {"deny": ["Bash(gatejigi hook guard:*)"]}}')
    setup(project)
    assert "건드리지 않음: .claude/settings.json" in capsys.readouterr().out
    by_check = {f.check: f for f in run_doctor(project, which=lambda exe: f"/bin/{exe}")}
    assert by_check["guard"].level == "warn"


def test_doctor_accepts_a_registration_in_the_local_settings_file(project):
    setup(project, "--no-guard")
    local = project / ".claude/settings.local.json"
    local.write_bytes((ROOT / "hooks/hooks.json").read_bytes())
    by_check = {f.check: f for f in run_doctor(project, which=lambda exe: f"/bin/{exe}")}
    assert by_check["guard"].level == "ok"


def test_doctor_reports_the_guard_hook(project):
    def which(exe):
        return "/bin/x" if exe in ("git", "claude") else None

    setup(project, "--no-guard")
    by_check = {f.check: f for f in run_doctor(project, which=which)}
    assert by_check["guard"].level == "warn" and "settings.json" in by_check["guard"].message
    setup(project)
    by_check = {f.check: f for f in run_doctor(project, which=which)}
    assert by_check["guard"].level == "ok"
    none = {f.check: f for f in run_doctor(project, which=lambda exe: None)}
    assert none["guard"].level == "warn" and "승인 모드" in none["guard"].message
