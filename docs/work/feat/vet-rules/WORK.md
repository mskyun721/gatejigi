---
type: feat
risk: high
risk_reason: gate 판정 경로(core)와 스킬 점검 규칙 변경
base: origin/main
---
## 목표

- 스킬 점검기 비교 시험을 실행하고, 놓친 부류를 규칙으로 추가

## 범위 / 비범위

- 범위: `docs/research/similar-tools-by-area-review.md` 채택 7번. 시험 기록(`docs/research/skill-scanner-trial.md`), `vet.toml` 규칙 추가, 시험 중 발견한 스캐너 연결 결함 2건, 버전 0.11.0
- 비범위: SkillSpector 연동 코드, 모델 분석 시험, 권한 선언과 코드 동작 비교

## 완료 조건

- 놓친 부류를 잡음 — `tests/test_vet.py::test_malicious_text_is_high`, `test_risky_text_needs_review`
- 비슷한 정상 문장은 걸리지 않음 — `test_ordinary_text_is_left_alone`
- SARIF 의 기준 폴더를 반영한 경로와 지문 — `tests/test_scan.py::test_path_is_joined_to_the_base_the_tool_names`
- 차단 기준 아래 지적은 실패 항목에서 제외 — `test_gate_leaves_out_findings_below_the_threshold`

## 위협 모델

- 이름을 바꿔 들여온 실행 함수로 점검을 피함 → `shell-exec` 보강과 `dynamic-exec` (`test_risky_text_needs_review`)
- 한 폴더의 지적을 기준선에 넣어 다른 폴더의 같은 지적까지 통과시킴 → 폴더를 포함한 경로로 지문 계산 (`test_path_is_joined_to_the_base_the_tool_names`)
- 결과 파일에 자기 자신을 가리키는 기준 폴더를 넣어 판정을 멈추게 함 → 이미 본 기준에서 중단 (`test_unknown_or_circular_base_is_read_as_the_repository_root`)
- 심각도에 모르는 값을 넣어 차단을 피함 → 모르는 심각도는 차단 (`CheckDef.blocks`)

## 결정

- 새 규칙은 `override` 보강만 `high`, 나머지는 `review`: 정상 스킬에도 나오는 표현이라 사람이 판단
- 후보 규칙은 실제 스킬 85개에서 늘어나는 지적 수를 재고 좁힌 뒤 추가
- SkillSpector 전용 연동은 만들지 않음: 스캐너 연결로 이미 가능
- 한계: 상대 도구의 예시를 보고 만든 규칙이라 처음 보는 공격에 대한 탐지율은 알 수 없음

## 결과

- 상태: 구현 완료
