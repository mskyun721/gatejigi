---
type: feat
risk: high
risk_reason: gate 판정 로직(core)과 보안 점검(security), 기본 규칙·프로필 변경
base: origin/main
---
## 목표

- 에이전트가 읽는 스킬·hook·subagent 파일에 숨은 지시와 위험한 실행이 들어오는 경로를 기계로 점검
- 원문 그대로 들인 외부 스킬의 출처·검토 기록과 실제 내용의 일치를 강제
- 의존성 변경이 고정된 버전과 잠금 파일, 사람 확인을 거치도록 함
- `risk: high` 작업에 저장소 위협 모델과 변경분 오용 사례를 요구

## 범위 / 비범위

- 범위: `gatejigi skill vet|hash|check`, 내장 검사 `skills` 와 `[[vet.allow]]` 예외, `vendor/skills.lock` 대조, 의존성 변경 규칙과 프로필 `[dependencies]`, `THREAT-MODEL.md` 틀과 gate 요구, doctor 점검, 판정 상태 미완과 `gate --format json`, CI 요약 표·주석, 보안 통제 제거 감지와 프로필 `[security]`, 비슷한 프로젝트 검토·영역별 도구 검토 문서와 설계 반영, 버전 0.5.0
- 비범위: 스캐너 연결(Semgrep·OSV-Scanner·Trivy), 새 버전 경과 일수 경고, 패키지 실존 확인, 증거 등급(`attacker` 스킬, P5), 지정 검토자 승인 확인, 외부 점검기 후보 비교, 검토에서 채택한 나머지 항목(지적 지문과 기준선, git hook 관리 도구 연동, guard 규칙 묶음, 작업 종료 단계 hook, 완료 조건의 테스트 실존 확인)

## 완료 조건

- 악성 문장·명령이 `high` 로 탐지 — `tests/test_vet.py::test_malicious_text_is_high`
- 위험할 수 있는 내용은 `review` — `tests/test_vet.py::test_risky_text_needs_review`
- 평범한 본문과 함께 배포하는 스킬은 지적 없음 — `tests/test_vet.py::test_ordinary_text_is_left_alone`, `test_every_shipped_skill_passes`
- 스크립트·바이너리·링크 목록 출력, 링크는 따라가지 않음 — `tests/test_vet.py::test_scripts_binaries_and_links_are_listed`, `test_linked_directory_is_not_followed`
- 출력에 숨은 문자가 그대로 나가지 않음 — `tests/test_vet.py::test_excerpt_never_carries_hidden_characters`
- 변경된 스킬의 `high` 는 gate 실패, `review` 는 사람 확인 — `tests/test_vet.py::test_changed_skill_with_a_high_finding_fails_the_gate`, `test_changed_skill_with_review_findings_passes_with_a_human_look`
- 점검 경로 추가와 예외는 base 에 병합된 뒤 적용 — `tests/test_vet.py::test_project_can_add_vet_paths_but_only_from_the_base`, `test_accepting_a_finding_takes_effect_only_once_merged`, `test_accepted_finding_is_dropped_until_it_expires`
- 모든 호스트의 스킬 위치가 점검 경로에 포함 — `tests/test_vet.py::test_every_host_skill_location_is_vetted`
- 기록 없는 외부 스킬, 달라진 내용, 빠진 필드는 문제로 보고되고 gate 실패 — `tests/test_skills_lock.py::test_vendored_skill_without_a_record_is_a_problem`, `test_changed_content_no_longer_matches`, `test_added_file_no_longer_matches`, `test_incomplete_record_is_a_problem`, `test_gate_fails_when_lock_and_files_disagree`
- 추가된 줄의 범위 지정 버전과 잠금 파일 없는 의존성 변경은 실패, 의존성 파일 변경은 사람 확인 — `tests/test_deps.py::test_unpinned_version_on_an_added_line_fails`, `test_dependency_change_without_any_lock_file_fails`, `test_changing_a_dependency_file_needs_a_human_look`
- 이미 있던 범위 지정 버전과 무관한 변경은 판정하지 않음 — `tests/test_deps.py::test_unpinned_version_that_was_already_there_is_left_alone`, `test_other_changes_say_nothing_about_dependencies`
- 의존성 패턴은 base 기준 — `tests/test_deps.py::test_patterns_come_from_the_base`
- `risk: high` 는 채워진 위협 모델과 오용 사례 3개 필요, `low` 는 불필요 — `tests/test_threat_model.py::test_high_risk_work_without_a_threat_model_fails`, `test_the_empty_frame_is_not_a_threat_model`, `test_high_risk_work_needs_three_misuse_cases`, `test_low_risk_work_needs_neither`
- 위협 모델은 base 의 것으로 판정, 첫 도입만 현재 파일 — `tests/test_threat_model.py::test_the_threat_model_on_the_base_is_the_one_that_counts`, `test_a_filled_threat_model_added_with_the_change_is_a_first_introduction`
- 실행하지 못한 보안 검사는 로컬에서 미완, CI 에서 실패. 실패가 미완보다 우선 — `tests/test_gate.py::test_blocked_security_check_is_incomplete_locally_and_fails_in_ci`, `test_a_failure_outranks_a_check_that_could_not_run`
- 미완은 종료 코드 2, push 는 통과. JSON 출력에 판정과 종료 코드 — `tests/test_gate_cli.py::test_gate_that_could_not_decide_exits_2_and_push_still_goes_through`, `test_gate_json_carries_the_verdict_and_exit_code`
- CI 요약은 표, 실패는 주석 — `tests/test_gate_cli.py::test_ci_summary_is_a_table_and_failures_are_annotated`
- 인가 표시 삭제, 전체 허용 추가, 통제가 있던 파일 삭제는 사람 확인 — `tests/test_security_weakening.py::test_removed_authorization_needs_a_look`, `test_opening_a_route_to_everyone_needs_a_look`, `test_deleting_a_file_with_controls_needs_a_look`
- 통제 추가와 테스트 파일 변경은 신호 없음. 패턴을 고쳐도 이전 패턴으로 판정 — `tests/test_security_weakening.py::test_adding_controls_and_changing_tests_raise_nothing`, `test_changed_security_patterns_are_judged_by_the_old_ones`

## 위협 모델

- 스킬 본문에 숨은 문자나 "앞선 지시 무시" 문장을 넣어 에이전트를 조종 → `skills` 검사가 `high` 로 실패 (`test_malicious_text_is_high`). 규칙은 패키지 데이터라 프로젝트에서 끌 수 없음
- 같은 변경에서 `[[vet.allow]]` 나 점검 경로를 고쳐 지적을 숨김 → 설정은 base 에서 읽고 예외 추가는 사람 확인 항목으로 출력 (`test_accepting_a_finding_takes_effect_only_once_merged`)
- 검토 기록을 둔 외부 스킬의 내용만 몰래 바꿈 → 내용 해시(파일 이름·실행 비트·바이트) 불일치로 실패 (`test_changed_content_no_longer_matches`, `test_added_file_no_longer_matches`). 기록 파일 변경은 판정 기준 변경으로 출력
- 점검 출력에 제어 문자를 실어 터미널·로그를 읽는 에이전트를 조종 → 발췌는 출력 가능한 문자만 (`test_excerpt_never_carries_hidden_characters`)
- 에이전트가 범위 지정 버전이나 잠금 없는 의존성을 추가해 검증되지 않은 버전이 설치됨 → gate 실패 (`test_unpinned_version_on_an_added_line_fails`, `test_dependency_change_without_any_lock_file_fails`)
- 빈 틀이나 같은 변경에서 고친 위협 모델로 `risk: high` 를 통과 → 빈 틀은 불인정, base 에 채워진 파일이 있으면 그것으로 판정 (`test_the_empty_frame_is_not_a_threat_model`, `test_the_threat_model_on_the_base_is_the_one_that_counts`)
- 에이전트가 인가 표시를 지우거나 전체 허용으로 바꿔 테스트를 통과시킴 → 보안 통제 표현 감소·해제 표현 추가를 사람 확인 항목으로 출력. 패턴은 base 에서 읽음 (`test_removed_authorization_needs_a_look`, `test_changed_security_patterns_are_judged_by_the_old_ones`)
- 스캐너를 지우거나 실행 경로에서 빼 보안 검사 없이 "통과" 표시를 얻음 → 판정이 미완으로 표시되고 CI 에서는 실패 (`test_blocked_security_check_is_incomplete_locally_and_fails_in_ci`)
- 남는 위험: 정규식 기반이라 바꿔 쓴 문장·다른 언어·실행 시 동작은 잡지 못함. 오용 사례는 개수만 세고 내용은 사람이 검토. 잠금 파일은 존재만 확인하고 갱신 여부는 보지 않음. 해시에 그룹·기타 실행 비트는 반영되지 않음

## 결정

- 점검기는 외부 후보를 들이지 않고 자체 규칙(`templates/defaults/vet.toml`). 의존성 없는 패키지 유지와 한국어 문장 규칙이 필요했기 때문. 후보 비교는 하지 않음
- 지적은 `high`(실패)와 `review`(사람 확인) 둘. 정상 스킬도 네트워크·셸을 쓰므로 그 부류는 실패로 두지 않음
- `skills` 는 변경된 파일만 점검. 기존 파일의 지적으로 무관한 작업이 막히지 않게 함. 전체 점검은 `gatejigi skill vet <폴더>`
- 의존성 규칙은 검사가 아니라 gate 판정에 둠. 실행할 도구가 없고 diff 만으로 판정 가능
- 미완은 push 를 막지 않음. 스캐너 없는 개발 환경에서도 작업할 수 있게 둔 기존 결정을 유지하고, 표시만 통과와 구분
- 보안 통제 신호는 실패가 아니라 사람 확인. 정당한 리팩토링과 구분할 수 없음
- 비슷한 프로젝트 검토의 채택·보류·제외는 `docs/research/similar-projects-review.md`, 영역별 도구 검토는 `docs/research/similar-tools-by-area-review.md`. 영역별 검토의 채택 항목은 이 작업에서 구현하지 않음
- 위협 모델 첫 도입은 현재 파일로 판정하고 사람 확인으로 알림. base 에 없으면 판정할 기준이 없기 때문

## 결과

- 저장소 자신에 적용: `THREAT-MODEL.md` 작성, 버전 0.5.0
- 기존 사용자 영향: `risk: high` 작업은 `THREAT-MODEL.md` 와 `WORK.md` 의 위협 모델 절이 필요. 의존성 파일을 바꾸는 저장소는 잠금 파일 필요. `vendor/skills/` 를 쓰는 저장소는 `vendor/skills.lock` 필요. 스캐너가 없는 로컬에서 `gatejigi gate` 종료 코드가 0 에서 2 로 바뀜
