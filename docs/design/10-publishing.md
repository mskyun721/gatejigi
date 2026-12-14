---
title: 문서화: 다이어그램과 게시 (Confluence, Notion)
status: draft
date: 2026-12-13
---

# 10. 문서화: 다이어그램과 게시 (Confluence, Notion)

## 1. 목적

- 기존: MCP 도구 약 10개(`confluence_*`, `notion_sync_feature`, `publish_*`, `spec_*`)로 기능 문서 묶음을 게시
- 신규: 게시 대상 문서가 줄었으므로 명령 하나로 축소. 변환 코드는 기존 것을 이식

## 2. 게시 대상

| 대상 | 위치 | 시점 |
|---|---|---|
| 작업 문서 | `docs/work/<type>/<name>/WORK.md` | 기획 확인을 위해 공유할 때, PR 병합 후 |
| 기능 현재 상태 문서 | `docs/specs/<slug>/SPEC.md` | 내용이 바뀐 PR 병합 후 |
| DB 카탈로그 | `docs/db/DB-CATALOG.md` | 스키마 변경 PR 병합 후 |
| 그 외 | 사용자가 지정한 `docs/` 하위 markdown | 요청 시 |

- 원본은 항상 저장소의 markdown. 게시된 페이지는 결과물이며 역방향 동기화 없음
- 기능 현재 상태 문서(SPEC)
  - 작업 문서는 한 번의 변경을 기록하고, SPEC 은 기능의 현재 동작을 기록
  - `feat`·`fix` 로 동작이 바뀌면 같은 PR 에서 SPEC 을 고침. `WORK.md` front-matter 에 필드를 추가하지 않고, SPEC 변경 여부는 diff 로 판단
  - gate 대상 아님. ship playbook 이 SPEC 갱신 필요 여부를 확인하고 보고

## 3. 다이어그램

- 용도: 산출물 문서화. 1차 범위 (사용자 결정)

| 문서 | 넣는 다이어그램 |
|---|---|
| `WORK.md` | 변경 전후 흐름, 순서도 (필요할 때만) |
| SPEC | 기능의 요청 흐름(sequence), 상태 전이 |
| DB 카탈로그 | 테이블 관계(ER) |
| 구조 문서 | 모듈·계층 구성, 외부 연동 |

- 형식 선택

| 형식 | 쓰는 경우 | 이유 |
|---|---|---|
| mermaid (기본) | 흐름, 순서, 상태, ER | markdown 안의 텍스트라 diff 로 검토 가능, 별도 도구 불필요 |
| draw.io | 배치가 중요한 구성도, Confluence 에서 편집해야 하는 그림 | 기존 플랫폼에서 쓰던 방식 |

- `diagram` 스킬 (직접 작성, 기존 `drawio-skill`·`api-flow-page` 참고)
  - 그리기 전에 근거를 코드에서 읽음: 라우트·핸들러, 마이그레이션, 호출 관계. 코드에 없는 요소를 그리지 않음
  - 다이어그램 아래에 근거 파일 경로를 한 줄로 기록
  - 한 그림에 한 가지 질문. 요소가 많으면 나눔
  - 호출 조건: 문서화 요청, SPEC·DB 카탈로그 갱신, 사용자가 그림을 요청할 때. 모든 작업에 강제하지 않음
- 검사 (`gatejigi verify` 의 문서 검사)
  - mermaid 블록 문법 검사, `.drawio` 파일 형식 검사
  - 문서가 참조하는 그림 파일의 존재 확인
  - 그림 내용이 코드와 맞는지는 기계가 판정하지 못함. PR 리뷰에서 확인
- 게시 시 처리
  - mermaid: 대상이 지원하면 코드 블록 그대로, 아니면 그림으로 변환해 첨부
  - draw.io: Confluence 는 매크로로, Notion 은 그림으로 내보내 첨부. 기존 매크로 변환 코드 이식
- 확인하지 못한 것: Confluence·Notion 각각의 mermaid 표시 지원 범위, 그림 변환에 쓸 무료 도구

## 4. 명령

- `gatejigi publish <경로> --to <confluence|notion> [--dry-run]`
  - `--dry-run`: 변환 결과와 대상 페이지(신규 또는 갱신)만 출력
  - 실제 게시는 외부 변경이므로 매번 사용자 확인 후 실행. 에이전트가 확인 없이 실행하지 않음
- 페이지 대응: `.gatejigi/publish-map.json` 에 문서 경로와 페이지 ID 기록 (git ignore)
- `gatejigi fetch <주소>`: Confluence·Notion 페이지를 markdown 으로 받아 옴. PO 기획서를 구현 계획의 입력으로 읽는 용도 (`02` 3절). 읽기 전용, 받아 온 본문은 git ignore 위치에 저장
- 갱신 충돌: 게시 이후 페이지가 사람 손으로 바뀌었으면 덮어쓰지 않고 중단, 차이를 보고
- 첨부: 문서가 참조하는 이미지와 `.drawio` 파일은 함께 올림. 다이어그램 처리는 3절

## 5. 설정과 비밀

- 게시 위치(공간, 상위 페이지, 데이터베이스)는 `.gatejigi/local.toml` 에 기록하며 git ignore
  - 추적 파일에 사내 주소·공간 이름이 남지 않게 하기 위함
- 인증 토큰은 환경 변수 또는 OS 키링. 파일 저장 금지, 로그·보고에 출력 금지
- 게시 전 검사
  - 비밀 스캔(`05`)을 게시 대상 문서에 적용, 발견 시 중단
  - 문서에 포함된 코드 블록·로그의 토큰 형태 문자열 마스킹 여부 확인

## 6. 구성

- `gatejigi` 의 선택 모듈로 제공 (`gatejigi[publish]`). 설치하지 않으면 핵심 기능에 영향 없음
- 이식 대상: 기존 `confluence.py`, `notion.py`, `markdown_blocks.py`, `notion_blocks.py` 의 변환·API 호출 부분
- 이식하지 않는 것: 기능 문서 묶음 단위 동기화, 문서 상태(`status`) 기반 게시 조건
- 호스트 무관: CLI 이므로 네 호스트에서 동일하게 사용

## 7. 기존 기능 처분

| 기존 | 처분 |
|---|---|
| `confluence_create_page`, `confluence_update_page`, `confluence_attach_file`, `confluence_sync_feature`, `notion_sync_feature`, `publish_feature`, `publish_spec` | `gatejigi publish` 로 통합 |
| `confluence_fetch_page` | `gatejigi fetch` 로 유지 |
| `confluence_list_space` | 삭제. 필요 시 `--dry-run` 이 대상 페이지 상태를 보여 줌 |
| `spec_new`, `spec_bootstrap`, `spec_list`, `spec_index`, `spec_history_add` | 삭제. SPEC 은 일반 markdown 으로 직접 작성·수정 |
| `feature_render_view`, `feature_view.py`, `flow_svg.py` | 삭제 |
| `drawio-skill`, `api-flow-page` | `diagram` 스킬로 다시 작성 (3절) |
| `.agent-projects.json` 의 프로젝트별 게시 설정 | `.gatejigi/local.toml` 로 이동 |

## 8. 성공 기준

- `WORK.md` 와 SPEC 이 명령 하나로 두 대상에 게시되고 재실행 시 같은 페이지를 갱신
- 문서의 다이어그램이 문법 검사를 통과하고 두 대상의 게시 페이지에 그림으로 표시
- 추적 파일에 게시 위치·토큰이 남지 않음
- 사용자 확인 없이 게시가 실행되지 않음

## 9. 구현자에게 맡기는 것

- markdown 요소별 변환 범위 (표, 코드 블록, mermaid 처리)
- 충돌 감지 방식 (페이지 버전 번호 비교로 시작)
- Confluence 와 Notion 의 API 호출 한도 처리
