---
type: feat
risk: high
risk_reason: 판정 로직(core)과 CI·git hook 템플릿을 새로 만듦
base: origin/main
---
## 목표

- `gatejigi verify` 로 검사를 실행해 작업 트리 해시 기준의 증거를 남김
- `gatejigi gate` 로 base revision 의 기준에 따라 통과 여부를 판정
- git hook 과 CI 가 같은 명령을 호출

## 범위 / 비범위

- 범위: git 조회, 설정 해석, 증거 형식, 검사 실행, 충돌 표시 검사, 비밀 스캔 연결, 작업 문서 해석, gate 판정, 명령 연결, CI·템플릿·문서 갱신
- 비범위: guard hook, 조건부 필수 검사, 유형 교차 검사, 회귀 증명, 격리 목록과 재시도, PR 라벨 부착, `gatejigi update`

## 완료 조건

- 검사 통과 후 `gatejigi gate` 가 통과를 출력 — `tests/test_gate_cli.py::test_verify_then_gate_pass_end_to_end`
- 증거 이후 파일이 바뀌면 gate 실패 — `tests/test_gate.py::test_no_evidence_for_current_tree_fails`
- 같은 변경에서 위험 경로를 지워도 이전 기준으로 실패 — `tests/test_gate.py::test_removing_risk_path_in_same_change_still_fails`
- 비밀 스캐너가 없으면 로컬은 경고, CI 는 실패 — `tests/test_gate.py::test_blocked_security_check_warns_locally_and_fails_in_ci`
- 이 저장소에서 `gatejigi verify` 후 `gatejigi gate` 통과 — 직접 실행

## 기획

- 요구사항 출처: `docs/design/01-work-contract-gate.md` 2~6절, `docs/design/05-security.md` 2·3·11절, `docs/design/07-extensions-migration.md` 3절 P0.5 행
- 구현 계획: `docs/superpowers/plans/2026-12-14-p05-gate.md`

## 위협 모델

- 같은 변경에서 판정 기준을 낮추는 시도 → base revision 에서 기준을 읽고 변경은 사람 확인 항목으로 출력
- 증거 파일을 프로젝트 밖에 쓰게 하는 심볼릭 링크 → 경로 확인 후 거부
- 검사 명령에 shell 문법을 끼워 넣는 시도 → `argv` 배열로만 실행

## 결정

- 증거의 키는 임시 index 로 계산한 작업 트리 해시. 실제 index 의 stat 정보는 쓰지 않음(같은 초 안의 수정을 놓침)
- 비밀 스캔은 무시 파일을 뺀 작업 트리 스냅샷을 대상으로 실행. 증거가 가리키는 내용과 스캔 대상이 같아짐
- 외부 도구 명령은 `templates/defaults/checks.toml` 데이터로 둠
- 사람 확인 필요 항목은 gate 를 실패시키지 않고 목록으로 출력. 강제는 PR 검토 단계
- `gatejigi.toml` 에 정의된 검사는 전부 필수. 조건부 필수는 이후 단계

## 결과

- `verify`, `gate`, `hook` 세 단계가 동작하고 저장소 CI 가 같은 명령으로 판정
- 남은 것: guard hook, 조건부 필수 검사, PR 라벨 부착
