---
type: feat
risk: high
risk_reason: gate 판정과 설정 해석(core) 변경
base: origin/main
---
## 목표

- 리팩토링에서 새로 쓴 테스트가 변경 전 동작을 실제로 고정하는지 확인

## 범위 / 비범위

- 범위: `gatejigi verify --prove-behavior`, `refactor` 작업의 gate 안내, CI 재실행
- 비범위: 바뀐 파일마다 대응하는 테스트를 찾는 일, 테스트를 바꾸지 않은 리팩토링의 테스트 충분성 판정

## 완료 조건

- 변경 전후 모두 통과하면 확인됨 — `tests/test_behavior.py::test_a_test_that_passes_before_and_after_proves_the_behavior`
- 확인하지 않으면 사람 확인으로 출력하고 실패시키지 않음 — `tests/test_behavior.py::test_without_the_proof_a_person_is_asked_and_nothing_fails`
- 변경 전 코드에서 실패하면 사람에게 넘김 — `tests/test_behavior.py::test_a_test_the_old_code_fails_is_left_to_a_person`
- `refactor` 외 작업에는 영향 없음 — `tests/test_behavior.py::test_only_refactor_work_is_asked`

## 위협 모델

- 다른 base 에서 만든 증거로 통과 → 증거에 base 를 포함해 비교 — `tests/test_behavior.py::test_a_proof_for_another_base_does_not_count`
- 동작을 바꾸고 테스트도 새 동작에 맞춤 → 변경 전 코드에서 실패하므로 사람 확인으로 표시 — `tests/test_behavior.py::test_a_test_the_old_code_fails_is_left_to_a_person`
- 프로젝트가 같은 이름의 검사를 정의해 결과를 덮어씀 → 이름을 예약 — `tests/test_behavior.py::test_the_name_is_reserved`
- 남는 위험: 단언이 약한 테스트도 양쪽에서 통과함. 기대값을 담은 데이터 파일만 바꾼 경우는 확인 대상이 아님

## 결정

- 실패가 아니라 사람 확인: 새 이름이나 위치를 쓰는 테스트는 동작이 같아도 변경 전 코드에서 실패함
- 명령은 `[checks.regression]` 재사용: 바뀐 테스트만 실행하는 같은 명령이라 설정을 늘리지 않음

## 결과

- 상태: 구현 완료
