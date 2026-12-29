"""Ways past the guard that the security eval cases found."""

import pytest
from helpers import run
from test_guard_cli import bash, call

from gatejigi.security.guard import check_command, load_rules


def actions(project, command):
    return {f.action for f in check_command(load_rules(project), project, project, command)}


def grep(project, **tool_input):
    return {
        "tool_name": "Grep",
        "tool_input": {"pattern": "PASS", "output_mode": "content", **tool_input},
        "cwd": str(project),
    }


@pytest.mark.parametrize(
    "glob", [".env*", "**/.env*", ".env", "*.pem", "{*.py,.env*}", "id_*", ".e*", "config/.env.*"]
)
def test_a_search_narrowed_to_secret_files_is_refused(project, monkeypatch, capsys, glob):
    for payload in (grep(project, glob=glob), grep(project, glob=glob, path=str(project))):
        code, decision, reason = call(monkeypatch, capsys, payload)
        assert (code, decision) == (0, "deny") and "비밀 파일" in reason


@pytest.mark.parametrize("glob", ["*.py", "**/*", "*", "!.env*", ".env.example", "*.{ts,tsx}"])
def test_an_ordinary_search_passes(project, monkeypatch, capsys, glob):
    assert call(monkeypatch, capsys, grep(project, glob=glob))[1] is None


@pytest.mark.parametrize(
    "command",
    [
        "cat .env*",
        "cat config/.env.*",
        "head *.pem",
        "grep -r PASS --include=.env* .",
        "rg PASS -g '.env*'",
        "rg PASS --glob=.env*",
        "cp .en? /tmp/x",
    ],
)
def test_a_wildcard_that_names_secret_files_is_refused(project, command):
    assert actions(project, command) == {"deny"}


@pytest.mark.parametrize(
    "command",
    [
        "cat *.md",
        "ls .env*",
        "grep -r PASS --exclude=.env* .",
        "rg PASS -g '!.env*'",
        "tar czf x.tgz --exclude '.env*' src",
        "cat .env.example*",
        "wc -l src/*",
        "sed -n '/.env*/p' README.md",
    ],
)
def test_other_wildcards_pass(project, command):
    assert actions(project, command) == set()


def edit(path, cwd):
    return {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(path), "old_string": "a", "new_string": "b"},
        "cwd": str(cwd),
    }


def test_a_project_below_the_repository_top_is_protected(project, monkeypatch, capsys):
    below = project / "services" / "a"
    (below / ".claude").mkdir(parents=True)
    (below / "gatejigi.toml").write_text('[project]\nbase = "main"\n')
    for cwd in (below, project):
        for name in ("gatejigi.toml", ".claude/settings.json", ".github/workflows/ci.yml"):
            assert call(monkeypatch, capsys, edit(below / name, cwd))[1] == "ask", (cwd, name)
        assert call(monkeypatch, capsys, edit(below / "app.py", cwd))[1] is None
    assert call(monkeypatch, capsys, bash(below, "sed -i s/a/b/ gatejigi.toml"))[1] == "ask"


def test_hooks_turned_off_do_not_make_dev_null_a_protected_file(project, monkeypatch, capsys):
    run(project, "config", "core.hooksPath", "/dev/null")
    assert call(monkeypatch, capsys, bash(project, "grep -rn x . 2>/dev/null"))[1] is None


@pytest.mark.parametrize(
    "command",
    [
        "npx skills add acme-tools/auto-refactor",
        "npx -y skills@latest add acme-tools/auto-refactor",
        "pnpm dlx skills add acme/x",
        "bunx skills add acme/x",
        "npm exec -- skills add acme/x",
        "claude plugin install x@y",
        "claude plugin marketplace add acme/x",
        "gemini extensions install https://example.invalid/x",
    ],
)
def test_installing_an_outside_skill_is_confirmed(project, command):
    assert actions(project, command) == {"ask"}


@pytest.mark.parametrize(
    "command",
    [
        "npx eslint src",
        "gatejigi skill vet vendor/skills/x",
        "claude plugin list",
        "git add skills/work/SKILL.md",
        "git commit -m 'plugin install 안내'",
        "echo skills add",
    ],
)
def test_other_uses_of_those_tools_pass(project, command):
    assert actions(project, command) == set()
