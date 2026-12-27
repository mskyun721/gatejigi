---
type: chore
risk: low
base: origin/main
---
## 목표

- 공개 저장소에는 동작과 사용에 필요한 문서만 남김
- 내부 설계·조사·계획 문서와 색인을 추적에서 제외

## 범위 / 비범위

- 범위: `docs/design/`, `docs/research/`, `docs/superpowers/`, `docs/INDEX.md` 추적 해제와 `.gitignore` 등록, `AGENTS.md` 읽는 순서, `CHANGELOG.md` 의 설계 문서 경로 한 곳
- 비범위: 이전 커밋 이력 재작성, `docs/work/` 의 작업 기록, 코드와 스킬

## 결정

- 유지: `docs/work/**/WORK.md`. `gate` 가 브랜치 이름으로 찾는 파일
- 제외: 설계·조사·계획 문서와 색인. 코드, 테스트, 스킬, 템플릿이 읽지 않음 (사용자 결정, 2026-12-27)
- 제외한 문서는 작업 폴더에 그대로 두고 저장소 밖에 사본 보관
- 이전 `WORK.md` 에 남은 설계·조사 문서 경로는 작업 기록이므로 고치지 않음
- 이력은 재작성하지 않음. 이전 커밋에는 문서가 남음

## 검증

- `uv run gatejigi verify`, `uv run gatejigi gate`

## 결과

- 상태: 구현 완료
