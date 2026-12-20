---
type: feat
risk: high
risk_reason: gate 판정 경로(core)와 프로필 패턴 변경
base: origin/main
---
## 목표

- 약화 감지 신호 추가: 조용한 실패, 테스트 변경 없는 로직 변경, Kotlin 테스트 패턴 보강
- gate 항목에 파일·줄을 담아 JSON 출력과 workflow 주석이 같은 구조 사용
- 보안 통제 제거 감지의 문서 오탐 제거

## 범위 / 비범위

- 범위: `docs/research/similar-tools-by-area-review.md` 채택 10·11·12·13번(패턴 부분), 프로필 `[tests]` 의 `swallow`, gate `items`, CI 경고 주석, `.env.example`, 버전 0.7.0
- 비범위: 스캐너 SARIF 수용, 프로젝트 guard 규칙 형식, 스킬 점검기 비교 시험, 기획 절 형식(P5)

## 완료 조건

- 테스트가 아닌 파일의 예외 삼킴 증가는 사람 확인, 줄 번호 포함 — `tests/test_signals.py::test_a_swallowed_error_needs_a_human_and_points_at_its_line`
- 테스트·문서 안의 표현은 미보고 — `test_a_swallowed_error_in_a_test_or_a_document_is_not_reported`
- 테스트 변경 없는 로직 변경은 사람 확인, `chore` 제외 — `test_logic_changed_without_a_test_needs_a_human`
- 테스트를 함께 바꿨거나 문서만 바꾼 변경은 미보고 — `test_logic_changed_with_a_test_or_documents_alone_is_not_reported`
- 이름만 쓰는 테스트와 속성 검사 호출 집계 — `test_name_only_tests_and_property_checks_are_counted`
- 위치 없는 항목은 위치 없이 출력, 주석의 속성 값 이스케이프 — `test_items_without_a_place_carry_none_and_warnings_are_not_annotated`

## 위협 모델

- 오류 처리를 지워 검사를 통과시키는 변경 → 예외 삼킴 표현 증가를 사람 확인 항목으로 출력
- 테스트 없이 로직만 바꿔 gate 통과 → 테스트 경로 변경이 없는 로직 변경을 사람 확인 항목으로 출력
- 변경이 `swallow` 정규식을 느슨하게 고침 → 패턴은 base 값으로 판정, `[tests]` 변경은 사람 확인 항목
- 파일 이름에 workflow 명령 구분자(`,`, `:`, 줄바꿈)를 넣어 주석을 조작 → 속성 값과 본문을 각각 이스케이프
- 문서 제외를 이용해 스킬 문서에 해제 표현을 숨김 → 스킬 경로(`vet.paths`)의 문서는 감지 대상 유지

## 결정

- 항목 위치는 문장 문자열에 파일·줄 속성을 붙인 형태(`Note`)로 전달: 기존 문자열 비교와 출력 경로 유지
- 줄 번호는 base 에 없던 줄의 첫 일치 위치. 표현이 줄었거나 파일이 삭제된 항목은 파일만
- 경고 주석은 파일이 있는 사람 확인 항목만 출력: 위치 없는 항목은 작업 요약 표로 충분
- `swallow` 는 `[tests]` 의 키로 추가: 기존 패턴 변경 감지("테스트 인식 패턴 변경")를 그대로 적용
- 한계: 정규식 집계이므로 표현을 바꿔 쓴 삼킴은 놓침. 주석·문자열 안의 표현도 셈

## 결과

- 검증: ruff 통과, pytest 640 통과, `gatejigi verify` 는 secrets 만 실행 불가(로컬에 스캐너 없음), `gatejigi gate` 미완
- 자체 저장소에서 새 신호 확인: `src/gatejigi/agent/` 두 파일의 조용한 실패 표현이 사람 확인 항목으로 출력, README 의 패턴 예시는 더 이상 미보고
