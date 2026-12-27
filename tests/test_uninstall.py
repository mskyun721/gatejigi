from gatejigi.cli import main


def setup(project):
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes"]) == 0


def remaining(project):
    return sorted(
        str(p.relative_to(project))
        for p in project.rglob("*")
        if p.is_file() and not str(p.relative_to(project)).startswith(".git/")
    )


def test_uninstall_leaves_only_gatejigi_toml(project):
    setup(project)
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert remaining(project) == ["gatejigi.toml"]
    assert not (project / ".claude").exists()
    assert not (project / ".github").exists()
    assert not (project / ".git/hooks/pre-push").exists()


def test_uninstall_keeps_user_edited_files(project, capsys):
    setup(project)
    (project / ".claude/skills/work/SKILL.md").write_text("edited")
    capsys.readouterr()
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert (project / ".claude/skills/work/SKILL.md").read_text() == "edited"
    assert ".claude/skills/work/SKILL.md" in capsys.readouterr().out


def test_uninstall_keeps_foreign_hook_and_other_gitignore_lines(project):
    (project / ".gitignore").write_text("build/\n")
    (project / ".git/hooks/pre-push").write_text("#!/bin/sh\necho mine\n")
    setup(project)
    main(["uninstall", "--root", str(project), "--yes"])
    assert (project / ".gitignore").read_text() == "build/\n"
    assert (project / ".git/hooks/pre-push").exists()
    assert not (project / ".git/hooks/pre-commit").exists()


def test_uninstall_leaves_gitignore_line_it_did_not_add(project):
    (project / ".gitignore").write_text(".gatejigi/\n")
    setup(project)
    main(["uninstall", "--root", str(project), "--yes"])
    assert (project / ".gitignore").read_text() == ".gatejigi/\n"


def test_uninstall_without_lock(project, capsys):
    assert main(["uninstall", "--root", str(project), "--yes"]) == 1
    assert "gatejigi.lock 없음" in capsys.readouterr().err


def test_setup_after_uninstall_restores(project):
    setup(project)
    main(["uninstall", "--root", str(project), "--yes"])
    setup(project)
    assert (project / ".claude/skills/work/SKILL.md").is_file()


def test_uninstall_keeps_a_pr_template_someone_wrote_in(project):
    setup(project)
    template = project / ".github/pull_request_template.md"
    template.write_text(template.read_text() + "\n- [ ] 결제 통합 테스트\n")
    assert main(["uninstall", "--root", str(project), "--yes"]) == 0
    assert template.exists()
