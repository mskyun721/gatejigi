from gatejigi.core.notes import location
from gatejigi.core.plan import check_plan, parse_plan

PATH = "docs/work/feat/x/WORK.md"
HEAD = "---\ntype: feat\nrisk: low\nrisk_reason:\nbase: origin/main\n---\n## 목표\n\n- 잠금\n\n"
GOOD = (
    HEAD
    + "## 기획\n\n### 요구사항\n\n"
    + "- [ ] R1: 5회 실패 시 계정 잠금 (기획서 2.1)\n"
    + "  - 시나리오: 5회 연속 실패 → 6번째 요청은 423\n"
    + "  - 테스트: 잠금 단위 테스트\n"
    + "- [ ] R2: 잠금은 30분 뒤 풀림\n"
    + "  - 시나리오: 잠금 31분 뒤 로그인 → 200\n"
    + "  - 테스트: 시간 경과 테스트\n\n"
    + "### PR 분할\n\n- PR1: R1\n- PR2: R2 (선행: PR1)\n\n## 결과\n\n- R9: 기획 절 밖\n"
)


def check(root, text):
    failures, acks, warnings = check_plan(root, text, PATH)
    return [str(f) for f in failures], [str(a) for a in acks], [str(w) for w in warnings]


def test_document_without_a_planning_section_is_not_checked(tmp_path):
    assert parse_plan(HEAD) is None
    assert check(tmp_path, HEAD) == ([], [], [])


def test_well_formed_plan_passes_and_reads_only_its_own_section(tmp_path):
    plan = parse_plan(GOOD)
    assert [r.id for r in plan.requirements] == ["R1", "R2"]
    assert [(p.id, p.requirements, p.after) for p in plan.pulls] == [
        ("PR1", ("R1",), ()),
        ("PR2", ("R2",), ("PR1",)),
    ]
    assert check(tmp_path, GOOD) == ([], [], [])


def test_requirement_needs_a_scenario_and_a_test_plan(tmp_path):
    text = GOOD.replace("  - 시나리오: 5회 연속 실패 → 6번째 요청은 423\n", "").replace(
        "  - 테스트: 시간 경과 테스트\n", ""
    )
    failures, _, _ = check_plan(tmp_path, text, PATH)
    assert [str(f) for f in failures] == [
        "R1: 시나리오 없음 (조건 → 기대 결과를 1개 이상)",
        "R2: 테스트 계획 없음",
    ]
    assert location(failures[0]) == (PATH, 15)


def test_numbers_are_cross_checked(tmp_path):
    text = GOOD.replace("- PR2: R2 (선행: PR1)", "- PR2: R7 (선행: PR5)")
    assert check(tmp_path, text)[0] == [
        "R2: 어느 PR 에도 없음",
        "PR2: 없는 요구사항 번호 R7",
        "PR2: 없는 선행 PR PR5",
    ]


def test_cycle_in_the_order_of_pull_requests_fails(tmp_path):
    text = GOOD.replace("- PR1: R1\n", "- PR1: R1 (선행: PR2)\n")
    assert check(tmp_path, text)[0] == ["선행 표기가 순환함: PR1 → PR2 → PR1"]


def test_repeated_number_fails(tmp_path):
    text = GOOD.replace("- [ ] R2:", "- [ ] R1:")
    assert "R1: 번호 중복" in check(tmp_path, text)[0]


def test_open_question_on_a_requirement_a_pull_request_names_needs_a_person(tmp_path):
    text = GOOD.replace("잠금은 30분 뒤 풀림", "잠금은 30분 뒤 풀림 [확인 필요: 해제 주체는?]")
    assert check(tmp_path, text) == ([], ["R2: 확인 필요 표기가 남음 (PR2 이 가리킴)"], [])
    nested = GOOD.replace("→ 200\n", "→ 200\n  - [확인 필요: 관리자 해제는?]\n")
    assert check(tmp_path, nested)[1] == ["R2: 확인 필요 표기가 남음 (PR2 이 가리킴)"]


def test_without_a_split_every_requirement_belongs_to_this_change(tmp_path):
    text = GOOD.split("### PR 분할")[0].replace("R2: 잠금", "R2: [확인 필요: 시간은?] 잠금")
    assert check(tmp_path, text) == ([], ["R2: 확인 필요 표기가 남음"], [])


def test_done_requirement_must_name_a_test_that_exists(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_lock.py").write_text("def test_locks_after_five():\n    assert True\n")
    done = GOOD.replace("- [ ] R1:", "- [x] R1:")
    assert check(tmp_path, done)[0] == [
        "R1: 완료 표시인데 대응 테스트를 찾을 수 없음 (테스트 경로가 적히지 않음)"
    ]
    wrong = done.replace("잠금 단위 테스트", "`tests/test_lock.py::test_missing`")
    assert check(tmp_path, wrong)[0] == [
        "R1: 완료 표시인데 대응 테스트를 찾을 수 없음 (적힌 테스트가 없음)"
    ]
    right = done.replace("잠금 단위 테스트", "`tests/test_lock.py::test_locks_after_five`")
    assert check(tmp_path, right) == ([], [], [])
    outside = done.replace("잠금 단위 테스트", "`../tests/test_lock.py`")
    (tmp_path / "sub").mkdir()
    assert check(tmp_path / "sub", outside)[0]


def test_section_without_numbered_requirements_is_said_not_passed_silently(tmp_path):
    text = HEAD + "## 기획\n\n- 계정 잠금 추가\n"
    assert check(tmp_path, text) == (
        [],
        [],
        ["기획 절에 요구사항 항목(- R1: ...) 없음: 번호 대조를 하지 않음"],
    )


def test_example_inside_a_code_fence_is_not_a_requirement(tmp_path):
    text = HEAD + "## 기획\n\n```markdown\n- R1: 예시\n```\n"
    assert parse_plan(text).requirements == []
