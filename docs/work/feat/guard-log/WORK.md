---
type: feat
risk: high
risk_reason: guard 판정 경로(security)와 호스트 hook 해석(hosts) 변경
base: origin/main
---
## 목표

- 규칙마다 얼마나 걸리고 사람이 어떻게 답하는지 세어, 규칙을 더하거나 조정할 근거 확보

## 범위 / 비범위

- 범위: `observe` 동작, 판정 기록, 확인 요청의 결과, `gatejigi report` 의 규칙별 횟수
- 비범위: 기본 규칙을 낮추는 설정, 규칙의 자동 승격·강등, claude 외 호스트의 응답 기록

## 완료 조건

- 관찰 규칙이 실행을 막지 않고 기록됨 — `tests/test_guard_log.py::test_an_observed_command_runs_and_is_recorded`
- 규칙별 걸린 횟수와 결과를 한 명령으로 조회 — `tests/test_guard_log.py::test_answers_are_filled_in_when_the_turn_ends`

## 위협 모델

- 관찰 규칙을 더해 기존 차단을 약하게 함 → 관찰은 판정에 들어가지 않음 — `tests/test_guard_log.py::test_observing_never_weakens_another_rule`
- 명령이나 경로에 든 비밀값이 기록에 남음 → 규칙 ID 와 판정만 기록 — `tests/test_guard_log.py::test_the_record_holds_no_command_or_path`
- 기록 실패를 일으켜 차단을 피함 → 판정 뒤에 기록하고 실패를 무시 — `tests/test_guard_log.py::test_a_failing_record_does_not_change_the_decision`
- 기록 파일에 제어 문자를 넣어 터미널 출력을 조작 → 출력 가능한 문자만 남김 — `tests/test_guard_log.py::test_control_characters_in_the_log_do_not_reach_the_terminal`
- 남는 위험: 기록은 로컬 파일이라 에이전트가 고칠 수 있음. 판정에 쓰지 않고 참고로만 사용

## 결정

- 응답은 새 hook 없이 턴 종료 hook 에서 채움: 도구 호출마다 실행되는 hook 을 늘리지 않음
- "승인" 이 아니라 "실행" 으로 표시: 승인 생략 모드에서는 묻지 않고 실행될 수 있음. "사용자 거부" 가 아니라 "승인 안 됨": 비대화형 실행은 물을 사람이 없어 거부됨

## 결과

- 상태: 구현 완료
- 실제 호스트 확인: 비대화형 세션에서 관찰, 확인, 거부가 하나씩 기록되고 응답이 채워짐 (claude, 2026-12-29)
- 남은 것: 사람이 직접 승인하거나 거부한 대화형 세션은 확인하지 않음
