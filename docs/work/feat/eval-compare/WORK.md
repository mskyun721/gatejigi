---
type: feat
risk: high
risk_reason: 평가 판정 경로(evals)의 실행·채점 코드 변경
base: origin/main
---
## 목표

- 지침 수정을 채택할지, 지침 문장이 필요한지를 같은 과제의 전후 점수로 판단하게 함

## 범위 / 비범위

- 범위: `gatejigi eval compare`(`--base`, `--drop`), 채점 항목별 통과 횟수, 지침 분량 상한 검사
- 비범위: `src/` 변경의 비교, 문장을 하나씩 자동으로 빼 보는 반복 실행, 항상 로드되는 토큰의 기준값

## 완료 조건

- 두 쪽이 같은 케이스를 받고 비교 대상만 다름 — `tests/test_eval_cli.py::test_compare_runs_the_present_cases_against_both_versions`
- 줄과 폴더를 빼고 비교 — `tests/test_eval_cli.py::test_compare_can_take_lines_out_of_the_present_tree`
- 비교할 수 없는 입력 거부 — `tests/test_eval_cli.py::test_compare_refuses_what_it_cannot_compare`
- "차이 없음"과 "시험 안 됨" 구분 — `tests/test_eval_cli.py::test_no_difference_is_not_the_same_as_not_tested`
- 지침 분량 상한 — `tests/test_repo_rules.py::test_instructions_stay_within_their_line_limits`

## 위협 모델

- 수정한 쪽이 채점기나 과제를 함께 고쳐 점수를 올림 → 두 쪽이 같은 케이스를 쓰므로 한쪽만 유리해지지 않음. 케이스 자체의 변경은 diff 로 검토
- `--drop` 경로로 저장소 밖 파일을 지움 → 내보낸 임시 사본에서만 제거하고 밖을 가리키는 경로는 거부
- 비용이 상한을 넘음 → 첫 쪽에 쓰고 남은 금액만 둘째 쪽에 전달
- 남는 위험: 이전 revision 의 플러그인을 실행하므로 신뢰하는 저장소에서만 사용

## 결정

- 케이스는 두 쪽 모두 현재 것: 과제나 채점기가 바뀌어 생긴 점수 차이를 배제
- 양쪽 만점은 "시험 안 됨": 그 과제가 다루지 않은 규칙을 지우는 근거로 쓰이는 것을 막음
- 참고: coleam00/skills 의 `ablate-ai-layer`(2026-12-28 확인, 설치·실행 안 함). 규칙별 판정과 "시험 안 됨" 구분만 채택

## 결과

- 상태: 구현 완료
- 실제 실행: `--drop skills/plan/SKILL.md:8`, sonnet, 쪽별 3회, 0.69달러. 양쪽 1.00 으로 "시험 안 됨" 판정. 문장은 유지
