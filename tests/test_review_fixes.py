"""Regression tests for the defects the whole-branch review reproduced."""

import json
import subprocess

from gatejigi.cli import main
from gatejigi.setup.detect import detect
from gatejigi.setup.doctor import run_doctor
from gatejigi.setup.plan import build_plan


def every(exe):
    return f"/bin/{exe}"


def setup(project, *extra):
    return main(["setup", "--root", str(project), "--host", "claude", "--yes", *extra])


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_setup_in_a_git_worktree_skips_hooks_and_finishes(tmp_path, capsys):
    main_repo = tmp_path / "main"
    main_repo.mkdir()
    git(main_repo, "init", "-q")
    git(main_repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "--allow-empty", "-m", "i")  # fmt: skip
    wt = tmp_path / "wt"
    git(main_repo, "worktree", "add", "-q", str(wt))
    assert setup(wt) == 0
    assert "worktree" in capsys.readouterr().out
    assert (wt / "gatejigi.lock").is_file()
    assert main(["uninstall", "--root", str(wt), "--yes"]) == 0


def test_custom_hooks_path_is_respected(project, capsys):
    git(project, "config", "core.hooksPath", ".husky")
    assert setup(project) == 0
    assert ".husky" in capsys.readouterr().out
    assert not (project / ".git/hooks/pre-push").exists()
    levels = {f.check: f.level for f in run_doctor(project, which=every)}
    assert levels["git-hooks"] == "warn"
    (project / ".husky").mkdir()
    (project / ".husky/pre-commit").write_text("#!/bin/sh\ngatejigi hook pre-commit\n")
    (project / ".husky/pre-push").write_text("#!/bin/sh\ngatejigi hook pre-push\n")
    levels = {f.check: f.level for f in run_doctor(project, which=every)}
    assert levels["git-hooks"] == "ok"


def test_write_failure_is_one_line_and_partial_state_can_be_uninstalled(project, capsys):
    (project / ".gitignore").mkdir()
    assert setup(project) == 1
    err = capsys.readouterr().err
    assert err.startswith("오류:") and "Traceback" not in err
    lock = json.loads((project / "gatejigi.lock").read_text())
    assert ".claude/skills/work/SKILL.md" in lock["files"]
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert not (project / ".claude").exists()


def test_lock_is_not_written_through_a_symlink_outside_root(project, tmp_path_factory, capsys):
    outside = tmp_path_factory.mktemp("outside")
    (project / "gatejigi.lock").symlink_to(outside / "evil.json")
    assert setup(project) == 1
    assert "프로젝트 밖 경로" in capsys.readouterr().err
    assert list(outside.iterdir()) == []


def test_deleted_lock_is_rebuilt_by_setup(project):
    setup(project)
    before = json.loads((project / "gatejigi.lock").read_text())
    (project / "gatejigi.lock").unlink()
    assert setup(project) == 0
    after = json.loads((project / "gatejigi.lock").read_text())
    assert after["files"] == before["files"]
    # Ownership of the ignore line is unknown after the lock was lost, so it is not reclaimed.
    assert after["gitignore_lines"] == []
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0


def test_ci_template_with_unset_install_source_is_not_installed(project, capsys, monkeypatch):
    from gatejigi.setup import plan

    real = plan.render

    def render(source, **values):
        return real(source, **values).replace(b"mskyun721/gatejigi", plan.UNSET_SOURCE)

    monkeypatch.setattr(plan, "render", render)
    assert setup(project) == 0
    assert not (project / ".github/workflows/gatejigi.yml").exists()
    assert "설치 주소" in capsys.readouterr().out


def test_ci_template_is_installed_with_the_shipped_source(project):
    actions = {a.dest: a for a in build_plan(detect(project, which=every), hosts=[])}
    action = actions[".github/workflows/gatejigi.yml"]
    assert action.status == "create"
    assert action.managed
    assert b"<owner>/<repo>" not in action.content


def test_uninstall_keeps_an_gatejigi_hook_the_user_extended(project, capsys):
    setup(project)
    hook = project / ".git/hooks/pre-push"
    edited = "#!/bin/sh\n# managed-by: gatejigi\ngatejigi hook pre-push || exit 1\n./my-check.sh\n"
    hook.write_text(edited)
    capsys.readouterr()
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert hook.read_text() == edited
    assert ".git/hooks/pre-push" in capsys.readouterr().out
    assert not (project / ".git/hooks/pre-commit").exists()


def test_uninstall_does_not_touch_anything_through_symlinks(project, tmp_path_factory, capsys):
    setup(project)
    outside = tmp_path_factory.mktemp("outside")
    (outside / "ignore").write_text("keep\n.gatejigi/\n")
    (project / ".gitignore").unlink()
    (project / ".gitignore").symlink_to(outside / "ignore")
    hooks = project / ".git/hooks"
    moved = outside / "hooks"
    hooks.rename(moved)
    hooks.symlink_to(moved, target_is_directory=True)
    assert main(["uninstall", "--root", str(project), "--yes"]) == 1
    assert "프로젝트 밖 경로" in capsys.readouterr().err
    assert (outside / "ignore").read_text() == "keep\n.gatejigi/\n"
    assert (moved / "pre-push").exists()
    assert (project / "gatejigi.lock").exists()
