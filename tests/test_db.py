"""Database checks: required when a database path changed, absent otherwise."""

import json
import sys

import pytest
from helpers import commit, publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.evidence import read_evidence
from gatejigi.core.gate import evaluate
from gatejigi.core.git import tree_hash
from gatejigi.core.weakening import find_config_weakening
from gatejigi.errors import GatejigiError

OK, FAIL = py("pass"), py("import sys; sys.exit(1)")
COPY = "import shutil, sys; shutil.copy(sys.argv[1], sys.argv[2])"
MIGRATIONS = "app/db/migration"


def config(migrate=OK, query=None, names=None, db=True):
    parts = ['[project]\nbase = "origin/main"\n']
    checks = {"static": OK, "unit": OK, "secrets": OK, "db-migrate": migrate}
    if query:
        checks["db-query"] = query
    for name, argv in checks.items():
        parts.append(f"[checks.{name}]\nargv = {argv}\ntimeout_sec = 30\n")
    if db:
        wanted = names or [n for n in checks if n.startswith("db-")]
        parts.append(f'[db]\npaths = ["**/db/migration/**"]\nchecks = {json.dumps(wanted)}\n')
    return "\n".join(parts)


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / MIGRATIONS).mkdir(parents=True)
    (project / MIGRATIONS / "V1__init.sql").write_text("create table a (id int);\n")
    publish(project)
    return project


def migration(repo, name, text="alter table a add b int;\n"):
    (repo / MIGRATIONS / name).write_text(text)


def workdoc(repo, review="## DB 검토\n\n- 조회 경로 변경 없음\n"):
    path = repo / "docs/work/feat/x/WORK.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntype: feat\nrisk: low\nbase: main\n---\n## 목표\n\n{review}")


def judge(repo):
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    return evaluate(repo, criteria, branch="feat/x", ci=False)


def test_a_change_elsewhere_needs_and_runs_nothing_for_the_database(repo):
    (repo / "gatejigi.toml").write_text(config(migrate=FAIL))
    publish(repo)
    (repo / "app/code.py").write_text("x = 1\n")
    result = judge(repo)
    assert result.passed
    assert not [i for i in (*result.failures, *result.acks, *result.warnings) if "DB" in i]
    assert "db-migrate" not in read_evidence(repo, tree_hash(repo)).results


def test_a_migration_needs_its_checks_and_a_review_section(repo):
    migration(repo, "V2__b.sql")
    assert any("DB 경로 변경" in f and "WORK.md 없음" in f for f in judge(repo).failures)
    workdoc(repo, review="")
    assert any("'## DB 검토' 절" in f for f in judge(repo).failures)
    workdoc(repo, review="## DB 검토\n\n## 결과\n\n- 끝\n")  # an empty section says nothing
    assert any("'## DB 검토' 절" in f for f in judge(repo).failures)
    workdoc(repo)
    assert judge(repo).passed


def test_a_failing_migration_check_fails_the_gate(repo):
    (repo / "gatejigi.toml").write_text(config(migrate=FAIL))
    publish(repo)
    migration(repo, "V2__b.sql")
    workdoc(repo)
    assert any(f.startswith("db-migrate: failed") for f in judge(repo).failures)


def test_evidence_without_the_database_checks_is_not_enough(repo):
    migration(repo, "V2__b.sql")
    workdoc(repo)
    criteria = load_criteria(repo)
    run_verify(repo, criteria, only=["static", "unit", "secrets", "conflicts", "skills"])
    failures = evaluate(repo, criteria, branch="feat/x", ci=False).failures
    assert any(f.startswith("db-migrate: 실행되지 않음") for f in failures)


def test_paths_without_checks_fail_when_the_database_changes(repo):
    text = config().replace('checks = ["db-migrate"]', "checks = []")
    (repo / "gatejigi.toml").write_text(text)
    publish(repo)
    migration(repo, "V2__b.sql")
    workdoc(repo)
    assert any("실행할 DB 검사가 없음" in f for f in judge(repo).failures)


@pytest.mark.parametrize("name", ["V1__again.sql", "V01__again.sql", "V1.0__again.sql"])
def test_one_number_twice_fails(repo, name):
    migration(repo, name)
    workdoc(repo)
    assert any("마이그레이션 버전 1 중복" in f for f in judge(repo).failures)


def test_a_number_the_base_gained_meanwhile_fails(repo):
    run(repo, "checkout", "-q", "-b", "feat/x")
    migration(repo, "V2__mine.sql")
    workdoc(repo)
    commit(repo)
    run(repo, "checkout", "-q", "main")
    migration(repo, "V2__theirs.sql")
    publish(repo)
    run(repo, "checkout", "-q", "feat/x")
    (failure,) = [f for f in judge(repo).failures if "중복" in f]
    assert "V2__mine.sql" in failure and "V2__theirs.sql (base)" in failure


def test_renaming_a_migration_or_reusing_a_number_in_another_folder_is_not_a_duplicate(repo):
    run(repo, "mv", f"{MIGRATIONS}/V1__init.sql", f"{MIGRATIONS}/V1__start.sql")
    (repo / "other/db/migration").mkdir(parents=True)
    (repo / "other/db/migration/V1__init.sql").write_text("select 1;\n")
    migration(repo, "R__views.sql")
    workdoc(repo)
    assert judge(repo).passed


def test_open_high_findings_ask_for_a_person_and_settled_ones_do_not(repo):
    migration(repo, "V2__b.sql")
    workdoc(repo, "## DB 검토\n\n- [ ] HIGH: a.py:3 상한 없는 조회\n- [x] HIGH: a.py:9 N+1\n")
    result = judge(repo)
    high = [a for a in result.acks if "HIGH 미해결" in a]
    assert result.passed and len(high) == 1 and "a.py:3" in high[0]
    workdoc(repo, "## DB 검토\n\n- HIGH: a.py:3 상한 없는 조회\n")
    assert any("로 표시" in f for f in judge(repo).failures)


def query_report(folder, level):
    place = {"artifactLocation": {"uri": "app/code.py"}, "region": {"startLine": 1}}
    found = {"ruleId": "slow", "level": level, "message": {"text": "m"}}
    found["locations"] = [{"physicalLocation": place}]
    body = {"tool": {"driver": {"name": "t"}}, "results": [found]}
    path = folder / "r.sarif"
    path.write_text(json.dumps({"version": "2.1.0", "runs": [body]}))
    return json.dumps([sys.executable, "-c", COPY, str(path), "{sarif}"])


def test_slow_queries_fail_and_lesser_findings_ask_for_a_person(repo, tmp_path_factory):
    folder = tmp_path_factory.mktemp("scan")
    (repo / "app/code.py").write_text("x = 1\n")
    (repo / "gatejigi.toml").write_text(config(query=query_report(folder, "error")))
    publish(repo)
    migration(repo, "V2__b.sql")
    workdoc(repo)
    assert any(f.startswith("db-query: failed") for f in judge(repo).failures)
    query_report(folder, "warning")
    result = judge(repo)
    assert result.passed and any("db-query: 새 지적 slow" in a for a in result.acks)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ('[db]\npaths = ["a"]\nchecks = ["none"]', "없음"),
        ('[db]\npaths = ["a"]\nchecks = ["unit"]', "넣을 수 없는"),
        ('[db]\nchecks = ["db-migrate"]', "db.paths 필요"),
        ('[db]\nversion = "V.*"', "그룹 필요"),
        ('[db]\nversion = "("', "정규식 오류"),
    ],
)
def test_bad_database_settings_are_refused(extra, message):
    with pytest.raises(GatejigiError, match=message):
        parse_config(config(db=False) + "\n" + extra)


def test_loosening_the_database_settings_is_shown():
    judged = parse_config(config())
    notes = find_config_weakening(judged, parse_config(config(db=False)))
    assert any("DB 경로 삭제" in n for n in notes) and any("DB 검사 삭제" in n for n in notes)
    notes = find_config_weakening(parse_config(config(db=False)), judged)
    assert any("DB 변경 때만 실행: db-migrate" in n for n in notes)
