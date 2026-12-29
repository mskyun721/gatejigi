import pytest
from helpers import py

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria
from gatejigi.core.evidence import read_evidence
from gatejigi.core.git import tree_hash
from gatejigi.errors import GatejigiError


def configure(project, **checks):
    lines = ['[project]\nbase = "HEAD"\n']
    for name, body in checks.items():
        argv, timeout = body if isinstance(body, tuple) else (body, 30)
        lines.append(f"[checks.{name}]\nargv = {argv}\ntimeout_sec = {timeout}\n")
    (project / "gatejigi.toml").write_text("\n".join(lines))
    (project / ".gitignore").write_text(".gatejigi/\nignored.txt\n")
    return load_criteria(project)


OK = py("pass")
FAIL = py("import sys; print('boom'); sys.exit(3)")
NO_SCAN = py("pass")


def test_passing_and_failing_checks_are_recorded(project):
    criteria = configure(project, static=OK, unit=FAIL, secrets=NO_SCAN)
    evidence = run_verify(project, criteria)
    assert evidence.results["static"].status == "passed"
    assert evidence.results["static"].log is None
    assert evidence.results["static"].command_hash == criteria.config.checks["static"].command_hash
    unit = evidence.results["unit"]
    assert unit.status == "failed" and "3" in unit.note
    assert unit.log.startswith(".gatejigi/logs/")
    assert "boom" in (project / unit.log).read_text()
    assert evidence.results["conflicts"].status == "passed"


def test_missing_executable_is_blocked_not_passed(project):
    criteria = configure(project, unit='["no-such-tool-anywhere"]', secrets=NO_SCAN)
    result = run_verify(project, criteria).results["unit"]
    assert result.status == "blocked" and "no-such-tool-anywhere" in result.note


def test_timeout_is_blocked(project):
    slow = (py("import time; time.sleep(5)"), 1)
    criteria = configure(project, unit=slow, secrets=NO_SCAN)
    result = run_verify(project, criteria).results["unit"]
    assert result.status == "blocked" and "시간 초과" in result.note


def test_conflict_markers_fail_the_builtin_check(project):
    criteria = configure(project, secrets=NO_SCAN)
    (project / "a.txt").write_text("<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> branch\n")
    result = run_verify(project, criteria).results["conflicts"]
    assert result.status == "failed" and result.summary == {"files": 1}
    assert "a.txt" in result.note


def test_markdown_rule_line_alone_is_not_a_conflict(project):
    criteria = configure(project, secrets=NO_SCAN)
    (project / "a.md").write_text("Title\n=======\nbody\n")
    assert run_verify(project, criteria).results["conflicts"].status == "passed"


def test_tree_placeholder_scans_a_snapshot_without_ignored_files(project, tmp_path_factory):
    seen = tmp_path_factory.mktemp("seen") / "files.txt"
    scanner = py(
        f"import os, sys; open(r'{seen}', 'w').write(chr(10).join(sorted(os.listdir(sys.argv[1]))))"
    )
    scanner = scanner[:-1] + ', "{tree}"]'
    criteria = configure(project, secrets=scanner)
    (project / "kept.txt").write_text("k\n")
    (project / "ignored.txt").write_text("i\n")
    evidence = run_verify(project, criteria)
    assert evidence.results["secrets"].status == "passed"
    assert (
        evidence.results["secrets"].command_hash == criteria.config.checks["secrets"].command_hash
    )
    names = seen.read_text().splitlines()
    assert "kept.txt" in names and "gatejigi.toml" in names and "ignored.txt" not in names


def test_check_that_modifies_the_tree_writes_no_evidence(project):
    writer = py("open('generated.txt', 'w').write('x')")
    criteria = configure(project, static=writer, secrets=NO_SCAN)
    before = tree_hash(project)
    with pytest.raises(GatejigiError, match="작업 트리를 바꿈"):
        run_verify(project, criteria)
    assert read_evidence(project, before) is None
    assert read_evidence(project, tree_hash(project)) is None


def test_only_reruns_selected_check_and_keeps_the_rest(project, tmp_path_factory):
    flag = tmp_path_factory.mktemp("flag") / "fail"
    flag.write_text("1")
    flaky_cmd = py(f"import os, sys; sys.exit(1 if os.path.exists(r'{flag}') else 0)")
    criteria = configure(project, static=OK, unit=flaky_cmd, secrets=NO_SCAN)
    first = run_verify(project, criteria)
    assert first.results["unit"].status == "failed"
    flag.unlink()
    second = run_verify(project, criteria, only=["unit"])
    assert second.results["unit"].status == "passed"
    assert second.results["static"] == first.results["static"]
    assert set(second.results) == {"conflicts", "secrets", "skills", "static", "unit"}


def test_only_rejects_unknown_check(project):
    criteria = configure(project, secrets=NO_SCAN)
    with pytest.raises(GatejigiError, match="알 수 없는 검사"):
        run_verify(project, criteria, only=["nope"])


def test_evidence_is_stored_under_the_current_tree_hash(project):
    criteria = configure(project, secrets=NO_SCAN)
    evidence = run_verify(project, criteria)
    assert evidence.tree == tree_hash(project)
    assert read_evidence(project, evidence.tree) == evidence


def test_timeout_stops_processes_the_check_started(project, tmp_path_factory):
    import subprocess
    import time

    marker = tmp_path_factory.mktemp("child") / "alive"
    child = f"import time; time.sleep(3); open(r'{marker}', 'w').write('x')"
    parent = py(
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(30)"
    )
    criteria = configure(project, unit=(parent, 1), secrets=NO_SCAN)
    assert run_verify(project, criteria).results["unit"].status == "blocked"
    time.sleep(4)
    assert not marker.exists()
    assert subprocess.run(["true"], check=False).returncode == 0


def test_subdirectory_root_is_rejected(project):
    from gatejigi.core.git import tree_hash as _tree_hash

    sub = project / "svc"
    sub.mkdir()
    (sub / "gatejigi.toml").write_text('[project]\nbase = "HEAD"\n')
    with pytest.raises(GatejigiError, match="저장소 최상위가 아님"):
        _tree_hash(sub)


def test_secret_scanner_gets_paths_relative_to_the_project(project, tmp_path_factory):
    """An ignore list names files by project path, so an absolute snapshot path never matches."""
    seen = tmp_path_factory.mktemp("seen") / "out.txt"
    scanner = py(
        "import os, sys; "
        f"open(r'{seen}', 'w').write(sys.argv[1] + ' ' + str(os.path.exists('.gitleaksignore')))"
    )
    criteria = configure(project, secrets=scanner[:-1] + ', "{tree}"]')
    (project / ".gitleaksignore").write_text("a.txt:generic-api-key:1\n")
    assert run_verify(project, criteria).results["secrets"].status == "passed"
    assert seen.read_text() == ". True"
    assert "gatejigi.toml" in {p.name for p in project.iterdir()}
