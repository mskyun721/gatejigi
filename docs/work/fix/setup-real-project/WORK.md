---
type: fix
risk: high
risk_reason: 비밀 스캔의 실행 위치, gate 의 chore 줄 수 계산, 새 프로젝트에 놓는 검사 기본값(templates/profiles) 변경. 정적 검사에서 task 하나를 뺌
base: origin/main
---
## 목표

- 실제 Kotlin 프로젝트에 처음 적용하며 드러난 `setup`·`doctor`·`verify`·`gate` 의 문제 수정

## 원인

- 대상 프로젝트의 `.gitignore` 에 `.claude/` 가 있으면 설치한 스킬이 커밋되지 않음. `setup` 은 성공하고 `doctor` 도 알리지 않음
- `kotlin-gradle` 프로필의 정적 검사가 `ktlintCheck` 와 `detekt` 를 함께 호출. 둘 중 하나만 쓰는 프로젝트에서는 없는 task 라 실패
- 비밀 스캔이 임시 폴더의 절대 경로로 실행되어 `.gitleaksignore` 의 프로젝트 경로와 맞지 않음. 잘못 잡힌 항목을 제외할 방법이 없음
- 첫 적용에 lint 기준선 같은 긴 판정 기준 파일이 있으면 `chore` 의 로직 줄 수 상한에 걸림
- 단위 테스트 제한 시간 300초가 통합 테스트를 포함한 실행(약 460초)보다 짧음

## 범위 / 비범위

- 범위: 비밀 스캔의 실행 위치, `doctor` 의 `git-ignored` 항목, 프로필 기본값, 버전 0.23.1
- 비범위: 프로젝트의 lint task 자동 탐지, `.gitignore` 자동 수정

## 완료 조건

- 비밀 스캔을 프로젝트 상대 경로로 실행 — `tests/test_verify.py::test_secret_scanner_gets_paths_relative_to_the_project`
- `chore` 의 판정 기준 파일은 줄 수에서 제외 — `tests/test_gate.py::test_chore_may_add_long_criteria_files_that_are_confirmed_one_by_one`
- 다른 작업 유형은 그대로 — `tests/test_gate.py::test_long_criteria_files_still_need_a_document_outside_chore`
- 무시되는 관리 파일을 경고 — `tests/test_doctor.py::test_managed_files_git_ignores_are_flagged`
- 무시되지 않으면 항목 없음 — `tests/test_doctor.py::test_no_finding_when_nothing_managed_is_ignored`
- 이미 추적 중인 파일은 제외 — `tests/test_doctor.py::test_an_ignored_file_that_is_already_tracked_is_fine`

## 위협 모델

- 제외 목록으로 실제 비밀을 숨김 → `.gitleaksignore` 변경은 gate 가 사람 확인으로 출력. 제외 단위는 파일·규칙·줄
- `chore` 로 판정 기준을 크게 바꿔 통과 → 파일마다 사람 확인으로 출력되고, 판정은 이전 기준으로 수행
- 기본 검사가 줄어 문제를 놓침 → `detekt` 는 유지. 둘 다 쓰는 프로젝트는 주석 안내대로 추가. 이미 적용한 프로젝트의 설정은 바뀌지 않음
- 제한 시간 연장으로 멈춘 테스트를 늦게 발견 → 제한 시간 자체는 유지되어 끝없이 기다리지 않음
- `doctor` 가 파일 이름을 git 명령에 전달 → 셸을 거치지 않고 `--` 뒤 인자로만 전달

## 결정

- 실행 위치 변경은 비밀 스캔에만 적용: 다른 스캐너는 프로젝트 폴더의 도구와 설정을 쓸 수 있음
- `.gitignore` 는 고치지 않고 알리기만 함: 호스트 설정 폴더를 올리지 않는 것이 의도일 수 있음

## 결과

- 상태: 구현 완료
