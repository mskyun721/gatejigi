---
type: feat
risk: high
risk_reason: gate 판정 로직(core)과 검사 실행 방식 변경
base: origin/main
---
## 목표

- 에이전트가 테스트를 약하게 고쳐 gate 를 통과하는 경로를 사람 확인으로 드러냄
- 버그 수정이 그 버그를 잡는 테스트와 함께 들어오도록 기계로 확인
- 재시도로 통과한 검사를 통과로 취급하지 않음

## 범위 / 비범위

- 범위: 프로필 테스트 패턴, 테스트 약화 감지, 회귀 증명(`gatejigi verify --prove-regression`), flaky 재시도와 격리 목록, 프로필의 규칙 설정 파일 목록, 버전 0.4.0
- 비범위: 기본 대상 프로젝트 적용, Gradle·CI 예시 템플릿, 구조 테스트 도구 선택, 인증·인가 테스트 항목, 정본 점검 절차(스킬), 변경분 커버리지

## 완료 조건

- 테스트 삭제·건너뛰기·단언 감소·억제 주석이 사람 확인 항목으로 출력 — `tests/test_weakening.py::test_deleted_test_function_is_named`, `test_skip_mark_needs_a_look`, `test_fewer_assertions_need_a_look`, `test_suppression_comment_needs_a_look_anywhere`
- 테스트 추가와 파일 이동은 신호 없음 — `tests/test_weakening.py::test_adding_tests_and_code_raises_nothing`, `test_moved_tests_are_not_deleted_tests`
- 기준을 낮추는 설정 변경을 항목별로 출력 — `tests/test_weakening.py::test_config_changes_that_lower_the_bar_are_named`
- 패턴을 고쳐도 이전 패턴으로 판정 — `tests/test_weakening.py::test_changed_test_patterns_need_a_look`
- base 에서 실패하고 현재 통과하는 테스트만 증명으로 인정 — `tests/test_regression.py::test_fix_with_a_test_that_failed_before_is_proven`, `test_test_that_passed_before_proves_nothing`, `test_fix_without_a_test_is_not_proven`
- base 실행은 이전 코드에 새 테스트만 얹음 — `tests/test_regression.py::test_base_runs_only_the_new_tests_on_the_old_code`
- base 에서 빌드되지 않으면 사람 확인 — `tests/test_regression.py::test_base_that_does_not_build_is_blocked_and_left_to_a_person`
- `fix` 작업만 회귀 증명 필수 — `tests/test_regression.py::test_fix_work_needs_the_proof_and_other_work_does_not`
- 재시도 통과는 flaky 로 실패, 격리된 것만 경고 — `tests/test_regression.py::test_passing_on_a_retry_is_flaky_and_fails_the_gate`, `test_quarantined_flaky_check_passes_with_a_warning`, `test_quarantine_does_not_excuse_a_plain_failure`

## 위협 모델

- 에이전트가 테스트를 지우거나 건너뛰게 해 검사를 통과 → 약화 신호를 사람 확인 항목으로 출력. 신호 판정에 쓰는 패턴과 설정은 base 에서 읽음
- 같은 변경에서 패턴·격리 목록·재시도를 고쳐 신호를 숨김 → 이전 기준으로 판정하고 설정 변경 자체를 항목으로 출력
- 항상 통과하는 테스트를 추가해 회귀 증명을 흉내 냄 → base 에서 실패해야만 인정
- 회귀 증명 명령이 임시 폴더 밖에 씀 → 경로는 프로젝트 기준으로만 풀어 임시 폴더 안에 기록. 명령 자체는 다른 검사와 같은 신뢰 수준(base 의 설정)
- 남는 위험: 정규식 기반이라 단언을 의미 없는 단언으로 바꾸는 것은 잡지 못함. `build_argv` 가 없으면 컴파일 실패가 회귀 증명으로 보임. 로컬 증거는 위조 가능하며 CI 가 다시 실행

## 결정

- 약화 신호는 실패가 아니라 사람 확인. 정당한 테스트 정리와 구분할 수 없기 때문
- 회귀 증명은 파일 단위, flaky 는 검사 단위. 도구별 출력·선택 문법을 코드에 넣지 않기 위함
- base 실행은 임시 폴더. 사용자 저장소의 worktree 목록과 작업 트리를 건드리지 않음
- `fix` 작업에 `[checks.regression]` 이 없으면 실패. 필수 자리(`static`, `unit`)와 같은 취급

## 결과

- 저장소 자신에 적용: `[checks.regression]` 추가
- 독립 검토 지적 반영: 옮기면서 비운 테스트, 공통 조상 없는 이력, 심볼릭 링크 테스트, 건너뛰기 표현과 테스트 실행 설정 파일 보강, 다른 base 의 증명 재사용, 파일·폴더 종류 변경, 느린 정규식
- 저장소 자신의 위험 경로에 `templates/profiles/**` 추가. 패턴이 작업 트리의 패키지 데이터에서 읽히는 자기 적용 사례 대응
- 기존 사용자 영향: `fix/` 브랜치는 `[checks.regression]` 을 정의해야 통과
