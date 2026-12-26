---
type: chore
risk: low
base: origin/main
---
## 목표

- 개발용 지침 `AGENTS.md` 를 설계 `02` 8절의 지침 총량 규칙에 맞게 축소
- `docs/INDEX.md` 결정 기록에서 설계 문서에 이미 있는 결정 삭제

## 범위 / 비범위

- 범위: `AGENTS.md`, `docs/INDEX.md` 결정 기록 표, 설계 `02` 의 `interrogate` 요구 사항 한 항목
- 비범위: 코드, 스킬, 그 밖의 설계 문서 본문, `interrogate` 구현

## 결정

- `AGENTS.md` 67줄 → 26줄. 상한 60줄
  - 삭제: 저장소 규칙 목록(`tests/test_repo_rules.py` 의 재진술), 테스트 명령 목록과 저장소 지도(코드와 설정을 읽으면 아는 사실)
  - 유지: 범위, 읽는 순서, 작업 방식. 규칙과 검사 명령은 경로로만 가리킴
- 색인의 "문서화 범위 제외" 행 삭제. 같은 결정이 `docs/design/00-overview.md` D4 에 있고 색인 머리말이 이미 그 위치를 가리킴
- 색인의 나머지 두 행은 유지. 관련 설계 문서에 같은 문장이 없음
- 색인은 유지하고 결정 기록만 줄임 (사용자 결정, 2026-12-26)
- `interrogate` 의 "필수"는 gate 가 수행 여부만 확인하는 방식으로 확정 (사용자 결정, 2026-12-26). "필수"와 "판정 근거 아님"이 함께 있던 모순 해소

## 검증

- `uv run gatejigi verify`, `uv run gatejigi gate`
