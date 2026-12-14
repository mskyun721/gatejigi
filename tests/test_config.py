import pytest
from helpers import commit, publish

from gatejigi.core.config import load_criteria, parse_config
from gatejigi.errors import GatejigiError

BASIC = """
[project]
base = "main"

[checks.unit]
argv = ["run-tests", "--fast"]
timeout_sec = 60

[risk]
paths = ["**/auth/**"]
"""


def test_parse_reads_checks_base_and_risk_paths():
    config = parse_config(BASIC)
    assert config.base == "main"
    assert config.checks["unit"].argv == ("run-tests", "--fast")
    assert config.checks["unit"].timeout_sec == 60
    assert config.checks["unit"].security is False
    assert config.risk_paths == ("**/auth/**",)


def test_secrets_check_is_always_present_and_marked_security():
    config = parse_config("")
    assert config.base == "origin/main"
    assert config.checks["secrets"].security is True
    assert "{tree}" in config.checks["secrets"].argv


def test_project_can_change_secrets_argv_but_staged_argv_stays():
    default = parse_config("")
    config = parse_config('[checks.secrets]\nargv = ["my-scanner", "{tree}"]\n')
    assert config.checks["secrets"].argv == ("my-scanner", "{tree}")
    assert config.checks["secrets"].security is True
    assert config.staged_secrets_argv == default.staged_secrets_argv


def test_reserved_conflicts_name_is_rejected():
    with pytest.raises(GatejigiError, match="예약된 이름"):
        parse_config('[checks.conflicts]\nargv = ["true"]\n')


@pytest.mark.parametrize("argv", ["[]", '"one string"', '["ok", 3]', '[""]'])
def test_argv_must_be_nonempty_string_list(argv):
    with pytest.raises(GatejigiError, match="argv"):
        parse_config(f"[checks.unit]\nargv = {argv}\n")


@pytest.mark.parametrize("timeout", ["0", "-1", '"5"', "true"])
def test_timeout_must_be_positive_integer(timeout):
    with pytest.raises(GatejigiError, match="timeout_sec"):
        parse_config(f'[checks.unit]\nargv = ["x"]\ntimeout_sec = {timeout}\n')


def test_invalid_toml_is_gatejigi_error():
    with pytest.raises(GatejigiError, match="읽을 수 없음"):
        parse_config("[checks")


def test_command_hash_changes_with_argv_and_timeout():
    one = parse_config('[checks.unit]\nargv = ["a"]\n').checks["unit"]
    two = parse_config('[checks.unit]\nargv = ["b"]\n').checks["unit"]
    three = parse_config('[checks.unit]\nargv = ["a"]\ntimeout_sec = 9\n').checks["unit"]
    assert len({one.command_hash, two.command_hash, three.command_hash}) == 3


def test_criteria_come_from_base_revision(project):
    (project / "gatejigi.toml").write_text(BASIC.replace('"main"', '"HEAD"'))
    commit(project)
    (project / "gatejigi.toml").write_text('[project]\nbase = "HEAD"\n')
    criteria = load_criteria(project)
    assert criteria.source == "base"
    assert criteria.config.risk_paths == ("**/auth/**",)
    assert any("판정 기준 파일 변경" in a for a in criteria.acks)


def test_unchanged_config_needs_no_ack(project):
    (project / "gatejigi.toml").write_text(BASIC.replace('"main"', '"origin/main"'))
    publish(project)
    criteria = load_criteria(project)
    assert criteria.source == "base" and criteria.acks == () and criteria.base_rev


def test_first_introduction_uses_worktree_and_asks_for_ack(project):
    (project / "seed.txt").write_text("s\n")
    commit(project)
    (project / "gatejigi.toml").write_text(BASIC.replace('"main"', '"HEAD"'))
    criteria = load_criteria(project)
    assert criteria.source == "worktree" and not criteria.base_missing
    assert any("첫 도입" in a for a in criteria.acks)


def test_unresolvable_base_sets_base_missing(project):
    (project / "gatejigi.toml").write_text(BASIC)
    criteria = load_criteria(project, base="origin/nope")
    assert criteria.base_missing and criteria.base_rev is None
    assert any("origin/nope" in a for a in criteria.acks)


def test_missing_config_everywhere_is_error(project):
    with pytest.raises(GatejigiError, match="gatejigi setup"):
        load_criteria(project)


def test_local_base_is_flagged_because_the_change_can_pick_it(project):
    (project / "gatejigi.toml").write_text(BASIC.replace('"main"', '"HEAD"'))
    commit(project)
    criteria = load_criteria(project)
    assert any("원격 브랜치가 아님" in a for a in criteria.acks)
    assert not any("원격 브랜치" in a for a in load_criteria(project, base="HEAD").acks)


def test_changing_project_base_is_flagged(project):
    (project / "gatejigi.toml").write_text(BASIC.replace('"main"', '"origin/main"'))
    publish(project)
    run_ref = BASIC.replace('"main"', '"origin/other"')
    (project / "gatejigi.toml").write_text(run_ref)
    from helpers import run

    run(project, "update-ref", "refs/remotes/origin/other", "HEAD")
    criteria = load_criteria(project)
    assert "project.base 변경: origin/main → origin/other" in criteria.acks


@pytest.mark.parametrize("name", ['"../../escaped"', '"a/b"', '"with space"', '".hidden"'])
def test_check_names_are_restricted(name):
    with pytest.raises(GatejigiError, match="검사 이름"):
        parse_config(f'[checks.{name}]\nargv = ["x"]\n')
