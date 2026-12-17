---
type: feat
risk: high
risk_reason: 호스트 권한 설정을 읽어 보안 상태를 판정하는 점검 추가
base: origin/main
---
## 목표

- guard hook 을 우회해도 남는 1차 방어(호스트 권한 설정)를 사용자가 갖추도록 안내
- 승인 생략 모드처럼 guard hook 의 사용자 확인을 무력화하는 설정을 드러냄

## 범위 / 비범위

- 범위: 권장 deny 규칙 출력(`gatejigi setup`), 적용 여부와 승인 생략 모드 점검(`gatejigi doctor`), 버전 0.3.1
- 비범위: 호스트 설정 파일 자동 수정, sandbox 설정 점검, 승인 설정 위치를 확인하지 못한 호스트(Copilot CLI, Gemini CLI)

## 완료 조건

- 빠진 권장 규칙과 붙여 넣을 내용을 제시 — `tests/test_permissions.py::test_missing_deny_rules_are_reported_with_text_to_paste`
- 프로젝트·로컬·사용자 설정 어디에 있든 적용된 것으로 인정 — `tests/test_permissions.py::test_rules_count_wherever_the_host_reads_them`
- setup 은 규칙을 출력만 하고 설정 파일에 쓰지 않음 — `tests/test_permissions.py::test_setup_prints_the_rules_and_does_not_write_them`
- 승인 생략 모드는 파일 이름과 함께 경고 — `tests/test_permissions.py::test_approval_skipping_is_a_warning_naming_the_file`
- 설치되지 않은 호스트는 점검하지 않음 — `tests/test_permissions.py::test_hosts_that_are_not_installed_are_not_checked`
- 읽지 못한 설정은 없는 것으로 취급 — `tests/test_permissions.py::test_unreadable_settings_are_treated_as_no_settings`

## 위협 모델

- 에이전트가 guard hook 을 우회해 비밀 파일을 읽거나 설정·hook 을 고침 → 호스트 권한 설정의 deny 규칙으로 한 번 더 차단하도록 안내
- 승인 생략 모드에서 guard hook 의 사용자 확인이 묻지 않고 지나감 → doctor 가 설정 파일 이름과 함께 경고
- 점검이 설정 파일을 고쳐 사용자 권한을 바꿈 → 읽기만 하고 쓰지 않음
- 남는 위험: 실행 옵션으로 켠 승인 생략은 드러나지 않음. 경고는 판정에 영향을 주지 않으므로 무시 가능

## 결정

- 규칙은 출력만 하고 적용은 사용자가 수행. 설정 파일은 사용자 소유이고 에이전트가 자신의 권한을 고치는 경로를 만들지 않기 위함
- 설정 형식과 위치는 호스트별 데이터로 두고 setup·doctor 는 호스트 이름을 모름
- 사용자 설정(홈 폴더)까지 읽음. 승인 생략은 주로 사용자 설정에서 켜기 때문
- 테스트는 홈 폴더를 빈 임시 폴더로 바꿔 실행. 개발자 설정이 결과에 섞이지 않게 함

## 결과

- Claude Code 2.1.332 의 비대화 실행에서 권장 규칙과 같은 형식의 deny 규칙이 파일 읽기·수정을 막는 것을 확인
- Codex 의 승인 정책 값은 실제 설정으로 확인하지 못함 (문서 기준)
