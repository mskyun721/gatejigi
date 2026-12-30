---
type: feat
risk: low
base: origin/main
---
## 목표

- CI 에서 실패한 검사의 원인을 작업 출력만 보고 확인. 로그 파일은 실행이 끝나면 사라져 경로만으로는 볼 수 없음

## 범위 / 비범위

- 범위: `gatejigi hook ci` 의 로그 출력, 버전 0.26.0
- 비범위: 로그 파일 업로드, `gatejigi verify` 의 출력(로컬에는 파일이 남음), 언어별 테스트 보고서 해석

## 완료 조건

- 실패한 검사의 로그를 판정보다 먼저 출력 — `tests/test_ci_log.py::test_hook_ci_prints_the_log_of_a_failed_check_before_the_verdict`
- 긴 로그는 끝부분과 앞쪽의 실패 줄을 출력 — `tests/test_ci_log.py::test_a_long_log_keeps_its_end_and_the_failure_lines_before_it`
- 로그 안의 workflow 명령이 실행되지 않음 — `tests/test_ci_log.py::test_workflow_commands_in_a_log_are_not_obeyed`
- 비밀 스캔 로그는 출력하지 않음 — `tests/test_ci_log.py::test_the_secret_scan_log_is_never_shown`
- 로그 폴더 밖의 파일은 출력하지 않음 — `tests/test_ci_log.py::test_a_file_outside_the_log_folder_is_not_shown`

## 결정

- 작업 요약이 아닌 작업 출력에 기록: GitHub 이 등록된 비밀값을 가리는 곳
- 실패 줄은 여러 도구가 함께 쓰는 단어로 찾음: 언어별 규칙을 본체에 두지 않음
- 남는 위험: 검사가 출력한 비밀값 중 GitHub 에 등록되지 않은 것은 그대로 보임. README 에 명시

## 결과

- 상태: 구현 완료
