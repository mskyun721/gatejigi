import argparse
import json
import sys
from datetime import date

import pytest
from helpers import publish, py, run

from gatejigi.checks.commands import cmd_verify, gate_items
from gatejigi.checks.sarif import parse_sarif
from gatejigi.checks.verify import run_verify
from gatejigi.core.baseline import BASELINE_NAME, load_baseline, parse_baseline
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.evidence import read_evidence
from gatejigi.core.gate import evaluate
from gatejigi.core.git import tree_hash
from gatejigi.core.weakening import find_config_weakening
from gatejigi.errors import GatejigiError

OK = py("pass")
COPY = "import shutil, sys; shutil.copy(sys.argv[1], sys.argv[2]); sys.exit(int(sys.argv[3]))"


def result(rule="py.eval", path="src/app.py", line=2, level="error", **extra):
    location = {"physicalLocation": {"artifactLocation": {"uri": path}}}
    if line:
        location["physicalLocation"]["region"] = {"startLine": line}
    body = {"ruleId": rule, "message": {"text": "secret-looking text"}, "locations": [location]}
    if level:
        body["level"] = level
    return {**body, **extra}


def sarif(*results, rules=(), invocations=()):
    run_body = {"tool": {"driver": {"name": "fake", "rules": list(rules)}}, "results": results}
    if invocations:
        run_body["invocations"] = list(invocations)
    return json.dumps({"version": "2.1.0", "runs": [run_body]})


def scanner(report, exit_code=0):
    return json.dumps([sys.executable, "-c", COPY, str(report), "{sarif}", str(exit_code)])


def config(sast, extra=""):
    parts = ['[project]\nbase = "origin/main"\n']
    for name in ("static", "unit", "secrets"):
        parts.append(f"[checks.{name}]\nargv = {OK}\ntimeout_sec = 30\n")
    parts.append(f"[checks.sast]\nargv = {sast}\ntimeout_sec = 30\n{extra}")
    return "\n".join(parts)


@pytest.fixture
def report(tmp_path_factory):
    """Where the fake scanner's result lives: outside the repository, so not part of the tree."""
    return tmp_path_factory.mktemp("scanner") / "report.sarif"


@pytest.fixture
def repo(project, report):
    run(project, "checkout", "-q", "-b", "main")
    report.write_text(sarif())
    (project / "gatejigi.toml").write_text(config(scanner(report)))
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "src").mkdir()
    (project / "src/app.py").write_text("x = 1\neval(x)\n")
    (project / "tests").mkdir()
    (project / "tests/test_app.py").write_text("def test_a():\n    assert True\n")
    publish(project)
    return project


def verify(root):
    return run_verify(root, load_criteria(root)).results["sast"]


def gate(root, ci=False):
    criteria = load_criteria(root)
    return evaluate(root, criteria, branch="feat/x", ci=ci)


def test_new_high_finding_fails_and_is_recorded_without_its_message(repo, report):
    report.write_text(sarif(result()))
    sast = verify(repo)
    assert sast.status == "failed"
    assert sast.summary["new"] == 1 and sast.summary["blocking"] == 1
    assert "py.eval src/app.py:2" in sast.note
    stored = read_evidence(repo, tree_hash(repo)).results["sast"]
    assert [(f.rule, f.path, f.line, f.severity, f.state) for f in stored.findings] == [
        ("py.eval", "src/app.py", 2, "high", "new")
    ]
    evidence_text = next((repo / ".gatejigi/evidence").iterdir()).read_text()
    assert "secret-looking" not in evidence_text
    assert "secret-looking" not in (repo / sast.log).read_text()


def test_gate_points_each_new_finding_at_its_line(repo, report):
    report.write_text(sarif(result()))
    verify(repo)
    items = [i for i in gate_items(gate(repo)) if i["file"] == "src/app.py"]
    assert items == [
        {
            "kind": "failure",
            "message": "sast: 새 지적 py.eval (high)",
            "file": "src/app.py",
            "line": 2,
        }
    ]


def test_gate_leaves_out_findings_below_the_threshold(repo, report):
    report.write_text(sarif(result(), result("py.style", line=1, level="warning")))
    verify(repo)
    failures = [str(f) for f in gate(repo).failures]
    assert any("py.eval" in f for f in failures)
    assert not any("py.style" in f for f in failures)


def based(uri, base_id, bases):
    body = json.loads(sarif(result(path=uri, line=1)))
    location = body["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
    location["artifactLocation"]["uriBaseId"] = base_id
    body["runs"][0]["originalUriBaseIds"] = bases
    return json.dumps(body)


def test_path_is_joined_to_the_base_the_tool_names(tmp_path):
    root = {"uri": f"{tmp_path.as_uri()}/skills/"}
    prints = set()
    for name in ("a", "b"):
        (tmp_path / "skills" / name).mkdir(parents=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text("same line\n")
        bases = {"ROOT": root, "SKILL": {"uri": f"{name}/", "uriBaseId": "ROOT"}}
        (finding,) = parse_sarif(based("SKILL.md", "SKILL", bases), tmp_path).findings
        assert finding.path == f"skills/{name}/SKILL.md"
        prints.add(finding.fingerprint)
    assert len(prints) == 2  # accepting one in the baseline must not accept the other


@pytest.mark.parametrize(
    "bases",
    [
        {},
        {"SRC": {"description": {"text": "root"}}},
        {"SRC": {"uri": "", "uriBaseId": "SRC"}},
        {"SRC": {"uri": 3}},
        [],
    ],
)
def test_unknown_or_circular_base_is_read_as_the_repository_root(tmp_path, bases):
    (finding,) = parse_sarif(based("src/app.py", "SRC", bases), tmp_path).findings
    assert finding.path == "src/app.py"


def test_finding_below_the_threshold_does_not_fail(repo, report):
    report.write_text(sarif(result(level="warning")))
    sast = verify(repo)
    assert sast.status == "passed" and sast.summary["new"] == 1 and sast.summary["blocking"] == 0


def test_fail_on_lowers_the_threshold(repo, report):
    report.write_text(sarif(result(level="warning")))
    (repo / "gatejigi.toml").write_text(config(scanner(report), 'fail_on = "medium"\n'))
    publish(repo)
    assert verify(repo).status == "failed"


def test_nonzero_exit_with_a_clean_result_passes(repo, report):
    (repo / "gatejigi.toml").write_text(config(scanner(report, exit_code=1)))
    publish(repo)
    assert verify(repo).status == "passed"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("not json", "SARIF 2.1.0 으로 읽을 수 없음"),
        ('{"version": "1.0.0", "runs": []}', "SARIF 2.1.0 으로 읽을 수 없음"),
        (sarif(invocations=[{"executionSuccessful": False}]), "실행 실패를 보고함"),
    ],
)
def test_unusable_result_is_blocked_not_passed(repo, report, content, expected):
    report.write_text(content)
    sast = verify(repo)
    assert sast.status == "blocked" and expected in sast.note


def test_scanner_that_writes_nothing_is_blocked(repo):
    (repo / "gatejigi.toml").write_text(config(py("pass").replace("]", ', "{sarif}"]')))
    publish(repo)
    sast = verify(repo)
    assert sast.status == "blocked" and "SARIF 결과 없음" in sast.note


def test_missing_scanner_leaves_the_verdict_open_locally_and_fails_in_ci(repo):
    (repo / "gatejigi.toml").write_text(config('["no-such-scanner-anywhere", "{sarif}"]'))
    publish(repo)
    assert verify(repo).status == "blocked"
    assert gate(repo).verdict == "incomplete"
    assert gate(repo, ci=True).verdict == "failed"


def baseline_file(root, *fingerprints, **fields):
    entries = [
        {"fingerprint": fp, "rule": "py.eval", "path": "src/app.py", **fields}
        for fp in fingerprints
    ]
    text = json.dumps({"schema": 1, "checks": {"sast": entries}})
    (root / BASELINE_NAME).write_text(text)


def fingerprint_of(repo, report):
    return parse_sarif(report.read_text(), repo).findings[0].fingerprint


def test_finding_in_the_base_baseline_does_not_block_even_after_its_line_moves(repo, report):
    report.write_text(sarif(result()))
    baseline_file(repo, fingerprint_of(repo, report))
    publish(repo)
    assert verify(repo).status == "passed"
    (repo / "src/app.py").write_text("# moved\nx = 1\neval(x)\n")
    report.write_text(sarif(result(line=3)))
    sast = verify(repo)
    assert (
        sast.status == "passed" and sast.summary["known"] == 1 and sast.findings[0].state == "known"
    )
    assert not read_evidence(repo, tree_hash(repo)).results["sast"].findings


def test_baseline_entry_added_by_the_change_needs_a_person(repo, report):
    baseline_file(repo)
    publish(repo)
    report.write_text(sarif(result()))
    baseline_file(repo, fingerprint_of(repo, report))
    sast = verify(repo)
    assert sast.status == "passed" and sast.summary["accepted"] == 1
    outcome = gate(repo)
    assert not [f for f in outcome.failures if f.startswith("sast")]
    assert "sast: 기준선에 새로 넣은 지적 py.eval (high) — 지정 검토자 확인 필요" in outcome.acks
    assert f"판정 기준·CI 파일 변경: {BASELINE_NAME}" in outcome.acks


def test_first_baseline_is_judged_from_the_working_tree_and_said_so(repo, report):
    report.write_text(sarif(result()))
    baseline_file(repo, fingerprint_of(repo, report))
    assert verify(repo).status == "passed"
    assert f"기준선 첫 도입: 현재 파일로 판정함 ({BASELINE_NAME})" in gate(repo).acks


def test_baseline_change_on_base_makes_the_evidence_stale(repo, report):
    report.write_text(sarif(result()))
    verify(repo)
    fingerprint = fingerprint_of(repo, report)
    run(repo, "checkout", "-q", "-b", "other")
    baseline_file(repo, fingerprint)
    publish(repo)
    run(repo, "checkout", "-q", "main")
    assert (
        "sast: 검사 정의 또는 base 가 증거와 다름 (gatejigi verify --only sast)"
        in gate(repo).failures
    )


def test_expired_baseline_entry_no_longer_counts():
    text = json.dumps(
        {
            "schema": 1,
            "checks": {
                "sast": [
                    {"fingerprint": "a", "expires": "2026-01-01"},
                    {"fingerprint": "b", "expires": "2026-12-31"},
                    {"fingerprint": "c"},
                ]
            },
        }
    )
    assert parse_baseline(text, date(2026, 6, 1)) == {"sast": frozenset({"b", "c"})}


@pytest.mark.parametrize(
    "text", ["{", '{"schema": 9, "checks": {}}', '{"schema": 1, "checks": {"a": [{}]}}']
)
def test_unreadable_baseline_is_an_error_not_an_empty_baseline(repo, text):
    (repo / BASELINE_NAME).write_text(text)
    with pytest.raises(GatejigiError, match=BASELINE_NAME):
        load_baseline(repo, None)


def test_write_baseline_records_current_findings_and_keeps_reasons(repo, report, capsys):
    report.write_text(sarif(result(), result(rule="py.exec", line=1)))
    fingerprint = fingerprint_of(repo, report)
    baseline_file(repo, fingerprint, reason="오탐", expires="2099-01-01")
    args = argparse.Namespace(
        root=str(repo),
        base=None,
        only=[],
        prove_regression=False,
        prove_behavior=False,
        write_baseline=True,
    )
    assert cmd_verify(args) == 0
    entries = json.loads((repo / BASELINE_NAME).read_text())["checks"]["sast"]
    assert {e["rule"] for e in entries} == {"py.eval", "py.exec"}
    kept = next(e for e in entries if e["fingerprint"] == fingerprint)
    assert kept["reason"] == "오탐" and kept["expires"] == "2099-01-01"
    assert "2건" in capsys.readouterr().out


def test_absolute_paths_inside_the_snapshot_become_repository_paths(repo, tmp_path_factory):
    tree_dir = tmp_path_factory.mktemp("snapshot")
    text = sarif(result(path=f"file://{tree_dir}/src/app.py"))
    scan = parse_sarif(text, repo, tree_dir)
    assert scan.findings[0].path == "src/app.py"
    assert (
        scan.findings[0].fingerprint == parse_sarif(sarif(result()), repo).findings[0].fingerprint
    )


def test_severity_score_suppression_and_non_findings(repo):
    rules = [{"id": "dep.vuln", "properties": {"security-severity": "9.8"}}]
    text = sarif(
        result(rule="dep.vuln", path="uv.lock", line=None, level=None),
        result(rule="quiet", suppressions=[{"kind": "inSource"}]),
        result(rule="fine", kind="pass"),
        rules=rules,
    )
    scan = parse_sarif(text, repo)
    assert [(f.rule, f.severity, f.line) for f in scan.findings] == [("dep.vuln", "critical", None)]
    assert scan.suppressed == 1


def test_same_finding_twice_in_a_file_keeps_two_fingerprints(repo):
    (repo / "src/app.py").write_text("eval(x)\neval(x)\n")
    scan = parse_sarif(sarif(result(line=1), result(line=2)), repo)
    assert len({f.fingerprint for f in scan.findings}) == 2


def test_fail_on_needs_a_scanner_and_a_known_level():
    with pytest.raises(GatejigiError, match="fail_on"):
        parse_config('[checks.sast]\nargv = ["scan"]\nfail_on = "high"\n')
    with pytest.raises(GatejigiError, match="fail_on"):
        parse_config('[checks.sast]\nargv = ["scan", "{sarif}"]\nfail_on = "severe"\n')


def test_relaxing_or_removing_a_scanner_is_reported():
    judged = parse_config('[checks.sast]\nargv = ["scan", "{sarif}"]\n')
    relaxed = parse_config('[checks.sast]\nargv = ["scan", "{sarif}"]\nfail_on = "critical"\n')
    plain = parse_config('[checks.sast]\nargv = ["scan"]\n')
    assert "차단 기준 완화: sast (high → critical)" in find_config_weakening(judged, relaxed)
    assert "스캐너 결과 판정 삭제: sast" in find_config_weakening(judged, plain)
    assert "검사 삭제: sast" in find_config_weakening(judged, parse_config(""))
