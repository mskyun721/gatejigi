import json

from gatejigi.cli import main
from gatejigi.hosts import HOSTS
from gatejigi.setup.doctor import run_doctor
from gatejigi.setup.permissions import read_permissions, render_suggestions

SETTINGS = ".claude/settings.json"
RULES = HOSTS["claude"].permissions.recommended


def every(exe):
    return f"/bin/{exe}"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def checks(project, home, which=every):
    return {f.check: f for f in run_doctor(project, which=which, home=home)}


def test_missing_deny_rules_are_reported_with_text_to_paste(project, empty_home):
    (found,) = read_permissions(project, ["claude", "copilot", "gemini"], empty_home)
    assert found.host == "claude" and found.missing == RULES and found.target == SETTINGS
    assert json.loads(found.snippet) == {"permissions": {"deny": list(RULES)}}
    assert "직접 추가" in render_suggestions([found])
    by_check = checks(project, empty_home)
    assert by_check["deny-rules"].level == "warn"
    assert f"{len(RULES)}개" in by_check["deny-rules"].message


def test_rules_count_wherever_the_host_reads_them(project, empty_home):
    write(project / SETTINGS, {"permissions": {"deny": list(RULES[:3])}})
    write(project / ".claude/settings.local.json", {"permissions": {"deny": list(RULES[3:5])}})
    write(empty_home / SETTINGS, {"permissions": {"deny": list(RULES[5:-1])}})
    (found,) = read_permissions(project, ["claude"], empty_home)
    assert found.missing == RULES[-1:]
    write(empty_home / SETTINGS, {"permissions": {"deny": list(RULES[5:])}})
    (found,) = read_permissions(project, ["claude"], empty_home)
    assert found.missing == () and render_suggestions([found]) == ""
    assert checks(project, empty_home)["deny-rules"].level == "ok"


def test_setup_prints_the_rules_and_does_not_write_them(project, capsys):
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "권장 deny 규칙 (claude)" in out and RULES[0] in out
    assert "permissions" not in (project / SETTINGS).read_text()
    assert main(["setup", "--root", str(project), "--host", "gemini", "--dry-run"]) == 0
    assert "권장 deny 규칙" not in capsys.readouterr().out


def test_approval_skipping_is_a_warning_naming_the_file(project, empty_home):
    assert checks(project, empty_home)["approval"].level == "ok"
    write(empty_home / SETTINGS, {"permissions": {"defaultMode": "bypassPermissions"}})
    found = checks(project, empty_home)["approval"]
    assert found.level == "warn" and f"claude (~/{SETTINGS})" in found.message
    write(empty_home / SETTINGS, {"permissions": {"defaultMode": "acceptEdits"}})
    write(project / ".codex/config.toml", 'approval_policy = "never"\n')
    found = checks(project, empty_home)["approval"]
    assert found.level == "warn" and "codex (.codex/config.toml)" in found.message
    assert "claude" not in found.message


def test_hosts_that_are_not_installed_are_not_checked(project, empty_home):
    write(project / ".codex/config.toml", 'approval_policy = "never"\n')

    def which(exe):
        return "/bin/x" if exe in ("git", "claude") else None

    assert checks(project, empty_home, which)["approval"].level == "ok"
    none = checks(project, empty_home, lambda exe: None)
    assert "approval" not in none and "deny-rules" not in none


def test_unreadable_settings_are_treated_as_no_settings(project, empty_home):
    write(project / SETTINGS, "{not json")
    write(project / ".claude/settings.local.json", '{"permissions": ["x"]}')
    write(empty_home / SETTINGS, '{"permissions": {"deny": "Read(**/.env)", "defaultMode": 1}}')
    write(project / ".codex/config.toml", "approval_policy = [")
    by_check = checks(project, empty_home)
    assert by_check["approval"].level == "ok" and by_check["deny-rules"].level == "warn"
