---
type: feat
risk: high
risk_reason: guard 판별 경로(security)와 설정 파서(core) 변경
base: origin/main
---
## 목표

- 프로젝트가 식별자와 사유를 붙여 guard 규칙을 추가하는 형식 제공 (`[[guard.rule]]`)
- 프로젝트 규칙을 변경 자신이 낮추지 못하게 base 의 규칙도 함께 적용

## 범위 / 비범위

- 범위: `docs/research/similar-tools-by-area-review.md` 채택 2번. 명령 규칙(정규식), 경로 규칙(glob), 작업 트리와 base 합치기, gate 의 규칙 변경 표시, 버전 0.8.0
- 비범위: DB·컨테이너·클라우드 파괴 명령 묶음, 호스트 플러그인 형식의 규칙 가져오기, 기본 규칙을 끄는 값

## 완료 조건

- 명령 규칙은 식별자와 사유로 거부 — `tests/test_guard_rules.py::test_a_command_rule_refuses_with_its_id_and_reason`
- 경로 `ask` 규칙은 수정만 확인 — `test_a_path_rule_asks_on_write_and_lets_reads_through`
- 경로 `deny` 규칙은 읽기·쓰기 거부 — `test_a_deny_path_rule_refuses_reads_and_writes`
- 기본 규칙 유지 — `test_default_rules_still_apply_beside_project_rules`
- 작업 트리에서 지운 규칙은 base 기준으로 계속 적용 — `test_a_rule_dropped_in_the_working_copy_still_applies_from_the_base`
- 작업 트리에 더한 규칙은 바로 적용 — `test_a_rule_added_in_the_working_copy_applies_at_once`
- 형식 오류와 식별자 중복은 오류 — `test_a_malformed_rule_is_an_error`, `test_a_repeated_id_is_an_error`
- 규칙 추가·변경·삭제는 사람 확인 — `test_added_changed_and_dropped_rules_need_a_human`

## 위협 모델

- 에이전트가 `gatejigi.toml` 에서 규칙을 지워 막힌 명령을 실행 → base 의 규칙을 합쳐 적용, `gatejigi.toml` 수정은 사용자 확인 대상
- 규칙의 동작을 `deny` 에서 `ask` 로 낮춤 → base 의 원래 규칙이 함께 적용되어 거부 유지, gate 가 변경을 사람 확인 항목으로 출력
- 허용을 뜻하는 동작 값으로 기본 규칙을 무력화 → 동작은 `ask`, `deny` 만 허용하고 그 밖의 값은 설정 오류
- 사유 문장에 줄바꿈을 넣어 hook 출력 조작 → 사유의 공백 문자를 한 칸으로 정리
- 잘못된 정규식으로 hook 을 실패시켜 통과 → hook 실패는 거부(기존 동작)

## 결정

- 규칙은 추가만 가능하므로 작업 트리와 base 의 합집합 적용: 새 규칙은 병합 전에도 동작, 삭제는 병합 뒤 반영
- base 의 설정이 읽히지 않으면 작업 트리 규칙만 적용: base 는 이 자리에서 고칠 수 없음
- 경로 규칙의 `deny` 는 비밀 파일과, `ask` 는 기준 파일과 같은 판별 경로 사용
- 기존 `[guard]` 의 `deny`·`confirm` 배열은 유지
- 한계: 명령 규칙은 정규식이므로 표현을 바꾼 명령은 놓침. guard 는 실수 방지 장치이고 최종 강제는 권한 설정과 CI

## 결과

- 상태: 구현 완료
