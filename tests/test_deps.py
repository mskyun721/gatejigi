import pytest
from helpers import publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.gate import evaluate
from gatejigi.errors import GatejigiError

OK = py("pass")


def config(extra="", profile="generic"):
    return (
        f'[gatejigi]\nprofile = "{profile}"\n[project]\nbase = "origin/main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n[checks.secrets]\nargv = {OK}\n"
        f"{extra}"
    )


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "requirements.txt").write_text("alpha==1.0.0\n")
    (project / "uv.lock").write_text("alpha 1.0.0\n")
    publish(project)
    return project


def judge(root):
    criteria = load_criteria(root)
    run_verify(root, criteria)
    return evaluate(root, criteria, branch="chore/deps", ci=False)


def has(items, text):
    return any(text in item for item in items)


def test_changing_a_dependency_file_needs_a_human_look(repo):
    (repo / "requirements.txt").write_text("alpha==1.0.0\nbeta==2.1.0\n")
    result = judge(repo)
    assert result.passed, result.failures
    assert has(result.acks, "의존성 파일 변경: requirements.txt")


def test_other_changes_say_nothing_about_dependencies(repo):
    (repo / "notes.txt").write_text("x\n")
    result = judge(repo)
    assert result.passed and not has(result.acks, "의존성")


def test_unpinned_version_on_an_added_line_fails(repo):
    (repo / "package.json").write_text('{"dependencies": {\n"beta": "latest"\n}}\n')
    result = judge(repo)
    assert has(result.failures, "범위 지정 버전: package.json")


def test_unpinned_version_that_was_already_there_is_left_alone(repo):
    (repo / "package.json").write_text('{"dependencies": {\n"a": "1.0.0",\n"beta": "latest"\n}}\n')
    publish(repo)
    (repo / "package.json").write_text(
        '{"dependencies": {\n"a": "1.0.0",\n"c": "1.2.3",\n"beta": "latest"\n}}\n'
    )
    result = judge(repo)
    assert result.passed, result.failures


def test_dependency_change_without_any_lock_file_fails(repo):
    (repo / "uv.lock").unlink()
    (repo / "requirements.txt").write_text("alpha==1.0.1\n")
    assert has(judge(repo).failures, "의존성 잠금 파일 없음")


def test_deleting_a_dependency_file_is_not_a_dependency_change(repo):
    (repo / "requirements.txt").unlink()
    result = judge(repo)
    assert result.passed and not has(result.acks, "의존성 파일 변경")


def test_patterns_come_from_the_base(repo):
    # The change relaxes the pattern and adds an unpinned version in one go.
    (repo / "gatejigi.toml").write_text(config("[dependencies]\nfloating = 'never-matches'\n"))
    (repo / "package.json").write_text('{"dependencies": {\n"beta": "latest"\n}}\n')
    result = judge(repo)
    assert has(result.failures, "범위 지정 버전: package.json")
    assert has(result.acks, "의존성 파일 패턴 변경: [dependencies]")


@pytest.mark.parametrize(
    ("line", "floating"),
    [
        ('implementation("org.x:lib:1.+")', True),
        ('implementation("org.x:lib:+")', True),
        ('implementation("org.x:lib:latest.release")', True),
        ('implementation("org.x:lib:[1.0,2.0)")', True),
        ('implementation("org.x:lib:1.2.3")', False),
        ('exclude(group = "org.x", module = "lib")', False),
        ('listOf("a", "b")', False),
    ],
)
def test_build_script_profile_recognises_unpinned_versions(line, floating):
    pattern = parse_config('[gatejigi]\nprofile = "kotlin-gradle"\n').dependencies.floating
    assert bool(pattern.search(line)) is floating


@pytest.mark.parametrize(
    ("line", "floating"),
    [
        ('"beta": "latest"', True),
        ('"beta": "*"', True),
        ("<version>LATEST</version>", True),
        ('"beta": "1.2.3"', False),
        ("beta==1.2.3", False),
        ('description = "the latest tools"', False),
    ],
)
def test_generic_profile_recognises_unpinned_versions(line, floating):
    assert bool(parse_config("").dependencies.floating.search(line)) is floating


def test_bad_dependency_pattern_is_a_config_error():
    with pytest.raises(GatejigiError, match="dependencies.floating"):
        parse_config("[dependencies]\nfloating = '('\n")
