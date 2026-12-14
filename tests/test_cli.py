import pytest

from gatejigi.cli import COMMANDS, main


def test_version(capsys):
    assert main(["--version"]) == 0
    assert "0.1.0" in capsys.readouterr().out


def test_no_command_prints_help_and_returns_2(capsys):
    assert main([]) == 2
    assert "setup" in capsys.readouterr().out


@pytest.mark.parametrize("name", [n for n, c in COMMANDS.items() if c.handler is None])
def test_unimplemented_commands_exit_2(name, capsys):
    assert main([name]) == 2
    err = capsys.readouterr().err
    assert f"미구현: {name}" in err and COMMANDS[name].phase in err


def test_all_designed_commands_exist():
    assert set(COMMANDS) == {
        "setup", "doctor", "uninstall", "hook", "update", "verify", "gate",
        "skill", "eval", "usage", "report", "worktrees", "publish", "fetch",
    }  # fmt: skip


@pytest.mark.parametrize("stage", ["pre-commit", "pre-push", "ci"])
def test_hook_is_a_noop_in_p0(stage, capsys):
    assert main(["hook", stage]) == 0


def test_gatejigi_error_becomes_one_line_and_exit_1(monkeypatch, capsys):
    from gatejigi import cli
    from gatejigi.errors import GatejigiError

    def boom(_):
        raise GatejigiError("깨짐")

    monkeypatch.setitem(cli.COMMANDS, "doctor", cli.COMMANDS["doctor"]._replace(handler=boom))
    assert main(["doctor"]) == 1
    assert capsys.readouterr().err.strip() == "오류: 깨짐"
