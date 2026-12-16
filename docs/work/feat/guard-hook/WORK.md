---
type: feat
risk: high
risk_reason: 에이전트 실행 보안 규칙(security)과 호스트에 등록되는 hook 추가
base: origin/main
---
## 목표

- 호스트가 도구를 실행하기 직전에 비밀 파일 접근·위험 명령을 막거나 사용자 확인으로 넘기는 guard hook 제공
- push·PR·배포 명령 앞에서 gate 를 실행해 git hook 보다 이른 피드백 제공

## 범위 / 비범위

- 범위: 규칙 데이터와 판별 로직, `gatejigi hook guard`, 호스트 설정 등록·제거, `gatejigi doctor` 점검, 프로젝트 규칙 추가(`[guard]`), 버전 0.3.0
- 지원 호스트: Claude Code, Copilot CLI
- 비범위: 권장 deny 규칙 제안, 승인 생략 모드 점검, guard hook 이 확인되지 않은 호스트(Codex, Gemini CLI), 기존 설정 파일 자동 병합

## 완료 조건

- 비밀 파일 읽기·쓰기와 내려받은 스크립트 실행 거부 — `tests/test_guard.py::test_secret_access_and_piped_downloads_are_denied`
- push·PR·배포 명령은 gate 대상 — `tests/test_guard.py::test_push_pr_and_deploy_run_the_gate`
- 위험 명령·우회 옵션·기준 파일 수정은 사용자 확인 — `tests/test_guard.py::test_destructive_and_bypassing_commands_need_confirmation`
- 일상 명령에는 관여하지 않음 — `tests/test_guard.py::test_ordinary_commands_pass`
- 증거 없는 push 는 gate 출력과 함께 거부 — `tests/test_guard_cli.py::test_push_without_evidence_is_denied_with_the_gate_output`
- 읽지 못한 입력과 잘못된 규칙은 거부 — `tests/test_guard_cli.py::test_unreadable_input_is_denied`
- `gatejigi` 를 실행하지 못하면 등록된 명령이 호출을 막음 — `tests/test_guard_cli.py::test_shipped_hook_blocks_when_the_guard_cannot_run`
- Copilot CLI 가 보내는 입력 형태를 판별 — `tests/test_guard_cli.py::test_events_from_the_second_host_are_understood`
- 설정 파일 하나로 두 호스트에 등록 — `tests/test_guard_cli.py::test_one_settings_file_serves_every_host_that_reads_it`
- 기존 호스트 설정 파일은 건드리지 않음 — `tests/test_guard_cli.py::test_setup_leaves_existing_settings_alone`

## 위협 모델

- 에이전트가 비밀 파일을 읽어 대화·로그로 유출 → 파일 도구와 셸 명령 양쪽에서 경로를 확인해 거부. 심볼릭 링크는 실제 경로까지 확인
- 외부 입력의 지시문에 따라 받아 온 스크립트를 실행 → 내려받기와 실행기가 이어진 명령을 거부
- 에이전트가 판정 기준이나 hook 을 고쳐 검사를 약화 → 기준 파일·hook·호스트 설정 수정과 hook 우회 옵션을 사용자 확인으로 전환
- guard 자체의 오류로 검사 없이 통과 → 판별 실패는 거부, 허용 판정은 내보내지 않음
- 프로젝트 설정으로 기본 규칙 제거 → `[guard]` 는 규칙 추가만 가능
- 남는 위험: 변수 확장·glob·스크립트 안에 숨긴 명령은 판별하지 못함. 최종 강제는 git hook 과 CI

## 결정

- 판별 로직은 패키지 안에 두고 `hooks/` 에는 등록 설정만 둠. 플러그인과 프로젝트 설정이 같은 파일을 사용
- 호스트 설정 파일은 없을 때만 만들고, 있으면 직접 추가하도록 안내. 사용자 소유 파일을 자동으로 고치지 않기 위함
- 도구 종류는 이름이 아니라 입력 형태(명령, 경로, 쓰기 내용)로 구분
- 명령은 따옴표를 해석해 인자 단위로 판별. 커밋 메시지 같은 문장에 반응하지 않기 위함
- `gatejigi.toml` 이 없는 프로젝트의 push 는 gate 없이 사용자 확인만 거침

## 결과

- Claude Code 2.1.332 의 비대화 실행에서 비밀 파일을 읽는 명령이 거부되는 것을 확인
- Copilot CLI 1.0.102 의 비대화 실행(`--trust-folder`)에서 비밀 파일을 읽는 명령, 파일 보기, 파일 생성이 거부되는 것을 확인
- 독립 검토 지적 반영: 리다이렉션·줄 이음·실행 도구 옵션 뒤의 명령 판별, 검색 패턴·문장·here-document 본문의 오탐 제거, 보호 경로 대소문자와 worktree hook 폴더, 긴 입력 처리
- 남은 것: 권장 deny 규칙 제안, 승인 생략 모드 점검
