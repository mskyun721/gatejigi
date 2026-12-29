"""Guard rules a project adds in gatejigi.toml: [[guard.rule]]."""

import pytest
from helpers import publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.gate import evaluate
from gatejigi.errors import GatejigiError
from gatejigi.security.guard import check_command, check_path, load_rules

OK = py("pass")
BASE = (
    '[project]\nbase = "origin/main"\n'
    f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n[checks.secrets]\nargv = {OK}\n"
)
RULES = """
[[guard.rule]]
id = "prod-db"
target = "command"
pattern = '\\bpsql\\b.*\\bprod\\b'
action = "deny"
reason = "운영 DB 직접 접속 금지"

[[guard.rule]]
id = "migrations"
target = "path"
pattern = "db/migration/**"
action = "ask"
reason = "적용된 마이그레이션 수정"

[[guard.rule]]
id = "customer-data"
target = "path"
pattern = "data/customers/**"
action = "deny"
reason = "고객 데이터 접근 금지"
"""


def rule(**fields):
    body = {
        "id": "r1",
        "target": "command",
        "pattern": "x",
        "action": "ask",
        "reason": "사유",
        **fields,
    }
    lines = "".join(f'{k} = "{v}"\n' for k, v in body.items() if v is not None)
    return BASE + "[[guard.rule]]\n" + lines


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(BASE + RULES)
    (project / ".gitignore").write_text(".gatejigi/\n")
    publish(project)
    return project


def found(root, command):
    return [(f.action, f.reason) for f in check_command(load_rules(root), root, root, command)]


def test_a_command_rule_refuses_with_its_id_and_reason(repo):
    assert found(repo, "psql -h prod -c 'select 1'") == [
        ("deny", "prod-db: 운영 DB 직접 접속 금지")
    ]
    assert found(repo, "psql -h localhost") == []


def test_a_path_rule_asks_on_write_and_lets_reads_through(repo):
    rules = load_rules(repo)
    path = "db/migration/V1__init.sql"
    assert check_path(rules, repo, repo, path, write=False) == []
    asked = check_path(rules, repo, repo, path, write=True)
    assert [(f.action, f.reason) for f in asked] == [
        ("ask", "migrations: 적용된 마이그레이션 수정")
    ]
    assert found(repo, f"cat {path}") == []
    assert found(repo, f"rm {path}") == [("ask", "migrations: 적용된 마이그레이션 수정")]
    assert found(repo, f"echo x > {path}") == [("ask", "migrations: 적용된 마이그레이션 수정")]


def test_a_deny_path_rule_refuses_reads_and_writes(repo):
    rules = load_rules(repo)
    for write in (False, True):
        refused = check_path(rules, repo, repo, "data/customers/2026.csv", write=write)
        assert [(f.action, f.reason) for f in refused] == [
            ("deny", "customer-data: 고객 데이터 접근 금지")
        ]
    assert found(repo, "cat data/customers/2026.csv")[0][0] == "deny"
    assert check_path(rules, repo, repo, "data/public/a.csv", write=True) == []


def test_default_rules_still_apply_beside_project_rules(repo):
    rules = load_rules(repo)
    assert check_path(rules, repo, repo, ".env", write=False)[0].action == "deny"
    assert check_path(rules, repo, repo, "gatejigi.toml", write=True)[0].action == "ask"


def test_a_rule_dropped_in_the_working_copy_still_applies_from_the_base(repo):
    (repo / "gatejigi.toml").write_text(BASE)
    assert found(repo, "psql -h prod")[0][0] == "deny"


def test_a_rule_added_in_the_working_copy_applies_at_once(repo):
    extra = rule(id="no-drop", pattern="dropdb", action="deny", reason="DB 삭제 금지")
    (repo / "gatejigi.toml").write_text(extra)
    assert found(repo, "dropdb app") == [("deny", "no-drop: DB 삭제 금지")]
    assert found(repo, "psql -h prod")[0][0] == "deny"


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"action": "allow"}, "action 은 ask, deny, observe 중 하나"),
        ({"action": "gate"}, "action 은 ask, deny, observe 중 하나"),
        ({"target": "tool"}, "target 은 command 또는 path"),
        ({"reason": None}, "id, target, pattern, action, reason 필요"),
        ({"id": "a b"}, "영문·숫자"),
        ({"pattern": "("}, "정규식 오류"),
    ],
)
def test_a_malformed_rule_is_an_error(fields, message):
    with pytest.raises(GatejigiError, match=message):
        parse_config(rule(**fields))


def test_a_repeated_id_is_an_error():
    with pytest.raises(GatejigiError, match="id 중복: r1"):
        parse_config(
            rule() + '[[guard.rule]]\nid = "r1"\ntarget = "path"\n'
            'pattern = "a/**"\naction = "ask"\nreason = "x"\n'
        )


def test_added_changed_and_dropped_rules_need_a_human(repo):
    changed = RULES.replace('action = "deny"\nreason = "운영', 'action = "ask"\nreason = "운영')
    changed = changed[: changed.index('[[guard.rule]]\nid = "customer-data"')]
    added = '[[guard.rule]]\nid = "new"\ntarget = "command"\npattern = "x"\n'
    added += 'action = "ask"\nreason = "새 규칙"\n'
    (repo / "gatejigi.toml").write_text(BASE + changed + added)
    criteria = load_criteria(repo)
    run_verify(repo, criteria)
    acks = evaluate(repo, criteria, branch="chore/x", ci=False).acks
    assert "guard 규칙 변경: prod-db (ask, 운영 DB 직접 접속 금지)" in acks
    assert "guard 규칙 추가: new (ask, 새 규칙)" in acks
    assert "guard 규칙 삭제: customer-data" in acks
