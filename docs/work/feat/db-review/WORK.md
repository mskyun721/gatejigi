---
type: feat
risk: high
risk_reason: gate 판정 경로(core)와 프로필 기본값(templates/profiles) 변경
base: origin/main
---
## 목표

- DB 를 바꾼 작업에서만 DB 검사와 검토 기록을 요구

## 범위 / 비범위

- 범위: `[db]` 설정, 조건부 검사 실행과 판정, 마이그레이션 버전 중복, `## DB 검토` 절 확인, 평가 케이스
- 비범위: 마이그레이션 적용·쿼리 실측 명령 자체(프로젝트가 제공), diff 에서 쿼리 추출, 대상 프로젝트 적용

## 완료 조건

- DB 변경이 없으면 실행도 요구도 없음 — `tests/test_db.py::test_a_change_elsewhere_needs_and_runs_nothing_for_the_database`
- DB 변경이면 검사와 검토 절 필수 — `tests/test_db.py::test_a_migration_needs_its_checks_and_a_review_section`
- 버전 중복 실패, base 와의 중복 포함 — `tests/test_db.py::test_a_number_the_base_gained_meanwhile_fails`
- 기준을 넘는 조회는 실패, 그 아래 지적은 사람 확인 — `tests/test_db.py::test_slow_queries_fail_and_lesser_findings_ask_for_a_person`
- 설정 완화 표시 — `tests/test_db.py::test_loosening_the_database_settings_is_shown`

## 위협 모델

- 같은 변경에서 `[db]` 를 지워 검사를 피함 → base 의 설정으로 판정하고 삭제를 사람 확인으로 표시
- 항상 실행하던 검사를 `db.checks` 로 옮겨 평소에 돌지 않게 함 → 사람 확인으로 표시, 필수 검사는 넣을 수 없음
- DB 검사 없이 만든 증거로 통과 → DB 경로가 바뀌면 검사 결과가 없을 때 실패
- 남는 위험: `paths` 에 적지 않은 위치의 쿼리 변경은 감지하지 못함. 검토 내용의 옳고 그름은 판정하지 않음

## 결정

- 새 검사 엔진 없이 기존 `[checks]` 와 스캐너 결과 판정을 재사용: 실측 방법이 프로젝트마다 다름
- 버전 중복은 폴더 단위: 모듈마다 번호를 따로 매기는 저장소에서 오탐 방지
- `db-review` 스킬 미채택: 비교 평가에서 스킬 있음 1.00, 없음 0.88. 차이 0.12 로 사전에 정한 0.15 미달. 문제 발견은 두 조건이 거의 같고 차이는 절 형식

## 결과

- 상태: 구현 완료
- 평가: sonnet, 조건별 3회, 0.64달러. 첫 채점은 1.00 대 0.64 였으나 "차단" 표현과 하위 제목을 세지 못한 채점기 오류였고, 고친 뒤 양쪽을 다시 채점
- 남은 것: 실제 대상 프로젝트에서 마이그레이션 적용·쿼리 실측 명령 연결
