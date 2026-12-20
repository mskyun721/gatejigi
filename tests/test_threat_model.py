import pytest
from helpers import publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria
from gatejigi.core.gate import evaluate
from gatejigi.core.workdoc import parse_workdoc
from gatejigi.resources import data_root

OK = py("pass")
CONFIG = (
    '[project]\nbase = "origin/main"\n'
    f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n[checks.secrets]\nargv = {OK}\n"
    '[risk]\npaths = ["**/auth/**"]\n'
)
FRAME = (data_root() / "templates/defaults/THREAT-MODEL.md").read_text(encoding="utf-8")
FILLED = FRAME + "\n- 자산: 세션 토큰\n- 진입점: 로그인 API\n"
THREATS = (
    "## 위협 모델\n- 토큰 재사용 → test_a\n- 타인 자원 조회 → test_b\n- 무차별 대입 → test_c\n"
)


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(CONFIG)
    (project / ".gitignore").write_text(".gatejigi/\n")
    publish(project)
    return project


def risky_change(root, threats=THREATS):
    (root / "src/auth").mkdir(parents=True, exist_ok=True)
    (root / "src/auth/x.py").write_text("y = 1\n")
    doc = root / "docs/work/feat/login/WORK.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(
        f"---\ntype: feat\nrisk: high\nrisk_reason: 인증 경로\nbase: main\n---\n## 목표\n{threats}"
    )


def judge(root):
    criteria = load_criteria(root)
    run_verify(root, criteria)
    return evaluate(root, criteria, branch="feat/login", ci=False)


def has(items, text):
    return any(text in item for item in items)


def test_high_risk_work_without_a_threat_model_fails(repo):
    risky_change(repo)
    assert has(judge(repo).failures, "THREAT-MODEL.md 없음")


def test_the_empty_frame_is_not_a_threat_model(repo):
    risky_change(repo)
    (repo / "THREAT-MODEL.md").write_text(FRAME)
    assert has(judge(repo).failures, "빈 틀 그대로")


def test_a_filled_threat_model_added_with_the_change_is_a_first_introduction(repo):
    risky_change(repo)
    (repo / "THREAT-MODEL.md").write_text(FILLED)
    result = judge(repo)
    assert result.passed, result.failures
    assert has(result.acks, "THREAT-MODEL.md 첫 도입")
    assert has(result.acks, "판정 기준·CI 파일 변경: THREAT-MODEL.md")


def test_the_threat_model_on_the_base_is_the_one_that_counts(repo):
    (repo / "THREAT-MODEL.md").write_text(FILLED)
    publish(repo)
    risky_change(repo)
    (repo / "THREAT-MODEL.md").unlink()  # deleting it in the change does not lower the bar
    result = judge(repo)
    assert result.passed, result.failures
    assert not has(result.acks, "첫 도입")
    assert has(result.acks, "판정 기준·CI 파일 변경: THREAT-MODEL.md")


def test_frame_on_the_base_filled_in_by_the_change_counts_as_first_introduction(repo):
    (repo / "THREAT-MODEL.md").write_text(FRAME)
    publish(repo)
    risky_change(repo)
    (repo / "THREAT-MODEL.md").write_text(FILLED)
    result = judge(repo)
    assert result.passed, result.failures
    assert has(result.acks, "첫 도입")


def test_high_risk_work_needs_three_misuse_cases(repo):
    (repo / "THREAT-MODEL.md").write_text(FILLED)
    publish(repo)
    risky_change(repo, threats="## 위협 모델\n- 하나\n- 둘\n")
    assert has(judge(repo).failures, "오용 사례 3개 이상 필요 (현재 2개)")


def test_low_risk_work_needs_neither(repo):
    (repo / "src").mkdir()
    (repo / "src/app.py").write_text("x = 1\n")
    assert judge(repo).passed


def test_long_threat_model_is_a_warning(repo):
    (repo / "THREAT-MODEL.md").write_text(FILLED + "- 항목\n" * 260)
    publish(repo)
    risky_change(repo)
    result = judge(repo)
    assert result.passed and has(result.warnings, "250줄을 넘음")


@pytest.mark.parametrize(
    ("body", "count"),
    [
        ("## 위협 모델\n- a\n- b\n  - 하위\n* c\n1. d\n## 결정\n- e\n", 4),
        ("## Threat Model\n- a\n", 1),
        ("## 결정\n- a\n- b\n- c\n", 0),
        ("## 위협 모델 메모\n- a\n", 0),
        ("## 위협 모델\n설명만 있음\n", 0),
    ],
)
def test_misuse_cases_are_top_level_items_of_the_threat_section(body, count):
    doc = parse_workdoc(f"---\ntype: feat\nrisk: low\n---\n{body}")
    assert doc.threats == count
