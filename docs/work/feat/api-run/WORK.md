---
type: feat
risk: high
risk_reason: 모델이 고른 명령과 파일 수정을 실행하는 경로 추가, guard 기본 규칙 변경
base: origin/main
---
## 목표

- CLI 호스트 없이 모델 API 로 개발 작업을 실행 (`gatejigi run`)
- 호스트에서 작업할 때와 같은 guard 규칙과 gate 적용
- 실행마다 모델과 토큰 사용량 기록

## 범위 / 비범위

- 범위: 실행 루프, Claude API 제공자(선택 설치 `gatejigi[api]`), 도구 6종, 도구 호출의 guard 판별, 실행 기록, guard 비밀 파일 목록에 API 인증 폴더 추가, 버전 0.6.0
- 비범위: 다른 벤더 제공자, 명령 실행 격리(sandbox), 대화 압축, subagent 분리, `gatejigi usage` 집계(P6), gatejigi 기능의 HTTP 노출

## 완료 조건

- 도구 결과를 한 메시지로 돌려주고 모델이 끝내면 종료 — `tests/test_run.py::test_tool_results_go_back_in_one_message_and_the_run_ends_on_end_turn`
- 잘리거나 거절된 응답의 도구 호출은 실행하지 않음 — `test_a_reply_that_did_not_end_to_call_tools_runs_none`
- 턴 상한에서 중단 — `test_the_turn_limit_stops_a_run_that_never_ends`
- 비밀 파일은 읽기 거부, 검색에서 제외, 명령으로 읽는 것도 거부 — `test_secret_file_is_refused_to_read_and_skipped_by_search`, `test_command_that_reads_a_secret_file_is_refused`
- 프로젝트 밖 경로와 밖을 가리키는 심볼릭 링크 거부 — `test_paths_outside_the_project_are_refused`, `test_symlink_out_of_the_project_is_refused`
- 기준 파일 수정은 사람 승인 뒤에만 — `test_criteria_file_change_waits_for_a_person`
- 증거 없는 push 는 gate 가 거부 — `test_push_without_evidence_is_refused_by_the_gate`
- 실행 명령에 API 인증 변수 미전달 — `test_command_does_not_see_the_api_credentials`
- 기록에 사용량만 남고 내용은 없음, 실패한 실행도 기록 — `test_record_holds_cost_and_no_content`, `test_failed_run_still_leaves_a_record`
- SDK 없이 실행하면 설치 방법 안내 — `test_run_without_the_sdk_says_how_to_install_it`
- API 응답을 블록 종류로 읽고 다음 요청에 그대로 반환 — `test_api_reply_is_read_by_block_type_and_sent_back_whole`
- API 인증 폴더 읽기 거부 — `tests/test_guard.py::test_model_api_credential_folder_is_secret`

## 위협 모델

- 파일·명령 출력에 숨긴 지시문이 모델을 움직여 비밀 파일을 읽게 함 → 모든 도구 호출에 guard 판별, 비밀 파일 거부, 검색에서 제외
- 모델이 API 인증 값을 명령으로 빼냄 → 실행 명령에 인증 환경 변수 미전달, 인증 파일 폴더를 비밀 파일 목록에 추가
- 프로젝트 밖 파일을 고치거나 심볼릭 링크로 밖을 가리킴 → 실제 경로 기준으로 프로젝트 안인지 확인
- 판정 기준 파일을 고쳐 gate 를 통과 → 기준 파일 수정은 사용자 확인, 비대화 실행에서는 미실행. gate 는 base 의 기준으로 판정
- 검증 없이 push → push·PR·배포 명령은 gate 통과 후 사용자 확인
- 잘린 응답의 반쯤 쓰인 도구 호출 실행 → 도구 호출로 끝난 응답만 실행
- 남는 위험: 명령 실행은 격리되지 않으며 변수 확장·스크립트 안에 숨긴 명령은 판별하지 못함. 프로젝트 밖 쓰기도 명령으로는 가능. 신뢰하지 않는 저장소는 격리 환경 필요

## 결정

- 실행 루프는 직접 작성. 도구 호출마다 승인과 guard 판별이 필요해 SDK 의 자동 루프 대신 수동 루프 사용
- API 호출은 공식 SDK, 선택 설치. 기본 설치의 의존성 0개 유지
- 확인을 생략하는 옵션 없음. 비대화 실행에서 확인 대상은 미실행
- 종료 코드는 실행 결과만 반영. 판정은 `gatejigi gate` 가 담당
- 기본 모델 `claude-opus-5-5`, effort `high`. 안전 분류기 거절 시 서버 측 대체 모델 사용(지원 모델)
- 시스템 지침은 실행 중 바뀌지 않게 두어 프롬프트 캐시 사용

## 결과

- 저장소 자신의 위험 경로에 `src/gatejigi/agent/**` 추가
- 실제 API 호출은 미검증. 이 환경에 인증 정보가 없어 SDK 호출 형태는 설치된 SDK 의 인자 목록과 가짜 SDK 테스트로만 확인
