---
type: feat
risk: high
risk_reason: 검사 판정 경로(core)와 증거 형식 변경
base: origin/main
---
## 목표

- 정적 분석·의존성·설정 스캐너를 SARIF 2.1.0 결과로 연결
- 기존 지적은 기준선에 두고 새 지적만 차단

## 범위 / 비범위

- 범위: `docs/research/similar-tools-by-area-review.md` 채택 8번, `docs/research/similar-projects-review.md` 4.4. `{sarif}` 자리, 지문, 기준선 파일, `fail_on`, `verify --write-baseline`, gate 항목, 증거 스키마 2, 버전 0.9.0
- 비범위: 특정 스캐너의 기본 명령 제공, CI workflow 의 스캐너 설치, 비밀 스캔(`secrets`)의 SARIF 전환, 패키지 실존 확인

## 완료 조건

- 새 지적은 실패, 증거에 문장 없음 — `tests/test_scan.py::test_new_high_finding_fails_and_is_recorded_without_its_message`
- gate 항목에 파일·줄 — `test_gate_points_each_new_finding_at_its_line`
- 하한 미만은 통과, `fail_on` 으로 조정 — `test_finding_below_the_threshold_does_not_fail`, `test_fail_on_lowers_the_threshold`
- 읽을 수 없는 결과와 결과 없음은 `blocked` — `test_unusable_result_is_blocked_not_passed`, `test_scanner_that_writes_nothing_is_blocked`
- 스캐너 없음은 로컬 미완, CI 실패 — `test_missing_scanner_leaves_the_verdict_open_locally_and_fails_in_ci`
- base 기준선의 지적은 줄이 옮겨져도 통과 — `test_finding_in_the_base_baseline_does_not_block_even_after_its_line_moves`
- 변경이 더한 기준선 항목은 사람 확인 — `test_baseline_entry_added_by_the_change_needs_a_person`
- base 의 기준선이 바뀌면 증거 무효 — `test_baseline_change_on_base_makes_the_evidence_stale`
- 만료 항목 제외 — `test_expired_baseline_entry_no_longer_counts`
- 기준선 기록 — `test_write_baseline_records_current_findings_and_keeps_reasons`

## 위협 모델

- 변경이 기준선에 자기 지적을 넣어 차단 회피 → base 에 없는 항목은 사람 확인 항목으로 출력, 기준선 파일 변경도 판정 기준 변경으로 출력 (`test_baseline_entry_added_by_the_change_needs_a_person`)
- 스캐너를 실패시키거나 빈 출력으로 바꿔 통과 → 결과 파일 없음·형식 오류·실행 실패 표시는 `blocked` (`test_unusable_result_is_blocked_not_passed`)
- `fail_on` 을 올리거나 `{sarif}` 를 빼서 판정 완화 → 판정은 base 의 설정으로 하고 변경은 사람 확인 항목 (`test_relaxing_or_removing_a_scanner_is_reported`)
- 깨진 기준선 파일로 빈 기준선 유도 또는 판정 중단 → 형식 오류는 오류로 처리 (`test_unreadable_baseline_is_an_error_not_an_empty_baseline`)
- 스캐너가 인용한 비밀 값이 증거·로그에 남음 → 지적 문장을 기록하지 않음 (`test_new_high_finding_fails_and_is_recorded_without_its_message`)
- 결과의 파일 경로로 저장소 밖 파일을 읽게 함 → 줄 내용은 저장소 안으로 확인된 경로에서만 읽음

## 결정

- 스캐너 여부는 `argv` 의 `{sarif}` 로 판별: 별도 설정 키 없음
- 종료 코드 무시: 지적이 있으면 0 이 아닌 값으로 끝나는 도구가 많음. 결과 파일이 판정 근거
- 기준선은 base 에서 읽고, 같은 변경이 더한 항목은 차단 대신 사람 확인: 오탐을 같은 PR 에서 수용 가능
- 증거의 검사 해시에 기준선 포함: base 의 기준선이 바뀌면 다시 `verify`
- 도구의 억제 표시는 수용: 억제 주석 증가는 기존 약화 감지가 다룸
- 스캐너 검사는 재시도하지 않음: 지적은 다시 실행해도 같음
- 한계: 줄 내용이 같은 지적을 파일 안에서 순번으로 구분하므로 앞쪽에 같은 줄이 생기면 순번이 밀림. 줄이 없는 지적은 도구의 문장이 바뀌면 지문이 바뀜

## 결과

- 상태: 구현 완료
- 미검증: 실제 스캐너(Semgrep, OSV-Scanner, Trivy) 실행. 로컬에 설치되지 않아 결과 파일을 흉내 낸 검사로만 확인
