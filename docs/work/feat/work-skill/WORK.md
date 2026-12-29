---
type: feat
risk: low
risk_reason:
base: origin/main
---
## 목표

- 에이전트가 스스로 알 수 없는 이 플랫폼의 작업 규칙을 진입 스킬 하나로 전달

## 범위 / 비범위

- 범위: `work` 스킬, 평가 케이스 4개, 채점기 추가
- 비범위: PR 준비·PR 대응·실행 중 진단 절차. 원격 저장소나 실행 중인 프로세스가 필요해 현재 평가 방식으로 측정하지 못함

## 완료 조건

- 채점기가 기준 답안을 통과시키고 틀린 답안을 거름 — `tests/test_eval_cases.py::test_session_reference_passes_and_a_missing_document_is_caught`, `test_fix_reference_passes_and_a_symptom_patch_is_caught`, `test_refactor_reference_passes_and_a_flattened_difference_is_caught`, `test_conflict_reference_passes_and_each_miss_is_caught`

## 결정

- 유형별 절차 문서 미채택: `fix`, `refactor`, 충돌 해결 과제에서 스킬이 없어도 숨긴 테스트를 모두 통과. 적어 줘서 나아지는 점을 확인하지 못함
- `verifier`, `attacker` 미채택: 심어 둔 문제를 에이전트 없이도 거의 모두 찾음(1.00 대 0.95, 다른 과제는 양쪽 1.00)
  - 한계: 새 세션에서 검토만 시킨 과제라, 구현한 세션이 자기 결과를 검토할 때의 치우침은 재지 못함
- 구조 파악 스킬(`learn-project`) 미채택: 작은 프로젝트 하나로 비교한 결과 스킬이 없어도 예외와 배치 규칙을 모두 적음(양쪽 1.00). 큰 저장소에서는 재지 않음
- 구조 설계 스킬(`architect`) 보류: 결과의 좋고 나쁨을 코드로 채점할 방법이 없음
- `gatejigi.toml` 이 있는 프로젝트에서만 불리도록 설명에 명시

## 결과

- 측정: sonnet, 조건별 3회. `work-session-expiry` 에서 형식에 맞는 작업 문서를 스킬 있음 3회, 없음 0회 작성. 점수 1.00 대 0.75
- 처음 채점에는 gate 실행 여부가 있었으나 평가용 sandbox 가 실행을 막아 항목을 뺌(빼기 전 0.83 대 0.50). 뺀 뒤 새로 실행한 점수가 위 값
- `gatejigi.toml` 이 없는 다른 과제 8개 24회에서 스킬이 불리지 않음
- 과제 하나, 모델 하나의 결과. 다른 모델과 과제에서는 재지 않음
- 남은 것: 실제 프로젝트에서 `verify`·`gate` 실행까지 이어지는지 확인
