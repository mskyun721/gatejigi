import json
import os

import pytest

from akit.cli import main
from akit.errors import AkitError
from akit.setup.apply import safe_dest


def run(project, *extra):
    return main(["setup", "--root", str(project), "--host", "claude", *extra])


def snapshot(root):
    return {
        str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in root.rglob("*")
        if p.is_file() and ".git/objects" not in str(p)
    }


def test_dry_run_prints_plan_and_writes_nothing(project, capsys):
    assert run(project, "--dry-run") == 0
    assert "akit.toml" in capsys.readouterr().out
    assert not (project / "akit.toml").exists()


def test_apply_creates_files_and_lock(project):
    assert run(project, "--yes") == 0
    assert (project / "akit.toml").is_file()
    assert (project / ".claude/skills/work/SKILL.md").is_file()
    assert os.access(project / ".git/hooks/pre-push", os.X_OK)
    assert ".akit/" in (project / ".gitignore").read_text().splitlines()
    lock = json.loads((project / "akit.lock").read_text())
    assert lock["akit_version"] == "0.1.0"
    assert set(lock["files"]) == {".claude/skills/work/SKILL.md"}
    assert lock["gitignore_lines"] == [".akit/"]


def test_installed_skill_is_byte_identical_to_source(project):
    from akit.resources import data_root

    run(project, "--yes")
    installed = (project / ".claude/skills/work/SKILL.md").read_bytes()
    assert installed == (data_root() / "skills/work/SKILL.md").read_bytes()


def test_second_run_changes_nothing(project, capsys):
    run(project, "--yes")
    before = snapshot(project)
    capsys.readouterr()
    assert run(project, "--yes") == 0
    assert "변경 없음" in capsys.readouterr().out
    assert snapshot(project) == before


def test_gitignore_keeps_existing_lines(project):
    (project / ".gitignore").write_text("build/")
    run(project, "--yes")
    assert (project / ".gitignore").read_text() == "build/\n.akit/\n"


def test_conflict_is_left_alone_and_reported(project, capsys):
    (project / ".git/hooks/pre-push").write_text("#!/bin/sh\necho mine\n")
    assert run(project, "--yes") == 0
    assert (project / ".git/hooks/pre-push").read_text() == "#!/bin/sh\necho mine\n"
    assert "akit hook pre-push" in capsys.readouterr().out


def test_check_reports_drift(project, capsys):
    run(project, "--yes")
    assert run(project, "--check") == 0
    (project / ".claude/skills/work/SKILL.md").write_text("edited")
    capsys.readouterr()
    assert run(project, "--check") == 1
    assert ".claude/skills/work/SKILL.md" in capsys.readouterr().out


def test_check_without_lock_fails(project, capsys):
    assert run(project, "--check") == 1
    assert "akit.lock 없음" in capsys.readouterr().err


def test_requires_yes_without_a_terminal(project, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert run(project) == 1
    assert "--yes" in capsys.readouterr().err
    assert not (project / "akit.toml").exists()


def test_corrupt_lock_is_a_one_line_error(project, capsys):
    (project / "akit.lock").write_text("{not json")
    assert run(project, "--yes") == 1
    assert capsys.readouterr().err.startswith("오류: akit.lock 을 읽을 수 없음")


def test_refuses_to_write_through_symlink_outside_root(project, tmp_path_factory, capsys):
    outside = tmp_path_factory.mktemp("outside")
    (project / ".claude").symlink_to(outside, target_is_directory=True)
    assert run(project, "--yes") == 1
    assert "프로젝트 밖 경로" in capsys.readouterr().err
    assert list(outside.iterdir()) == []
    assert not (project / "akit.toml").exists()


def test_safe_dest_rejects_parent_traversal(project):
    with pytest.raises(AkitError):
        safe_dest(project, "../x")
