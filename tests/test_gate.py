import pytest
from helpers import commit, publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria
from gatejigi.core.gate import evaluate, match_path

OK = py("pass")
FAIL = py("import sys; sys.exit(1)")


def config(static=OK, unit=OK, secrets=OK, risk='["**/auth/**"]', extra=""):
    parts = ['[project]\nbase = "origin/main"\n']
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
    publish(project)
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
    assert result.passed and result.warnings == ()
    assert result.acks == ("테스트 변경 없는 로직 변경: 2줄",)


def test_no_evidence_for_current_tree_fails(repo):
    (repo / "src/app.py").write_text("x = 2\n")
    assert judge(repo).passed
    (repo / "src/app.py").write_text("x = 3\n")
    result = judge(repo, verify=False)
    assert not result.passed
    assert result.failures == ("현재 작업 트리의 증거 없음: gatejigi verify 실행",)


def test_failed_check_fails_and_names_the_command(repo):
    (repo / "gatejigi.toml").write_text(config(unit=FAIL))
    publish(repo)
    result = judge(repo)
    (failure,) = result.failures
    assert failure.startswith("unit: failed") and "gatejigi verify --only unit" in failure
    assert ".gatejigi/logs/" in failure


def test_empty_required_slot_fails(repo):
    (repo / "gatejigi.toml").write_text(config(unit=None))
    publish(repo)
    result = judge(repo)
    assert any(f.startswith("unit: 검사 자리가 비어 있음") for f in result.failures)


def test_changed_check_definition_is_judged_by_base(repo):
    (repo / "gatejigi.toml").write_text(config(unit=FAIL))
    publish(repo)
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


def test_blocked_security_check_is_incomplete_locally_and_fails_in_ci(repo):
    (repo / "gatejigi.toml").write_text(config(secrets='["no-such-scanner", "{tree}"]'))
    publish(repo)
    local = judge(repo)
    assert local.verdict == "incomplete" and local.passed and not local.failures
    assert any(i.startswith("secrets: 실행하지 못함") for i in local.incomplete)
    ci = judge(repo, ci=True)
    assert ci.verdict == "failed" and not ci.incomplete
    assert any(f.startswith("secrets: 실행하지 못함") for f in ci.failures)


def test_a_failure_outranks_a_check_that_could_not_run(repo):
    (repo / "gatejigi.toml").write_text(config(unit=FAIL, secrets='["no-such-scanner", "{tree}"]'))
    publish(repo)
    result = judge(repo)
    assert result.verdict == "failed" and result.incomplete


def test_blocked_nonsecurity_check_fails(repo):
    (repo / "gatejigi.toml").write_text(config(unit='["no-such-runner"]'))
    publish(repo)
    result = judge(repo)
    assert any(f.startswith("unit: 실행하지 못함") for f in result.failures)


@pytest.mark.parametrize(("count", "passed"), [(50, True), (51, False)])
def test_small_change_without_workdoc_passes_and_large_change_fails(repo, count, passed):
    (repo / "src/new.py").write_text("a = 1\n" * count)
    result = judge(repo, branch="feat/big")
    assert result.passed is passed
    if not passed:
        assert result.failures == ("WORK.md 없음 (로직 변경 51줄): docs/work/feat/big/WORK.md",)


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


def test_chore_may_add_long_criteria_files_that_are_confirmed_one_by_one(repo):
    (repo / ".gitleaksignore").write_text("a.txt:generic-api-key:1\n" * 80)
    result = judge(repo, branch="chore/setup")
    assert not any(f.startswith("chore 에 맞지 않는 변경") for f in result.failures)
    assert any(".gitleaksignore" in a for a in result.acks)


def test_long_criteria_files_still_need_a_document_outside_chore(repo):
    (repo / ".gitleaksignore").write_text("a.txt:generic-api-key:1\n" * 80)
    assert any(f.startswith("WORK.md 없음") for f in judge(repo, branch="feat/x").failures)


def test_chore_with_too_much_logic_fails(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 80)
    result = judge(repo, branch="chore/deps")
    assert any(f.startswith("chore 에 맞지 않는 변경") for f in result.failures)


def test_workdoc_found_by_branch_name_when_head_is_detached(repo):
    (repo / "src/new.py").write_text("a = 1\n" * 80)
    workdoc(repo, "feat", "login")
    commit(repo)
    run(repo, "checkout", "-q", "--detach")
    assert judge(repo, branch="feat/login").passed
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
    workdoc(repo, "feat", "login")
    low = judge(repo, branch="feat/login")
    assert any("risk: high 가 아님" in f for f in low.failures)
    doc = repo / "docs/work/feat/login/WORK.md"
    doc.write_text(
        doc.read_text()
        .replace("risk: low", "risk: high")
        .replace("risk_reason: ", "risk_reason: 인증 경로")
        + "## 위협 모델\n- 사례 1 → 테스트 a\n- 사례 2 → 테스트 b\n- 사례 3 → 검사 c\n"
    )
    (repo / "THREAT-MODEL.md").write_text("# 위협 모델\n## 자산\n- 세션 토큰\n")
    high = judge(repo, branch="feat/login")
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
    publish(project)
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    result = judge(project)
    assert result.passed and any("첫 도입" in a for a in result.acks)


def test_files_installed_by_setup_do_not_count_as_logic(project):
    from gatejigi.cli import main

    run(project, "checkout", "-q", "-b", "main")
    (project / "seed.txt").write_text("s\n")
    publish(project)
    assert main(["setup", "--root", str(project), "--host", "claude", "--yes"]) == 0
    with (project / "gatejigi.toml").open("a") as handle:
        handle.write(f"\n[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n")
    result = judge(project, base="origin/main")
    assert result.passed, result.failures

    workflow = project / ".github/workflows/gatejigi.yml"
    workflow.write_text(workflow.read_text() + "# edited\n" * 60)
    edited = judge(project, base="origin/main")
    assert any("WORK.md 없음" in f for f in edited.failures)


def test_committed_change_cannot_pick_its_own_base(repo):
    """Review item: base = "HEAD" plus emptied risk paths, all committed, used to pass silently."""
    (repo / "gatejigi.toml").write_text(config(risk="[]").replace("origin/main", "HEAD"))
    (repo / "src/auth").mkdir()
    (repo / "src/auth/login.py").write_text("y = 1\n")
    commit(repo)
    result = judge(repo)
    assert any("원격 브랜치가 아님" in a for a in result.acks)
    upstream = judge(repo, base="origin/main")
    assert any("위험 경로 변경" in f for f in upstream.failures)


def test_moving_a_file_out_of_a_risk_path_is_still_a_risk_change(repo):
    (repo / "src/auth").mkdir()
    (repo / "src/auth/token.py").write_text("t = 1\n" * 20)
    publish(repo)
    (repo / "src/misc").mkdir()
    run(repo, "mv", "src/auth/token.py", "src/misc/token.py")
    with (repo / "src/misc/token.py").open("a") as handle:
        handle.write("t = 2\n")
    result = judge(repo)
    assert any("위험 경로 변경" in f and "src/auth/token.py" in f for f in result.failures)


def test_hand_written_lock_does_not_hide_logic_lines(repo):
    import hashlib
    import json

    body = "a = 1\n" * 400
    (repo / "src/new.py").write_text(body)
    digest = hashlib.sha256(body.encode()).hexdigest()
    for source in ("skills/work/SKILL.md", "../outside", "src/new.py"):
        lock = {
            "gatejigi_version": "0",
            "files": {"src/new.py": {"sha256": digest, "source": source}},
        }
        (repo / "gatejigi.lock").write_text(json.dumps(lock))
        result = judge(repo)
        assert any("WORK.md 없음 (로직 변경 400줄)" in f for f in result.failures), source


def test_gitattributes_cannot_zero_the_line_count(repo):
    (repo / "src/app.py").write_text("x = 1\n" * 300)
    publish(repo)
    (repo / "src/app.py").write_text("x = 2\n" * 300)
    (repo / ".gitattributes").write_text("* -diff\n")
    result = judge(repo)
    assert any("WORK.md 없음" in f for f in result.failures)


def test_assume_unchanged_flag_cannot_hide_a_risk_file(repo):
    (repo / "src/auth").mkdir()
    (repo / "src/auth/login.py").write_text("y = 1\n")
    publish(repo)
    run(repo, "update-index", "--assume-unchanged", "src/auth/login.py")
    (repo / "src/auth/login.py").write_text("y = 2\n")
    result = judge(repo)
    assert any("위험 경로 변경" in f for f in result.failures)


def test_nested_repository_is_rejected_with_a_clear_message(repo):
    import pytest as _pytest

    from gatejigi.errors import GatejigiError

    nested = repo / "vendor/lib"
    nested.mkdir(parents=True)
    run(nested, "init", "-q")
    with _pytest.raises(GatejigiError, match="중첩 git 저장소"):
        judge(repo)
    (nested / "auth").mkdir()
    (nested / "auth/x.py").write_text("z = 1\n" * 300)
    commit(nested)
    with _pytest.raises(GatejigiError, match="중첩 git 저장소.*vendor/lib"):
        judge(repo)


def test_deleted_risk_file_counts_as_a_risk_change(repo):
    (repo / "src/auth").mkdir()
    (repo / "src/auth/login.py").write_text("y = 1\n")
    publish(repo)
    (repo / "src/auth/login.py").unlink()
    assert any("위험 경로 변경" in f for f in judge(repo).failures)


def test_pushing_requires_the_worktree_to_match_head(repo):
    from gatejigi.core.gate import evaluate as _evaluate

    (repo / "src/app.py").write_text("x = 2\n")
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    dirty = _evaluate(repo, criteria, branch=None, ci=False, pushing=True)
    assert any("push 대상(HEAD)과 작업 트리가 다름" in f for f in dirty.failures)
    commit(repo)
    clean = _evaluate(repo, load_criteria(repo), branch=None, ci=False, pushing=True)
    assert clean.passed, clean.failures


def test_plan_section_of_the_work_document_is_checked(repo):
    run(repo, "checkout", "-q", "-b", "feat/lock")
    workdoc(repo, "feat", "lock")
    path = repo / "docs/work/feat/lock/WORK.md"
    path.write_text(path.read_text() + "## 기획\n\n- R1: 잠금 [확인 필요: 몇 회?]\n")
    result = judge(repo, branch="feat/lock")
    assert "R1: 시나리오 없음 (조건 → 기대 결과를 1개 이상)" in result.failures
    assert "R1: 확인 필요 표기가 남음" in result.acks
