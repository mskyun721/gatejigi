import sys

import pytest
from helpers import publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.cli import main
from gatejigi.core.config import load_criteria
from gatejigi.core.gate import evaluate
from gatejigi.errors import GatejigiError

OK = py("pass")
FAIL = py("import sys; sys.exit(1)")
RUN_TESTS = f'["{sys.executable}", "{{tests}}"]'
HEAD = "import sys\nsys.path.insert(0, 'src')\nimport app\n\n\n"
PINS = HEAD + "def test_total():\n    assert app.total([1, 2]) == 3\n\n\ntest_total()\n"
NEW_NAME = HEAD + "def test_add_up():\n    assert app.add_up([1, 2]) == 3\n\n\ntest_add_up()\n"
WARNING = "동작 보존을 확인하지 못함"


def config(proof=RUN_TESTS, extra=""):
    text = (
        '[project]\nbase = "origin/main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n[checks.secrets]\nargv = {OK}\n"
    )
    if proof:
        text += f"[checks.regression]\nargv = {proof}\ntimeout_sec = 60\n{extra}"
    return text


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n__pycache__/\n")
    (project / "src").mkdir()
    (project / "src/app.py").write_text(
        "def total(xs):\n    n = 0\n    for x in xs:\n        n += x\n    return n\n"
    )
    (project / "tests").mkdir()
    publish(project)
    return project


def refactor(repo, test=PINS, body="def total(xs):\n    return sum(xs)\n"):
    (repo / "src/app.py").write_text(body)
    if test:
        (repo / "tests/test_app.py").write_text(test)


def judge(repo, *, preserve, branch="refactor/total"):
    criteria = load_criteria(repo)
    evidence = run_verify(repo, criteria, preserve=preserve)
    gate = evaluate(repo, criteria, branch=branch, ci=False)
    return evidence.results.get("behavior"), gate


def test_a_test_that_passes_before_and_after_proves_the_behavior(repo):
    refactor(repo)
    result, gate = judge(repo, preserve=True)
    assert (result.status, result.summary) == ("passed", {"tests": 1})
    assert gate.passed and not any(WARNING in a for a in gate.acks)


def test_without_the_proof_a_person_is_asked_and_nothing_fails(repo):
    refactor(repo)
    result, gate = judge(repo, preserve=False)
    assert result is None and gate.passed
    assert any(WARNING in a and "--prove-behavior" in a for a in gate.acks)


def test_a_test_the_old_code_fails_is_left_to_a_person(repo):
    refactor(repo, NEW_NAME, "def add_up(xs):\n    return sum(xs)\n")
    result, gate = judge(repo, preserve=True)
    assert result.status == "blocked" and "변경 전 코드에서 실패" in result.note
    assert gate.passed and any(WARNING in a and result.note in a for a in gate.acks)


def test_a_test_that_fails_now_is_a_failure(repo):
    refactor(repo, body="def total(xs):\n    return 0\n")
    result, _ = judge(repo, preserve=True)
    assert result.status == "failed" and "현재 트리에서 실패" in result.note
    assert main(["verify", "--root", str(repo), "--prove-behavior"]) == 1


def test_old_code_that_does_not_build_is_left_to_a_person(repo):
    (repo / "gatejigi.toml").write_text(config(extra=f"build_argv = {FAIL}\n"))
    publish(repo)
    refactor(repo)
    result, gate = judge(repo, preserve=True)
    assert result.status == "blocked" and gate.passed
    assert any(WARNING in a for a in gate.acks)


def test_no_changed_test_only_keeps_the_usual_question(repo):
    refactor(repo, test="")
    result, gate = judge(repo, preserve=True)
    assert result.status == "not_run" and gate.passed
    assert not any(WARNING in a for a in gate.acks)
    assert any("테스트 변경 없는 로직 변경" in a for a in gate.acks)


def test_only_refactor_work_is_asked(repo):
    refactor(repo)
    _, gate = judge(repo, preserve=False, branch="feat/total")
    assert not any(WARNING in a for a in gate.acks)


def test_a_change_to_tests_alone_is_not_asked(repo):
    (repo / "tests/test_app.py").write_text(PINS)
    _, gate = judge(repo, preserve=False)
    assert not any(WARNING in a for a in gate.acks)


def test_a_proof_for_another_base_does_not_count(repo):
    refactor(repo)
    judge(repo, preserve=True)
    # The same content on a base that moved: the plain verify keeps the proof, the gate refuses it.
    user = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    run(repo, *user, "commit", "-q", "--allow-empty", "-m", "base moved")
    run(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    result, gate = judge(repo, preserve=False)
    assert result.status == "passed"
    assert any(WARNING in a for a in gate.acks)


def test_without_a_test_command_the_gate_says_so(repo):
    (repo / "gatejigi.toml").write_text(config(proof=""))
    publish(repo)
    refactor(repo)
    _, gate = judge(repo, preserve=False)
    assert gate.passed and any(WARNING in a and "[checks.regression]" in a for a in gate.acks)
    with pytest.raises(GatejigiError, match="checks.regression"):
        judge(repo, preserve=True)


def test_the_name_is_reserved(repo):
    (repo / "gatejigi.toml").write_text(config() + f"[checks.behavior]\nargv = {OK}\n")
    with pytest.raises(GatejigiError, match="behavior"):
        load_criteria(repo)


def test_ci_runs_the_proof_for_refactor_work_only(repo, monkeypatch, capsys):
    refactor(repo)
    for name in ("GITHUB_STEP_SUMMARY", "GITHUB_BASE_REF"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GITHUB_HEAD_REF", "refactor/total")
    assert main(["hook", "ci", "--root", str(repo)]) == 0
    assert "[passed] behavior" in capsys.readouterr().out
    monkeypatch.setenv("GITHUB_HEAD_REF", "feat/total")
    (repo / "note.txt").write_text("another tree\n")
    assert main(["hook", "ci", "--root", str(repo)]) == 0
    assert "behavior" not in capsys.readouterr().out
