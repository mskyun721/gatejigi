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
# Fails the first time it runs and passes after that; the marker is in an ignored folder.
ONCE = py(
    "import os, sys; p = '.gatejigi/ran'; seen = os.path.exists(p); "
    "os.makedirs('.gatejigi', exist_ok=True); "
    "open(p, 'w').close(); sys.exit(0 if seen else 1)"
)
TEST = (
    "import sys\nsys.path.insert(0, 'src')\nimport app\n\n\n"
    "def test_add():\n    assert app.add(1, 2) == 3\n\n\ntest_add()\n"
)
ALWAYS = "def test_nothing():\n    assert True\n\n\ntest_nothing()\n"


def config(regression=RUN_TESTS, extra="", unit=OK, retries=0):
    text = (
        '[project]\nbase = "origin/main"\n'
        f"[checks.static]\nargv = {OK}\n"
        f"[checks.unit]\nargv = {unit}\nretries = {retries}\n"
        f"[checks.secrets]\nargv = {OK}\n"
    )
    if regression:
        text += f"[checks.regression]\nargv = {regression}\ntimeout_sec = 60\n"
    return text + extra


@pytest.fixture
def repo(project):
    """A published project whose add() is wrong."""
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n__pycache__/\n")
    (project / "src").mkdir()
    (project / "src/app.py").write_text("def add(a, b):\n    return a - b\n")
    (project / "tests").mkdir()
    publish(project)
    return project


def fix(repo, test=TEST):
    (repo / "src/app.py").write_text("def add(a, b):\n    return a + b\n")
    if test:
        (repo / "tests/test_app.py").write_text(test)


def prove(repo):
    criteria = load_criteria(repo)
    evidence = run_verify(repo, criteria, prove=True)
    return criteria, evidence.results["regression"]


def test_fix_with_a_test_that_failed_before_is_proven(repo):
    fix(repo)
    criteria, result = prove(repo)
    assert (result.status, result.summary) == ("passed", {"tests": 1})
    assert evaluate(repo, criteria, branch="fix/add", ci=False).passed


def test_test_that_passed_before_proves_nothing(repo):
    fix(repo, test=ALWAYS)
    _, result = prove(repo)
    assert result.status == "failed" and "base 에서도 통과" in result.note


def test_fix_without_a_test_is_not_proven(repo):
    fix(repo, test="")
    criteria, result = prove(repo)
    assert result.status == "failed" and "테스트 파일 없음" in result.note
    gate = evaluate(repo, criteria, branch="fix/add", ci=False)
    assert any(f.startswith("regression: failed") for f in gate.failures)


def test_test_that_still_fails_is_not_proven(repo):
    (repo / "tests/test_app.py").write_text(TEST)
    _, result = prove(repo)
    assert result.status == "failed" and "현재 트리에서 실패" in result.note


def test_base_runs_only_the_new_tests_on_the_old_code(repo):
    # The base copy must not see the fixed source, or the proof would always fail to fail.
    fix(repo)
    (repo / "src/extra.py").write_text("x = 1\n")
    probe = (
        "import os, sys\n\n\ndef test_probe():\n"
        "    sys.exit(0 if os.path.exists('src/extra.py') else 1)\n\n\ntest_probe()\n"
    )
    (repo / "tests/test_probe.py").write_text(probe)
    (repo / "tests/test_app.py").unlink()
    _, result = prove(repo)
    assert result.status == "passed"


def test_base_that_does_not_build_is_blocked_and_left_to_a_person(repo):
    (repo / "gatejigi.toml").write_text(config(extra=f"build_argv = {FAIL}\n"))
    publish(repo)
    fix(repo)
    criteria, result = prove(repo)
    assert result.status == "blocked" and "빌드되지 않음" in result.note
    gate = evaluate(repo, criteria, branch="fix/add", ci=False)
    assert gate.passed and any("regression: 실행하지 못함" in a for a in gate.acks)


def test_fix_work_needs_the_proof_and_other_work_does_not(repo):
    fix(repo)
    criteria = load_criteria(repo)
    evidence = run_verify(repo, criteria)
    assert "regression" not in evidence.results
    gate = evaluate(repo, criteria, branch="fix/add", ci=False)
    assert gate.failures == ("regression: 실행되지 않음 (gatejigi verify --prove-regression)",)
    assert evaluate(repo, criteria, branch="feat/add", ci=False).passed


def test_fix_work_without_a_proof_command_fails(repo):
    (repo / "gatejigi.toml").write_text(config(regression=""))
    publish(repo)
    fix(repo)
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    gate = evaluate(repo, criteria, branch="fix/add", ci=False)
    assert any("regression: 검사 자리가 비어 있음" in f for f in gate.failures)
    with pytest.raises(GatejigiError, match="회귀 증명 명령이 없음"):
        run_verify(repo, criteria, prove=True)


def test_proof_survives_a_later_plain_verify_of_the_same_tree(repo):
    fix(repo)
    criteria, _ = prove(repo)
    evidence = run_verify(repo, criteria)
    assert evidence.results["regression"].status == "passed"
    (repo / "src/app.py").write_text("def add(a, b):\n    return b + a\n")
    assert "regression" not in run_verify(repo, criteria).results


def test_cli_flag_and_ci_run_the_proof(repo, monkeypatch, capsys):
    fix(repo)
    assert main(["verify", "--root", str(repo), "--prove-regression"]) == 0
    assert "[passed] regression" in capsys.readouterr().out
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.setenv("GITHUB_HEAD_REF", "fix/add")
    (repo / "note.txt").write_text("new tree\n")
    assert main(["hook", "ci", "--root", str(repo)]) == 0
    assert "[passed] regression" in capsys.readouterr().out
    monkeypatch.setenv("GITHUB_HEAD_REF", "feat/add")
    (repo / "note.txt").write_text("another tree\n")
    assert main(["hook", "ci", "--root", str(repo)]) == 0
    assert "regression" not in capsys.readouterr().out


def test_passing_on_a_retry_is_flaky_and_fails_the_gate(repo, capsys):
    (repo / "gatejigi.toml").write_text(config(unit=ONCE, retries=1))
    publish(repo)
    (repo / "note.txt").write_text("x\n")
    criteria = load_criteria(repo)
    result = run_verify(repo, criteria).results["unit"]
    assert result.status == "flaky" and "재시도 1회째 통과" in result.note
    gate = evaluate(repo, criteria, branch="feat/x", ci=False)
    assert any(f.startswith("unit: flaky") for f in gate.failures)
    (repo / ".gatejigi/ran").unlink()
    assert main(["verify", "--root", str(repo)]) == 1


def test_quarantined_flaky_check_passes_with_a_warning(repo):
    extra = '[[quarantine]]\ncheck = "unit"\nreason = "외부 대역 지연"\ndate = "2026-12-18"\n'
    (repo / "gatejigi.toml").write_text(config(unit=ONCE, extra=extra, retries=1))
    publish(repo)
    (repo / "note.txt").write_text("x\n")
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    gate = evaluate(repo, criteria, branch="feat/x", ci=False)
    assert gate.passed and gate.warnings == ("unit: flaky, 격리됨 (외부 대역 지연, 2026-12-18)",)
    (repo / ".gatejigi/ran").unlink()
    assert main(["verify", "--root", str(repo)]) == 0


def test_quarantine_does_not_excuse_a_plain_failure(repo):
    extra = '[[quarantine]]\ncheck = "unit"\nreason = "x"\ndate = "2026-12-18"\n'
    (repo / "gatejigi.toml").write_text(config(unit=FAIL, extra=extra))
    publish(repo)
    (repo / "note.txt").write_text("x\n")
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    assert not evaluate(repo, criteria, branch="feat/x", ci=False).passed


def test_link_or_data_file_under_a_test_folder_is_not_a_test(repo):
    (repo / "tests/test_old.py").write_text(ALWAYS)
    publish(repo)
    fix(repo, test="")
    (repo / "tests/test_link.py").symlink_to("test_old.py")
    (repo / "tests/data.json").write_text("{}\n")
    _, result = prove(repo)
    assert result.status == "failed" and "테스트 파일 없음" in result.note


def test_data_file_next_to_the_test_is_not_passed_to_the_command(repo):
    fix(repo)
    (repo / "tests/data.json").write_text("{}\n")
    _, result = prove(repo)
    assert (result.status, result.summary) == ("passed", {"tests": 1})


def test_base_path_of_another_kind_is_replaced(repo):
    (repo / "tests/unit").write_text("was a file\n")
    (repo / "tests/test_app.py").mkdir()
    (repo / "tests/test_app.py/keep.txt").write_text("was a folder\n")
    publish(repo)
    (repo / "tests/unit").unlink()
    (repo / "tests/unit").mkdir()
    (repo / "tests/unit/test_more.py").write_text(TEST)
    (repo / "tests/test_app.py/keep.txt").unlink()
    (repo / "tests/test_app.py").rmdir()
    fix(repo)
    _, result = prove(repo)
    assert (result.status, result.summary) == ("passed", {"tests": 2})


def test_proof_against_another_base_does_not_count(repo):
    fix(repo)
    (repo / "note.txt").write_text("x\n")
    from helpers import commit

    commit(repo)
    (repo / "tests/test_app.py").write_text(TEST + "# again\n")
    criteria = load_criteria(repo, "HEAD")
    run_verify(repo, criteria, prove=True)
    default = load_criteria(repo)
    run_verify(repo, default)
    gate = evaluate(repo, default, branch="fix/add", ci=False)
    assert any("base 가 증거와 다름" in f for f in gate.failures)
