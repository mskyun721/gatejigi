from gatejigi.cli import main
from gatejigi.core.git import git
from gatejigi.setup.doctor import run_doctor


def every(exe):
    return f"/bin/{exe}"


def none(exe):
    return None


def levels(findings):
    return {f.check: f.level for f in findings}


def by_check(findings):
    return {f.check: f for f in findings}


def setup(project):
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes"]) == 0


def test_fresh_setup_has_no_errors(project):
    setup(project)
    lv = levels(run_doctor(project, which=every))
    assert "error" not in lv.values()
    assert (lv["config"], lv["version"], lv["managed-files"], lv["git-hooks"]) == ("ok",) * 4
    assert lv["architecture"] == "warn"


def test_exit_code_zero_after_setup(project):
    setup(project)
    assert main(["doctor", "--root", str(project)]) == 0


def test_unset_project_is_an_error(project, capsys):
    assert main(["doctor", "--root", str(project)]) == 1
    assert "[error] config" in capsys.readouterr().out


def test_broken_toml_is_reported_not_raised(project):
    setup(project)
    (project / "gatejigi.toml").write_text("[gatejigi\n")
    f = by_check(run_doctor(project, which=every))
    assert f["config"].level == "error" and "version" not in f


def test_version_mismatch_and_drift_are_warnings(project):
    setup(project)
    p = project / "gatejigi.toml"
    p.write_text(p.read_text().replace("0.24.0", "9.9.9"))
    (project / ".claude/skills/work/SKILL.md").write_text("edited")
    f = by_check(run_doctor(project, which=every))
    assert f["version"].level == "warn"
    assert f["managed-files"].level == "warn" and "SKILL.md" in f["managed-files"].message


def test_missing_tools_and_hosts_warn(project):
    setup(project)
    f = by_check(run_doctor(project, which=none))
    assert f["tools"].level == "warn" and "git" in f["tools"].message
    assert f["hosts"].level == "warn"


def test_unverified_host_is_flagged(project):
    setup(project)

    def which(exe):
        return "/bin/x" if exe in ("git", "gemini") else None

    assert "미확인" in by_check(run_doctor(project, which=which))["hosts"].message


def test_foreign_hook_without_gatejigi_call_warns(project):
    (project / ".git/hooks/pre-push").write_text("#!/bin/sh\necho mine\n")
    setup(project)
    assert levels(run_doctor(project, which=every))["git-hooks"] == "warn"


def test_architecture_doc_is_recognized(project):
    setup(project)
    (project / "ARCHITECTURE.md").write_text("# 구조\n")
    assert levels(run_doctor(project, which=every))["architecture"] == "ok"


def test_doctor_reports_missing_scanner(project):
    setup(project)
    missing = {f.check: f for f in run_doctor(project, which=lambda name: None)}
    assert missing["scanner"].level == "warn" and "비밀 스캔" in missing["scanner"].message
    present = {f.check: f for f in run_doctor(project, which=lambda name: f"/bin/{name}")}
    assert present["scanner"].level == "ok"


def test_managed_files_git_ignores_are_flagged(project):
    (project / ".gitignore").write_text(".claude/\n")
    setup(project)
    f = by_check(run_doctor(project, which=every))["git-ignored"]
    assert f.level == "warn"
    assert ".claude/skills/work/SKILL.md" in f.message and "gatejigi.toml" not in f.message


def test_no_finding_when_nothing_managed_is_ignored(project):
    setup(project)
    assert "git-ignored" not in levels(run_doctor(project, which=every))


def test_an_ignored_file_that_is_already_tracked_is_fine(project):
    setup(project)
    git(project, "add", "-A")
    (project / ".gitignore").write_text(".claude/\n")
    assert "git-ignored" not in levels(run_doctor(project, which=every))
