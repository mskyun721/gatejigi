---
type: feat
risk: low
risk_reason:
base: origin/main
---
## 목표

- 기획서를 받은 작업에서 gate 가 대조할 수 있는 구현 계획을 쓰게 하는 `plan` 스킬 추가

## 범위 / 비범위

- 범위: `skills/plan`, 평가 케이스 `plan-points`, 계획 문서용 코드 채점기
- 비범위: `core/plan.py` 의 번호 대조 규칙, 기준선 기록, 다른 모델에서의 측정

## 완료 조건

- 채점기가 올바른 계획을 통과시키고 결함을 하나씩 잡음: `tests/test_eval_cases.py::test_plan_reference_passes_and_each_gap_is_caught`
- `setup` 이 스킬을 설치함: `tests/test_apply.py`
- 스킬 없는 조건보다 3회 평균이 0.15 넘게 높음: 결과 절의 측정값

## 기획

- 출처: 로컬 설계 문서의 기획 스킬 절

### 요구사항

- [x] R1: 기획서를 번호 붙은 요구사항, 시나리오, 테스트 계획, PR 분할로 옮김
  - 시나리오: 항목 7개인 기획서 → 요구사항 7개 이상, 번호 대조 통과
  - 테스트: `tests/test_eval_cases.py::test_plan_reference_passes_and_each_gap_is_caught`
- [x] R2: 빠진 값과 기존 코드와의 충돌을 해당 요구사항에 확인 질문으로 표기
  - 시나리오: 소멸 기간이 없는 기획서 → 기간을 묻는 표기
  - 테스트: `tests/test_eval_cases.py::test_plan_reference_passes_and_each_gap_is_caught`
- [x] R3: 대상 프로젝트에 다른 스킬과 함께 설치됨
  - 시나리오: `gatejigi setup --yes` → 호스트 스킬 위치에 `plan/SKILL.md`
  - 테스트: `tests/test_apply.py`

### PR 분할

- PR1: R1, R2, R3

## 결정

- 짧은 판 채택: 단계별 절차를 적은 긴 판과 점수가 같음(둘 다 1.00)
- 버린 대안: 예외 목록과 조사 절차를 스킬에 나열. 스킬이 없어도 충돌, 빠진 값, 이미 쓴 포인트를 찾아 효과가 확인되지 않음
- 참고: superpowers 7.0.2 `writing-plans`. 문장을 옮기지 않고 새로 작성. 파일별·함수별 작업 목록을 만들게 하는 방식은 채택하지 않음

## 결과

- 측정: sonnet, 조건별 3회, 과제 1개. 스킬 있음 1.00, 스킬 없음 0.80
- 차이 0.20 은 모두 형식 항목(`numbers-agree`, `question-marked`). 내용 항목은 두 조건이 같아 계획의 질이 나아졌다는 근거는 아님
- 짧은 첫 판은 0.93. 보류한 요구사항을 PR 분할에서 빠뜨린 1회가 있어 문장을 고친 뒤 다시 측정함
- 결과를 본 뒤 채점기를 고침: 답을 적어 둔 문장까지 질문으로 세던 것, 적립률 표기를 좁게 찾던 것, 다른 뜻의 "내림" 을 잡던 것. 스킬 없는 조건도 같은 채점기로 다시 채점함(0.70 → 0.80)
- 작은 작업 4종 12회에서 `plan` 이 불리지 않음
- 남은 것: 다른 과제·모델에서의 측정, 기준선 기록
