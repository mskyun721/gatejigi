import json

import pytest

from gatejigi import __version__
from gatejigi.cli import main
from gatejigi.setup.lock import sha256_bytes

OLD = "0.1.0"
SKILL = ".claude/skills/work/SKILL.md"
CI = ".github/workflows/gatejigi.yml"
CONFIG = "gatejigi.toml"
LOCK = "gatejigi.lock"


def read_lock(root):
    return json.loads((root / LOCK).read_text())


def edit_lock(root, change):
    raw = read_lock(root)
    change(raw)
    (root / LOCK).write_text(json.dumps(raw))


def ship_as(root, dest, content):
    """Make dest look like what the old version installed and nobody edited."""
    path = root / dest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    source = dest.removeprefix(".claude/")

    def change(raw):
        entry = raw["files"].setdefault(dest, {"source": source})
        entry["sha256"] = sha256_bytes(content.encode())

    edit_lock(root, change)


@pytest.fixture
def installed(project, capsys):
    """A project set up by an older version whose files carry that version."""
    (project / ".github").mkdir()
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes"]) == 0
    config = project / CONFIG
    config.write_text(config.read_text().replace(f'"{__version__}"', f'"{OLD}"'))
    ship_as(project, CI, (project / CI).read_text().replace(f"@v{__version__}", f"@v{OLD}"))
    edit_lock(
        project, lambda raw: raw["files"][CI].update(source="templates/ci/github-actions.yml")
    )
    edit_lock(project, lambda raw: raw.update(gatejigi_version=OLD))
    capsys.readouterr()
    return project


def update(root, *args):
    return main(["update", "--root", str(root), *(args or ("--yes",))])


def test_untouched_files_and_every_version_move_to_the_new_one(installed):
    shipped = (installed / SKILL).read_text()
    ship_as(installed, SKILL, "old text\n")
    assert update(installed) == 0
    assert (installed / SKILL).read_text() == shipped
    assert f"@v{__version__}" in (installed / CI).read_text()
    assert f'version = "{__version__}"' in (installed / CONFIG).read_text()
    assert read_lock(installed)["gatejigi_version"] == __version__
    assert main(["setup", "--check", "--root", str(installed)]) == 0


def test_a_second_run_changes_nothing(installed, capsys):
    update(installed)
    before = (installed / LOCK).read_bytes()
    capsys.readouterr()
    assert update(installed) == 0
    assert "변경 없음" in capsys.readouterr().out
    assert (installed / LOCK).read_bytes() == before


def test_an_edited_file_is_kept_and_the_new_text_is_shown(installed, capsys):
    ship_as(installed, SKILL, "old text\n")
    (installed / SKILL).write_text("my own text\n")
    assert update(installed) == 0
    out = capsys.readouterr().out
    assert (installed / SKILL).read_text() == "my own text\n"
    assert "-my own text" in out and "+name: work" in out


def test_an_edited_workflow_keeps_its_edits_but_installs_the_new_version(installed, capsys):
    ci = installed / CI
    ci.write_text(
        ci.read_text().replace(
            "      - run: gatejigi hook ci", "      - run: echo mine\n      - run: gatejigi hook ci"
        )
    )
    assert update(installed) == 0
    text = ci.read_text()
    assert "echo mine" in text and f"@v{__version__}" in text and f"@v{OLD}" not in text
    assert "---" not in capsys.readouterr().out  # the shipped file did not change otherwise


def test_an_edited_workflow_whose_pin_is_unrecognizable_is_reported(installed, capsys):
    (installed / CI).write_text("name: mine\n")
    assert update(installed) == 0
    assert (installed / CI).read_text() == "name: mine\n"
    assert "버전 표기를 찾지 못함" in capsys.readouterr().out


def test_config_keeps_everything_but_the_version(installed):
    config = installed / CONFIG
    text = config.read_text() + f'\n# 우리 설정\n[checks.extra]\nargv = ["x", "{OLD}"]\n'
    config.write_text(text)
    update(installed)
    expected = text.replace(f'version = "{OLD}"', f'version = "{__version__}"')
    assert config.read_text() == expected


def test_version_is_only_replaced_in_its_own_section(installed):
    config = installed / CONFIG
    config.write_text(
        f'[project]\nbase = "origin/main"\n[gatejigi]\nprofile = "generic"\n'
        f"version = '{OLD}'  # 고정\n[db]\nversion = '(?P<version>1)'\n"
    )
    assert update(installed) == 0
    assert f'version = "{__version__}"  # 고정' in config.read_text()
    assert "version = '(?P<version>1)'" in config.read_text()


def test_a_config_the_new_version_cannot_read_stops_the_update(installed, capsys):
    ship_as(installed, SKILL, "old text\n")
    config = installed / CONFIG
    config.write_text(config.read_text() + '\n[checks.extra]\nargv = "not a list"\n')
    assert update(installed) == 1
    assert "gatejigi.toml" in capsys.readouterr().err
    assert (installed / SKILL).read_text() == "old text\n"


def test_a_missing_file_is_not_recreated_but_the_record_moves_on(installed, capsys):
    shipped = (installed / SKILL).read_bytes()
    ship_as(installed, SKILL, "old text\n")
    (installed / SKILL).unlink()
    assert update(installed) == 0
    assert not (installed / SKILL).exists()
    assert read_lock(installed)["files"][SKILL]["sha256"] == sha256_bytes(shipped)
    assert "gatejigi setup" in capsys.readouterr().out


def test_a_skill_new_in_this_version_is_added(installed):
    (installed / SKILL).unlink()
    edit_lock(installed, lambda raw: raw["files"].pop(SKILL))
    assert update(installed) == 0
    assert (installed / SKILL).is_file()
    assert SKILL in read_lock(installed)["files"]


def test_a_new_skill_does_not_replace_a_file_of_that_name(installed, capsys):
    (installed / SKILL).write_text("mine\n")
    edit_lock(installed, lambda raw: raw["files"].pop(SKILL))
    assert update(installed) == 0
    assert (installed / SKILL).read_text() == "mine\n"
    assert SKILL not in read_lock(installed)["files"]


@pytest.mark.parametrize("edited", [False, True])
def test_a_file_no_longer_shipped_goes_unless_it_was_edited(installed, edited):
    gone = ".claude/skills/gone/SKILL.md"
    ship_as(installed, gone, "old\n")
    if edited:
        (installed / gone).write_text("mine\n")
    assert update(installed) == 0
    assert (installed / gone).exists() is edited
    assert (installed / gone).parent.exists() is edited
    assert gone not in read_lock(installed)["files"]


def test_hosts_that_were_not_installed_stay_out(installed):
    update(installed)
    assert not (installed / ".agents").exists()


def test_dry_run_writes_nothing(installed, capsys):
    ship_as(installed, SKILL, "old text\n")
    before = {p: p.read_bytes() for p in installed.rglob("*") if p.is_file()}
    assert update(installed, "--dry-run") == 0
    assert {p: p.read_bytes() for p in installed.rglob("*") if p.is_file()} == before
    assert f"{OLD} -> {__version__}" in capsys.readouterr().out


def test_needs_confirmation(installed, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert main(["update", "--root", str(installed)]) == 1
    assert "--yes" in capsys.readouterr().err
    assert f'"{OLD}"' in (installed / CONFIG).read_text()


def test_a_file_changed_while_waiting_for_the_answer_is_not_overwritten(
    installed, capsys, monkeypatch
):
    ship_as(installed, SKILL, "old text\n")

    def answer(*_):
        (installed / SKILL).write_text("typed meanwhile\n")
        return True

    monkeypatch.setattr("gatejigi.setup.commands.confirm", answer)
    assert update(installed) == 1
    assert (installed / SKILL).read_text() == "typed meanwhile\n"
    assert f'"{OLD}"' in (installed / CONFIG).read_text()


def test_an_older_gatejigi_does_not_downgrade_the_project(installed, capsys):
    config = installed / CONFIG
    config.write_text(config.read_text().replace(f'"{OLD}"', '"99.0.0"'))
    assert update(installed) == 1
    assert "99.0.0" in capsys.readouterr().err


def test_without_an_installation(project, capsys):
    assert update(project) == 1
    assert "gatejigi setup" in capsys.readouterr().err


def test_a_lock_path_outside_the_project_is_refused(installed):
    outside = installed.parent / "outside.md"
    outside.write_text("keep\n")
    entry = {"sha256": sha256_bytes(b"keep\n"), "source": "skills/gone.md"}
    edit_lock(installed, lambda raw: raw["files"].update({"../outside.md": entry}))
    assert update(installed) == 1
    assert outside.read_text() == "keep\n"


def test_setup_with_a_newer_version_points_to_update(installed, capsys):
    assert main(["setup", "--root", str(installed), "--host", "claude", "--yes"]) == 0
    assert "gatejigi update" in capsys.readouterr().out
    assert read_lock(installed)["gatejigi_version"] == OLD
