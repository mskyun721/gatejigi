import json

import pytest

from gatejigi.core.evidence import (
    CheckResult,
    Evidence,
    append_run,
    evidence_path,
    read_evidence,
    write_evidence,
)
from gatejigi.errors import GatejigiError

TREE = "a" * 40


def sample(status="passed"):
    result = CheckResult("unit", status, "h1", 1200, {"tests": 3}, None, "")
    return Evidence(TREE, "0.1.0", {"unit": result})


def test_round_trip(project):
    path = write_evidence(project, sample())
    assert path == evidence_path(project, TREE)
    assert path.relative_to(project.resolve()).as_posix() == f".gatejigi/evidence/{TREE}.json"
    assert read_evidence(project, TREE) == sample()


def test_missing_evidence_is_none(project):
    assert read_evidence(project, TREE) is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda raw: raw.update(tree="b" * 40),
        lambda raw: raw.update(schema=99),
        lambda raw: raw["checks"]["unit"].update(status="great"),
        lambda raw: raw.pop("checks"),
    ],
)
def test_corrupt_or_mismatched_evidence_is_error(project, mutate):
    path = write_evidence(project, sample())
    raw = json.loads(path.read_text())
    mutate(raw)
    path.write_text(json.dumps(raw))
    with pytest.raises(GatejigiError, match="증거 파일"):
        read_evidence(project, TREE)


def test_not_json_is_error(project):
    path = write_evidence(project, sample())
    path.write_text("{")
    with pytest.raises(GatejigiError, match="증거 파일"):
        read_evidence(project, TREE)


def test_unknown_status_is_rejected_on_write(project):
    with pytest.raises(GatejigiError, match="알 수 없는 검사 상태"):
        write_evidence(project, sample("great"))


def test_append_run_adds_one_line_each_time(project):
    append_run(project, sample(), "fix/login", "2026-01-01T00:00:00+00:00")
    append_run(project, sample("failed"), None, "2026-01-01T00:01:00+00:00")
    lines = (project / ".gatejigi/runs.jsonl").read_text().splitlines()
    assert [json.loads(line)["checks"]["unit"] for line in lines] == ["passed", "failed"]
    assert json.loads(lines[0])["work"] == "fix/login"


def test_evidence_is_not_written_through_symlinked_state_dir(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (project / ".gatejigi").symlink_to(outside, target_is_directory=True)
    with pytest.raises(GatejigiError, match="프로젝트 밖"):
        write_evidence(project, sample())
    with pytest.raises(GatejigiError, match="프로젝트 밖"):
        append_run(project, sample(), None, "t")
    assert list(outside.iterdir()) == []
