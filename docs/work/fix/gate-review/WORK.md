---
type: fix
risk: high
risk_reason: 판정 로직(core)의 우회 경로 수정
base: origin/main
---
## 목표

- 독립 검토에서 재현된 gate 우회 경로와 프로젝트 밖 쓰기 수정
- 대상 프로젝트 CI 가 실제 gate 를 실행하도록 버전과 태그 갱신

## 범위 / 비범위

- 범위: 변경 경로·줄 수 계산, base 선택, 관리 파일 제외, 중첩 저장소, 하위 폴더 실행, 검사 이름, push 전 판정, 시간 초과 처리, 버전 0.2.0
- 비범위: guard hook, 하위 폴더 실행 지원, 조건부 필수 검사

## 완료 조건

- 위험 경로 밖으로 옮긴 파일이 위험 변경으로 판정 — `tests/test_gate.py::test_moving_a_file_out_of_a_risk_path_is_still_a_risk_change`
- 손으로 쓴 lock 이 줄 수를 숨기지 못함 — `tests/test_gate.py::test_hand_written_lock_does_not_hide_logic_lines`
- 속성 파일이 줄 수를 0 으로 만들지 못함 — `tests/test_gate.py::test_gitattributes_cannot_zero_the_line_count`
- index 표시로 위험 파일을 숨기지 못함 — `tests/test_gate.py::test_assume_unchanged_flag_cannot_hide_a_risk_file`
- 중첩 저장소는 명확한 오류 — `tests/test_gate.py::test_nested_repository_is_rejected_with_a_clear_message`
- 원격 브랜치가 아닌 base 는 사람 확인 항목 — `tests/test_gate.py::test_committed_change_cannot_pick_its_own_base`
- 검사 이름으로 프로젝트 밖에 쓰지 못함 — `tests/test_config.py::test_check_names_are_restricted`
- 커밋하지 않은 변경이 있으면 push 전 판정 실패 — `tests/test_gate_cli.py::test_pre_push_rejects_uncommitted_changes`
- 시간 초과 시 하위 프로세스 종료 — `tests/test_verify.py::test_timeout_stops_processes_the_check_started`
- 하위 폴더 실행은 한 줄 오류 — `tests/test_gate_cli.py::test_subdirectory_root_is_one_line_error`

## 위협 모델

- 변경이 자신의 비교 기준을 고름 → 원격 브랜치가 아닌 base 와 base 값 변경을 사람 확인 항목으로 출력. PR 의 CI 는 저장소가 정한 base 를 사용
- 변경 경로나 줄 수를 숨김(이름 변경, 속성 파일, index 표시, 위조한 lock, 중첩 저장소) → 스냅샷 tree 비교, 내용 기준 줄 수, 배포 원본 대조, 중첩 저장소 거부
- 설정의 검사 이름으로 프로젝트 밖에 파일 생성 → 이름 형식 제한과 경로 확인

## 결정

- 하위 폴더 실행은 지원하지 않고 거부. 기준 파일과 경로를 저장소 최상위 기준으로 읽기 때문
- 로컬에서 base 를 고르는 문제는 실패가 아니라 사람 확인 항목. 로컬 저장소만 쓰는 경우가 있고 최종 강제는 CI
- push 전 판정은 작업 트리가 HEAD 와 같을 것을 요구. 미추적 파일이 남아 있어도 실패하므로 무시 목록에 넣거나 커밋해야 함

## 결과

- 검토 지적 11건 수정, 회귀 테스트 추가
- 남은 것: guard hook
