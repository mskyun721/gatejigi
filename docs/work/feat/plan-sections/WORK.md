---
type: feat
risk: high
risk_reason: gate 판정 경로(core) 변경
base: origin/main
---
## 목표

- `WORK.md` 기획 절을 기계가 읽는 형식으로 두고 번호를 대조

## 범위 / 비범위

- 범위: `docs/research/similar-tools-by-area-review.md` 채택 3~5번, `docs/research/similar-projects-review.md` 채택 9번. 요구사항 시나리오, `[확인 필요: ...]` 표기, PR 분할의 선행 표기, 번호 대조 검사, 완료 표시한 요구사항의 테스트 실존 확인, 버전 0.10.0
- 비범위: `plan` 스킬 본문, 시나리오 문장의 내용 검사, `feat` 작업에 기획 절 강제, 완료 조건 절의 테스트 실존 확인

## 완료 조건

- 기획 절이 없으면 검사하지 않음 — `tests/test_plan_section.py::test_document_without_a_planning_section_is_not_checked`
- 시나리오·테스트 계획 누락은 실패 — `test_requirement_needs_a_scenario_and_a_test_plan`
- 없는 번호, 빠진 요구사항은 실패 — `test_numbers_are_cross_checked`
- 선행 순환은 실패 — `test_cycle_in_the_order_of_pull_requests_fails`
- 미답 표기는 사람 확인 — `test_open_question_on_a_requirement_a_pull_request_names_needs_a_person`
- 완료 표시에는 실제 테스트 필요 — `test_done_requirement_must_name_a_test_that_exists`
- gate 연결 — `tests/test_gate.py::test_plan_section_of_the_work_document_is_checked`

## 위협 모델

- 요구사항을 완료로 표시하고 없는 테스트 이름을 적어 통과 → 파일과 이름이 저장소에 있는지 확인 (`test_done_requirement_must_name_a_test_that_exists`)
- 테스트 경로에 `..` 를 넣어 저장소 밖 파일을 읽게 함 → 저장소 안으로 확인된 경로만 읽음 (같은 테스트의 저장소 밖 경로 사례)
- 미답 질문이 남은 요구사항을 PR 분할에 넣어 조용히 구현 → 사람 확인 항목으로 출력 (`test_open_question_on_a_requirement_a_pull_request_names_needs_a_person`)
- 형식을 어긋나게 써서 검사를 건너뜀 → 번호 항목이 없는 기획 절은 경고 (`test_section_without_numbered_requirements_is_said_not_passed_silently`)

## 결정

- 기획 절이 있을 때만 검사: 작은 작업에는 기획을 요구하지 않는 기존 방침 유지
- 번호 문제는 실패, 미답 표기는 사람 확인: 앞은 결정적으로 틀린 것, 뒤는 사람이 판단할 것
- 테스트 실존은 완료 표시한 요구사항에만 확인: 계획 단계에는 테스트가 아직 없음
- 한계: 테스트 이름은 파일 안의 문자열 일치로 확인하므로 주석에만 있어도 통과. 테스트가 그 요구사항을 실제로 확인하는지는 보지 않음

## 결과

- 상태: 구현 완료
