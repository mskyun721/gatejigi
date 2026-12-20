import pytest
from helpers import publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.gate import evaluate
from gatejigi.errors import GatejigiError

OK = py("pass")
TEST_FILE = """import app


def test_adds():
    assert app.add(1, 2) == 3
    assert app.add(0, 0) == 0


def test_negative():
    assert app.add(-1, 1) == 0
"""


def config(extra="", unit_timeout=30, profile="generic"):
    return (
        f'[gatejigi]\nprofile = "{profile}"\n'
        '[project]\nbase = "origin/main"\n'
        f"[checks.static]\nargv = {OK}\ntimeout_sec = 30\n"
        f"[checks.unit]\nargv = {OK}\ntimeout_sec = {unit_timeout}\n"
        f"[checks.secrets]\nargv = {OK}\n"
        f"{extra}"
    )


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "src").mkdir()
    (project / "src/app.py").write_text("def add(a, b):\n    return a + b\n")
    (project / "tests").mkdir()
    (project / "tests/test_app.py").write_text(TEST_FILE)
    publish(project)
    return project


def acks(root):
    criteria = load_criteria(root)
    run_verify(root, criteria)
    result = evaluate(root, criteria, branch="feat/x", ci=False)
    assert result.passed, result.failures
    return result.acks


def has(found, text):
    return any(text in item for item in found)


def test_adding_tests_and_code_raises_nothing(repo):
    (repo / "tests/test_app.py").write_text(TEST_FILE + "\n\ndef test_more():\n    assert True\n")
    (repo / "tests/test_other.py").write_text("def test_new():\n    assert 1 == 1\n")
    (repo / "src/app.py").write_text("def add(a, b):\n    return b + a\n")
    assert acks(repo) == ()


def test_deleted_test_file_needs_a_look(repo):
    (repo / "tests/test_app.py").unlink()
    assert has(acks(repo), "테스트 파일 삭제: tests/test_app.py")


def test_moved_tests_are_not_deleted_tests(repo):
    (repo / "tests/test_app.py").rename(repo / "tests/test_math.py")
    assert acks(repo) == ()


def test_deleted_test_function_is_named(repo):
    kept = TEST_FILE.split("\n\ndef test_negative")[0]
    (repo / "tests/test_app.py").write_text(kept + "\n")
    found = acks(repo)
    assert has(found, "테스트 함수 삭제: tests/test_app.py (test_negative)")
    assert has(found, "단언 감소: tests/test_app.py (3 → 2)")


def test_skip_mark_needs_a_look(repo):
    marked = TEST_FILE.replace("def test_negative", "@pytest.mark.skip\ndef test_negative")
    (repo / "tests/test_app.py").write_text("import pytest\n" + marked)
    assert has(acks(repo), "건너뛰기 표시 추가: tests/test_app.py")
    (repo / "tests/test_new.py").write_text("import unittest\n@unittest.skip\ndef test_x(): ...\n")
    assert has(acks(repo), "건너뛰기 표시가 있는 테스트 추가: tests/test_new.py")


def test_fewer_assertions_need_a_look(repo):
    weaker = TEST_FILE.replace("    assert app.add(0, 0) == 0\n", "")
    (repo / "tests/test_app.py").write_text(weaker)
    assert acks(repo) == ("단언 감소: tests/test_app.py (3 → 2)",)


def test_suppression_comment_needs_a_look_anywhere(repo):
    (repo / "src/app.py").write_text("def add(a, b):  # noqa: E501\n    return a + b\n")
    assert acks(repo) == ("억제 주석 추가: src/app.py", "테스트 변경 없는 로직 변경: 2줄")


def test_binary_files_are_left_alone(repo):
    (repo / "tests/data.bin").write_bytes(b"\0assert" * 10)
    assert acks(repo) == ()


def test_config_changes_that_lower_the_bar_are_named(repo):
    extra = '[[quarantine]]\ncheck = "unit"\nreason = "CI 에서만 실패"\ndate = "2026-12-18"\n'
    weaker = config(extra, unit_timeout=10).replace(
        f"[checks.static]\nargv = {OK}\ntimeout_sec = 30\n", ""
    )
    (repo / "gatejigi.toml").write_text(weaker)
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    found = evaluate(repo, criteria, branch="feat/x", ci=False).acks
    assert has(found, "검사 삭제: static")
    assert has(found, "timeout 축소: unit (30 → 10초)")
    assert has(found, "격리 목록 추가: unit (CI 에서만 실패, 2026-12-18)")
    assert not has(found, "검사 삭제: secrets")


def test_changed_test_patterns_need_a_look(repo):
    (repo / "gatejigi.toml").write_text(config('[tests]\npaths = ["nowhere/**"]\n'))
    (repo / "tests/test_app.py").unlink()
    found = acks(repo)
    # The base patterns still judge this change.
    assert has(found, "테스트 인식 패턴 변경") and has(found, "테스트 파일 삭제")


def test_profile_names_rule_files_and_its_own_test_layout(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config(profile="kotlin-gradle"))
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "detekt.yml").write_text("build:\n  maxIssues: 0\n")
    spec = project / "src/test/kotlin/AppTest.kt"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        "class AppTest {\n  @Test\n  fun `adds numbers`() {\n    assertEquals(3, 1 + 2)\n  }\n}\n"
    )
    publish(project)
    (project / "detekt.yml").write_text("build:\n  maxIssues: 10\n")
    spec.write_text("class AppTest {\n  @Disabled\n  @Test\n  fun `adds numbers`() {\n  }\n}\n")
    found = acks(project)
    assert has(found, "판정 기준·CI 파일 변경: detekt.yml")
    assert has(found, "건너뛰기 표시 추가") and has(found, "단언 감소")


def test_unknown_profile_falls_back(project):
    parsed = parse_config(config(profile="../../etc"))
    assert parsed.patterns.paths == parse_config(config()).patterns.paths


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ("[tests]\nskip = '('\n", "정규식 오류"),
        ("[tests]\nassertion = ''\n", "비어 있지 않은 정규식"),
        ("[tests]\npaths = 'tests'\n", "문자열 배열"),
        ("[checks.unit]\nargv = ['x']\nretries = 9\n", "0~3"),
        ("[checks.unit]\nargv = ['x']\nbuild_argv = ['make']\n", "build_argv"),
        ("[[quarantine]]\ncheck = 'unit'\n", "check, reason, date"),
        ("[[quarantine]]\ncheck = 'unit'\nreason = 'x'\ndate = 'soon'\n", "date 형식"),
        ("quarantine = 'unit'\n", "배열"),
    ],
)
def test_bad_settings_are_errors(extra, message):
    text = extra + '[project]\nbase = "origin/main"\n'
    with pytest.raises(GatejigiError, match=message):
        parse_config(text)


def test_moving_tests_while_emptying_them_needs_a_look(repo):
    (repo / "tests/test_app.py").unlink()
    emptied = "def test_adds():\n    pass\n\n\ndef test_negative():\n    pass\n"
    (repo / "tests/test_math.py").write_text(emptied)
    assert acks(repo) == ("단언 감소: 옮겨진 테스트 (3 → 0)",)


def test_test_file_turned_unreadable_needs_a_look(repo):
    (repo / "tests/test_app.py").write_bytes(TEST_FILE.encode() + b"\0")
    (repo / "tests/test_copy.py").write_text(TEST_FILE)
    assert has(acks(repo), "읽을 수 없게 됨")


@pytest.mark.parametrize(
    "line",
    [
        "pytestmark = pytest.mark.skip",
        "    pytest.skip('later')",
        "@mark.xfail",
        "    self.skipTest('x')",
        "it.only('x', () => {})",
        "fdescribe('x', () => {})",
        "test.todo('x')",
        '#[ignore = "slow"]',
    ],
)
def test_common_ways_to_switch_a_test_off_are_recognised(line):
    assert parse_config("").patterns.skip.search(line)


def test_test_runner_settings_are_criteria_files(repo):
    (repo / "conftest.py").write_text("collect_ignore_glob = ['tests/*']\n")
    (repo / "pytest.ini").write_text("[pytest]\naddopts = --ignore=tests\n")
    found = acks(repo)
    assert has(found, "판정 기준·CI 파일 변경: conftest.py")
    assert has(found, "판정 기준·CI 파일 변경: pytest.ini")


def test_history_without_a_common_ancestor_is_not_judged_silently(repo):
    run(repo, "checkout", "-q", "--orphan", "feat/x")
    (repo / "tests/test_app.py").unlink()
    from helpers import commit

    commit(repo)
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    local = evaluate(repo, criteria, branch="feat/x", ci=False)
    assert has(local.acks, "공통 조상이 없음")
    assert has(evaluate(repo, criteria, branch="feat/x", ci=True).failures, "공통 조상이 없음")


def test_shipped_patterns_stay_fast_on_a_hostile_line():
    import time

    line = ".config(" * 120_000
    for profile in ("generic", "kotlin-gradle"):
        patterns = parse_config(f'[gatejigi]\nprofile = "{profile}"\n').patterns
        started = time.monotonic()
        for pattern in (patterns.function, patterns.assertion, patterns.skip, patterns.suppress):
            list(pattern.finditer(line))
        assert time.monotonic() - started < 2
