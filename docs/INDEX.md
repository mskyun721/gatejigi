# 문서 색인

- 읽는 순서: `AGENTS.md` → 이 색인 → 필요한 문서 본문
- 문서를 더하거나 상태가 바뀌면 이 표를 함께 갱신
- 유효 열: 유효(현재 기준), 검수 전(draft), 완료(끝난 계획), 대체됨(뒤 문서가 대신함)

## 문서

| 경로 | 내용 | 작성일 | 유효 |
|---|---|---|---|
| `docs/design/00-overview.md` | gatejigi 설계 개요 | 2026-12-13 | 검수 전 |
| `docs/design/01-work-contract-gate.md` | 작업 계약·증거·gate | 2026-12-13 | 검수 전 |
| `docs/design/02-skills-playbooks.md` | 스킬·playbook·subagent | 2026-12-12 | 검수 전 |
| `docs/design/03-test-automation.md` | 테스트 자동화 | 2026-12-13 | 검수 전 |
| `docs/design/04-evaluation.md` | 평가 | 2026-12-13 | 검수 전 |
| `docs/design/05-security.md` | 보안 | 2026-12-13 | 검수 전 |
| `docs/design/06-observability.md` | 관측 | 2026-12-12 | 검수 전 |
| `docs/design/07-extensions-migration.md` | 기존 기능 처분·이행 | 2026-12-13 | 검수 전 |
| `docs/design/08-hosts.md` | 호스트 지원 | 2026-12-12 | 검수 전 |
| `docs/design/09-db-review.md` | DB 검토 | 2026-12-12 | 검수 전 |
| `docs/design/11-structure-install.md` | 저장소 구조·패키징·설치 | 2026-12-13 | 검수 전 |
| `docs/design/12-project-adaptation.md` | 프로젝트 적응 (언어·아키텍처·패키지 구조) | 2026-12-13 | 검수 전 |
| `docs/guide/usage.md` | 설치와 사용 순서, 자주 보는 오류 | 2026-12-25 | 검수 전 |
| `docs/research/pstack-adoption.md` | pstack 비교와 적용 판단 | 2026-12-12 | 검수 전 |
| `docs/research/pstack-analysis.md` | pstack 상세 분석 | 2026-12-12 | 검수 전 |
| `docs/research/similar-projects-review.md` | 비슷한 인기 프로젝트 비교와 적용 검토 | 2026-12-20 | 검수 전 |
| `docs/research/similar-tools-by-area-review.md` | 영역별 유사 도구 적용 검토 | 2026-12-20 | 검수 전 |
| `docs/research/skill-scanner-trial.md` | 스킬 점검기 비교 시험 결과 | 2026-12-22 | 검수 전 |
| `docs/research/skill-rewrite-review.md` | 외부 스킬을 분석해 새로 작성하는 방식 검토 | 2026-12-25 | 검수 전 |
| `docs/research/skill-repos-review.md` | 코딩 에이전트 스킬 저장소 비교와 적용 검토 | 2026-12-12 | 검수 전 |
| `docs/superpowers/plans/2026-12-13-p0-skeleton.md` | P0 뼈대 Implementation Plan | 2026-12-13 | 완료 |
| `docs/superpowers/plans/2026-12-14-p05-gate.md` | P0.5 gate Implementation Plan | 2026-12-14 | 완료 |
| `docs/work/<type>/<name>/WORK.md` | 작업별 목표·범위·검증·결정 | 작업마다 | 작업 기록 |

## 결정 기록

- 결정과 이유가 적힌 곳. 새 결정은 해당 문서에 적고, 문서가 없는 결정만 아래 표에 기록
- 범위와 이름, 호스트 지원, 문서화·투자 기능 제외, 메모리 계층을 만들지 않음: `docs/design/00-overview.md` 2~3절과 10절 표(D1~D5)
- 모델 API 실행: `docs/design/08-hosts.md`
- 외부 도구 채택 판정: `docs/research/` 의 검토 문서, 단계 배치는 `docs/design/07-extensions-migration.md` 3절
- 작업 단위 결정: 각 `WORK.md`

| 결정일 | 결정 | 이유 | 관련 경로 | 상태 |
|---|---|---|---|---|
| 2026-12-19 | 플랫폼은 넓은 개발 틀(공통 규칙, 기본 개발 구조)만 제공하고 패키지 구조와 코드 스타일은 각 프로젝트를 읽어 따름 | 프로젝트마다 언어와 구조가 다름 | `docs/design/12-project-adaptation.md` | 유효 |
| 2026-12-17 | 문서화(다이어그램, 게시, 외부 문서 받아 오기)는 범위에서 제외. 다시 넣지 않음 | 문서는 별도 스킬을 참조해 사용 | `docs/design/00-overview.md` D4 | 유효 |
| 2026-12-16 | guard hook 은 네 호스트 모두에서 지원 대상. 미지원으로 내리기 전에 호스트 문서와 실행 옵션까지 확인 | 호스트 하나가 빠지면 강제 층에 구멍이 생김 | `docs/design/08-hosts.md` | 유효 |
