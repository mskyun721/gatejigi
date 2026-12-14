import pytest
from helpers import commit, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria
from gatejigi.core.gate import evaluate, match_path

OK = py("pass")
FAIL = py("import sys; sys.exit(1)")


def config(static=OK, unit=OK, secrets=OK, risk='["**/auth/**"]', extra=""):
    parts = ['[project]\nbase = "main"\n']
    for name, argv in (("static", static), ("unit", unit), ("secrets", secrets)):
        if argv:
            parts.append(f"[checks.{name}]\nargv = {argv}\ntimeout_sec = 30\n")
    parts.append(f"[risk]\npaths = {risk}\n{extra}")
    return "\n".join(parts)


@pytest.fixture
def repo(project):
    """A repository whose main branch already holds the judging criteria."""
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "src").mkdir()
    (project / "src/app.py").write_text("x = 1\n")
    commit(project)
    return project


def judge(root, *, branch=None, ci=False, verify=True, base=None):
    criteria = load_criteria(root, base)
    if verify:
        run_verify(root, criteria)
    return evaluate(root, criteria, branch=branch, ci=ci)


def workdoc(root, kind, name, risk="low", reason=""):
    path = root / f"docs/work/{kind}/{name}/WORK.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"---\ntype: {kind}\nrisk: {risk}\nrisk_reason: {reason}\nbase: main\n---\n## 목표\n"
    )


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("**/auth/**", "src/auth/a.py", True),
        ("**/auth/**", "auth/a.py", True),
        ("**/auth/**", "src/author/a.py", False),
        ("**/auth/**", "src/auth", False),
        (".github/workflows/**", ".github/workflows/ci.yml", True),
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/sub/a.py", False),
        ("gatejigi.toml", "gatejigi.toml", True),
        ("gatejigi.toml", "sub/gatejigi.toml", False),
        ("a.b", "aXb", False),
    ],
)
def test_match_path(pattern, path, expected):
    assert match_path(pattern, path) is expected


def test_passes_when_all_required_checks_passed(repo):
    (repo / "src/app.py").write_text("x = 2\n")
    result = judge(repo)
    assert result.passed and result.acks == () and result.warnings == ()


def test_no_evidence_for_current_tree_fails(repo):
    (repo / "src/app.py").write_text("x = 2\n")
    assert judge(repo).passed
    (repo / "src/app.py").write_text("x = 3\n")
    result = judge(repo, verify=False)
    assert not result.passed
    assert result.failures == ("현재 작업 트리의 증거 없음: gatejigi verify 실행",)


def test_failed_check_fails_and_names_the_command(repo):
    (repo / "gatejigi.toml").write_text(config(unit=FAIL))
    commit(repo)
    result = judge(repo)
    (failure,) = result.failures
    assert failure.startswith("unit: failed") and "gatejigi verify --only unit" in failure
    assert ".gatejigi/logs/" in failure


def test_empty_required_slot_fails(repo):
    (repo / "gatejigi.toml").write_text(config(unit=None))
    commit(repo)
    result = judge(repo)
    assert any(f.startswith("unit: 검사 자리가 비어 있음") for f in result.failures)


def test_changed_check_definition_is_judged_by_base(repo):
    (repo / "gatejigi.toml").write_text(config(unit=FAIL))
    commit(repo)
    (repo / "gatejigi.toml").write_text(config(unit=OK))
    result = judge(repo)
    assert any(f.startswith("unit: failed") for f in result.failures)
    assert any("판정 기준 파일 변경" in a for a in result.acks)


def test_removing_risk_path_in_same_change_still_fails(repo):
    (repo / "gatejigi.toml").write_text(config(risk="[]"))
    (repo / "src/auth").mkdir()
    (repo / "src/auth/x.py").write_text("y = 1\n")
    result = judge(repo)
    assert any("위험 경로 변경" in f and "src/auth/x.py" in f for f in result.failures)


def test_blocked_security_check_warns_locally_and_fails_in_ci(repo):
    (repo / "gatejigi.toml").write_text(config(secrets='["no-such-scanner", "{tree}"]'))
    commit(repo)
    local = judge(repo)
    assert local.passed and any(w.startswith("secrets: 실행하지 못함") for w in local.warnings)
    ci = judge(repo, ci=True)
    assert any(f.startswith("secrets: 실행하지 못함") for f in ci.failures)


def test_blocked_nonsecurity_check_fails(repo):
    (repo / "gatejigi.toml").write_text(config(unit='["no-such-runner"]'))
    commit(repo)
    result = judge(repo)
    assert any(f.startswith("unit: 실행하지 못함") for f in result.failures)


@pytest.mark.parametrize(("count", "passed"), [(50, True), (51, False)])
def test_small_change_without_workdoc_passes_and_large_change_fails(repo, count, passed):
    (repo / "src/new.py").write_text("a = 1\n" * count)
    result = judge(repo, branch="fix/big")
    assert result.passed is passed
    if not passed:
        assert result.failures == ("WORK.md 없음 (로직 변경 51줄): docs/work/fix/big/WORK.md",)


def test_markdown_lines_do_not_count_as_logic(repo):
    (repo / "NOTES.md").write_text("line\n" * 300)
    (repo / "docs").mkdir()
    (repo / "docs/data.txt").write_text("line\n" * 300)
    assert judge(repo).passed


def test_large_change_passes_with_workdoc(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 80)
    workdoc(repo, "feat", "big")
    assert judge(repo, branch="feat/big").passed


def test_branch_without_type_gets_a_naming_hint(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 80)
    result = judge(repo, branch="wip")
    assert any("브랜치 이름을 <type>/<name>" in f for f in result.failures)


def test_chore_with_too_much_logic_fails(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 80)
    result = judge(repo, branch="chore/deps")
    assert any(f.startswith("chore 에 맞지 않는 변경") for f in result.failures)


def test_workdoc_found_by_branch_name_when_head_is_detached(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 80)
    workdoc(repo, "fix", "login")
    commit(repo)
    run(repo, "checkout", "-q", "--detach")
    run(repo, "branch", "-f", "main", "HEAD~1")
    assert judge(repo, branch="fix/login").passed
    assert not judge(repo, branch=None).passed


def test_workdoc_type_mismatch_and_bad_front_matter_fail(repo):
    workdoc(repo, "fix", "login")
    doc = repo / "docs/work/fix/login/WORK.md"
    doc.write_text(doc.read_text().replace("type: fix", "type: feat"))
    assert any("브랜치 유형 fix 과 다름" in f for f in judge(repo, branch="fix/login").failures)
    doc.write_text(doc.read_text().replace("type: feat", "type: fix\nstatus: approved"))
    assert any("허용되지 않는 필드" in f for f in judge(repo, branch="fix/login").failures)


def test_risk_path_needs_high_risk_and_then_asks_for_ack(repo):
    (repo / "src/auth").mkdir()
    (repo / "src/auth/x.py").write_text("y = 1\n")
    workdoc(repo, "fix", "login")
    low = judge(repo, branch="fix/login")
    assert any("risk: high 가 아님" in f for f in low.failures)
    doc = repo / "docs/work/fix/login/WORK.md"
    doc.write_text(
        doc.read_text()
        .replace("risk: low", "risk: high")
        .replace("risk_reason: ", "risk_reason: 인증 경로")
    )
    high = judge(repo, branch="fix/login")
    assert high.passed and "risk: high: 지정 검토자 확인 필요" in high.acks


def test_workflow_change_asks_for_ack(repo):
    (repo / ".github/workflows").mkdir(parents=True)
    (repo / ".github/workflows/ci.yml").write_text("name: ci\n")
    result = judge(repo)
    assert result.passed
    assert "판정 기준·CI 파일 변경: .github/workflows/ci.yml" in result.acks


def test_missing_base_fails_in_ci_only(repo):
    local = judge(repo, base="origin/nope")
    assert local.passed and any("origin/nope" in a for a in local.acks)
    ci = judge(repo, base="origin/nope", ci=True)
    assert "base 를 찾을 수 없음: checkout 의 fetch-depth 확인" in ci.failures


def test_more_than_500_logic_lines_warns(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 501)
    workdoc(repo, "feat", "big")
    result = judge(repo, branch="feat/big")
    assert result.passed and any("500줄을 넘음" in w for w in result.warnings)


def test_first_introduction_passes_with_ack(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "seed.txt").write_text("s\n")
    commit(project)
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    result = judge(project)
    assert result.passed and any("첫 도입" in a for a in result.acks)


def test_files_installed_by_setup_do_not_count_as_logic(project):
    from gatejigi.cli import main

    run(project, "checkout", "-q", "-b", "main")
    (project / "seed.txt").write_text("s\n")
    commit(project)
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes"]) == 0
    with (project / "gatejigi.toml").open("a") as handle:
        handle.write(f"\n[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n")
    result = judge(project, base="main")
    assert result.passed, result.failures

    workflow = project / ".github/workflows/gatejigi.yml"
    workflow.write_text(workflow.read_text() + "# edited\n" * 60)
    edited = judge(project, base="main")
    assert any("WORK.md 없음" in f for f in edited.failures)
