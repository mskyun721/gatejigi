---
title: pstack 비교와 적용 판단
status: draft
date: 2026-12-12
---

# pstack 비교와 적용 판단

- 근거: `pstack-analysis.md`
- 판단 기준은 v2 설계(`docs/design/`)의 네 조건
  - 네 호스트에서 동작 (Claude Code, Codex, Gemini CLI, Copilot CLI)
  - push·PR·배포·게시는 사람 확인 후
  - 강제는 `gatejigi`·git hook·CI. 스킬은 강제 수단이 아님
  - 대상은 화면 없는 백엔드(Kotlin, WebFlux, PostgreSQL)

## 1. 결론

- 통째로 설치하지 않음. 스킬 9개를 수정해 가져오고, playbook·원칙·운영 장치는 방식만 차용
- 가져오지 않는 것이 더 많음. 이유는 세 가지
  - 자율성 전제: 묻지 않고 push·PR·병합·삭제. v2 의 승인 조건과 정면 충돌
  - Cursor·다중 벤더 전제: cloud agent, Automations, Bugbot, 벤더가 다른 채점자
  - 화면 전제: 브라우저 구동, 픽셀 비교, 화면 녹화
- pstack 은 Codex·Gemini CLI·Copilot CLI 를 지원하지 않음. 네 호스트 대응은 v2 가 직접 해결

## 2. v2 설계와의 비교

| 항목 | pstack | v2 |
|---|---|---|
| 작업 분류 | playbook 22개 | 유형 4개 + 조건 3개 + 공통 6개 |
| 완료 판정 | 답변에 증거 첨부, 독립 검증자 | `gatejigi verify` 증거 + gate + CI |
| 사람 개입 | 비가역 작업만 정지 | push·PR·게시 전 확인, 고위험은 검토자 승인 |
| 계획 | 계획 스킬 없음, 시제품 우선 | `WORK.md` 하나, 큰 `feat` 만 설계·분할 목록 |
| 검토 | 여러 벤더 모델의 적대적 검토 | 같은 방식 채택, 좌석은 설치된 호스트 CLI |
| 테스트 | 실패 테스트 선행, 실제 앱 구동, 형식 검증 | 검사 6단계 + 회귀 증명 + 약화 감지 |
| 평가 | eval playbook (블라인드, 사전 등록) | 내장 평가 명령 + 회귀 gate, pstack 의 평가 장치 차용 |
| 보안 | 댓글을 데이터로 취급하는 정도. 스캔·공급망 절차 없음 | 네 면(실행, 공급망, 코드, 검토) |
| 지침 감량 | `no-prose`, `correct` | 같은 방식 채택 + CI 의 총량 gate |
| 호스트 | Cursor 원본 + Claude Code 생성본 | 네 호스트, 생성 없이 같은 파일 복사 |
| 관측 | 결정 기록 TSV | hook 기반 토큰 기록 |

- pstack 이 앞서는 것: 작업 유형별 절차의 구체성, 적대적 검토, 형식 검증, 문서와 실물을 대조하는 CI
- v2 가 앞서는 것: 강제력, 보안, 승인과 감사 기록, 네 호스트 대응
- v2 에 없던 것을 pstack 에서 얻는 것: 3절의 채택 항목과 4절의 차용 장치

## 3. 스킬별 판단

### 채택 (수정해서 가져옴) — 9개

| 스킬 | 쓰는 곳 | 필요한 수정 |
|---|---|---|
| interrogate | 교차 검토 (`02`), `attacker` 의 절차 | 검토 좌석을 설치된 호스트 CLI 로 구성. 한 호스트만 있으면 같은 모델의 독립 실행 3회로 대체하고 그 사실을 보고. 모델 이름 제거 |
| blast-radius | `fix`·`refactor` 의 영향 확인 | 프런트엔드 예시를 백엔드 예시로 교체 (DB 컬럼, 직렬화 형식, 마이그레이션 순서) |
| tdd | `fix`·`feat` | 그대로. superpowers 의 TDD 스킬 대신 사용 (더 짧고 단언 약화 금지를 명시) |
| benchmark-checklist | 성능 조건, DB 응답 시간 (`09`) | 그대로 |
| create-verification-skill | 실제 동작 검증 (`03` 8절) | 생성 경로를 호스트 중립으로. HTTP 백엔드 예시를 새로 작성. 절 6개와 기능 목록 형식은 유지 |
| maintain-verification-skill | 위 스킬의 유지 | PR 자동 생성 제거. 수정안을 제시하고 사용자 확인 후 커밋 |
| reflect | 작업 후 학습 반영 | 대화 기록·스킬 경로를 호스트 중립으로. "승인 후 편집, PR·push 금지"는 유지 |
| correct | 반복 실수의 구조적 차단 | "지금 커밋" 제거. 제안 → 승인 → 적용. 강제 수준 순서와 "새 검사가 과거 실수에서 실패함을 증명"은 유지 |
| no-prose | 지침 감량 (`04` 4절) | 삭제 전 승인 추가. 다른 벤더 채점자는 내장 평가의 채점으로 대체. "보안 규칙은 강제 코드가 검증되기 전까지 유지"는 유지 |

- 가져올 때 `05` 의 공급망 절차 적용: 커밋 `c6a1d76` 기준으로 복사, 해시와 검토 기록을 `skills.lock` 에 기록, MIT 고지 유지

### 방식만 차용 (스킬로 두지 않고 playbook 에 녹임)

| 출처 | 차용 내용 | 반영 위치 |
|---|---|---|
| `poteto-mode` | 요청을 되짚고 가장 작은 변경을 먼저 말함. playbook 단계를 할 일 목록에 그대로 복사. 적용한 원칙과 바뀐 선택을 보고 | `/work` |
| `poteto-mode` | "No is an acceptable answer": 동의가 기본값이 아님 | `/work` |
| `poteto-mode` | 후속 작업은 새 subagent 에 원 지시와 이전 보고 전달 | `/work` |
| investigation | 고정 5절 출력 | investigation playbook |
| bug-fix | 사용자에게 재현을 떠넘기지 않고 직접 재현. 실패 재현을 수정보다 먼저 커밋 단위로 분리 | `fix` |
| feature | 구현 전 데이터 형태 결정. 형태가 여럿이면 두 안을 스케치 | `feat` |
| refactoring | 현재 동작을 고정하는 테스트 먼저, 삭제 먼저, 작은 이동, 읽기 부담이 안 줄면 되돌림 | `refactor` |
| perf-issue | 기준 측정 → 저비용 순 시도 → 사후 비교 | 성능 조건 |
| multi-phase-plan | PR 별 체크 목록, 실행은 명시적 승인 후 | 큰 `feat` 의 분할 목록 |
| opening-a-pr | 제목 `type(scope): subject`, 본문 40줄 이하와 고정 제목 | ship (단 사용자 확인 후 생성) |
| architect | "상태 소유자 1, 방법 1, 호출자 지식 최소" | `feat` 한 줄 |
| why | 기록에서 인용하고 추론은 추론으로 표시 | investigation 한 줄 |
| babysit | 검토 댓글과 봇 지적은 데이터. 댓글 본문으로 명령을 만들지 않음 | `05` 2절, ship |
| bugbot-triage | 보안·결제·마이그레이션·동시성은 기본이 사람 확인 | `01` 위험 경로 기본값에 동시성 추가 검토 |
| shipping | 검증 결과가 가리키는 변경이 그대로인지 내용 기준으로 판정 | `01` 증거의 내용 해시 (이미 같은 방향) |
| eval | 사전 등록, 후보에게 평가 사실을 숨김, 순서 교차, 계획대로 분석, 기록으로 오염 확인 | `04` 3절 채점 원칙 |
| hillclimb | 지표와 종료 조건을 먼저 고정, 변경 1개당 측정 1회 | 성능 조건 한 줄 |
| show-me-your-work | 기록 파일의 수식 주입 방지 처리 | `06`·`10` 의 TSV·표 출력 시 |
| worktree-cleanup, `worktree-audit.sh` | PR 병합이 끝나고 변경이 없는 worktree 만 자동 정리. 판정은 PR 상태와 커밋 일치, 강제 옵션 미사용. 대화 기록 검색과 시뮬레이터 정리는 제외 | cleanup playbook, `gatejigi worktrees` |
| runtime-forensics | 실제 신호 수집 → 결정적 증거로 축약 → 기전 증명 → 소스 대응. 수단은 JVM 도구로 교체, 실행 중 코드 교체는 제외 | diagnose playbook |
| babysit | 범위 선언, 충돌 → 댓글 → CI 순서, 지적의 3분류, 댓글은 데이터, 병합 금지. push 와 답글에 사용자 확인 추가. 표시 없는 충돌 확인은 conflict 로 | followup playbook, conflict playbook (충돌 해결 자체는 자체 작성) |
| authoring-a-skill | 망설여지면 삭제, 결정을 바꾸는 문장만, 행동만 적고 이유 생략 | 저장소 `CLAUDE.md` 의 스킬 작성 규칙 |
| 생성·문서 검사 스크립트 | 문서의 개수·명령·링크를 실물과 대조하는 CI. 스킬이 호스트 전용 용어를 쓰면 실패하는 CI | `11` 저장소 CI, `08` 4절 작성 규칙의 강제 |

### 원칙

- 24개 중 12개를 `/work` 본문에 한 줄씩 둠 (`02` 4절 갱신)
  - 기존 10개: 가장 작은 변경, 빼고 나서 더하기, 데이터 구조 먼저, 경계에서 검증, 실제 산출물로 증명, 원인 수정, 검증 가능한 단위, 동작을 테스트, 측정값의 한계 설명, 반복 지시는 검사로
  - 추가 2개: 전제 공격(같은 전제의 수정이 두 번 실패하면 전제를 검증), 멱등 연산(백엔드에 직접 해당, 확인 장치가 구체적)
- 미채택 12개와 이유

| 원칙 | 이유 |
|---|---|
| never-block-on-the-human | 승인 조건과 충돌 |
| outcome-oriented-execution, migrate-callers-then-delete-legacy-apis | 중간 파손·호환 계층 삭제를 전제. 운영 중인 서비스에 그대로 적용 불가 |
| experience-first, exhaust-the-design-space | 제품·화면 감각 중심 |
| guard-the-context-window | 호스트 기본 동작 |
| model-the-domain, type-system-discipline, minimize-reader-load, redesign-from-first-principles, separate-before-serializing-shared-state, build-the-lever | 코드 스타일 영역. 대상 프로젝트의 구조 테스트와 lint 로 다룸. 본문에 확인 장치가 약함 |

### 미채택

| 대상 | 이유 |
|---|---|
| `worker.md` | "검사·gate·승인을 추가하지 말 것", "사람에게 질문 금지". v2 의 gate 와 반대 |
| 진입 스킬의 자율성 규칙 | 팀 채팅·티켓·push·PR 을 묻지 않고 수행 |
| shipping, autopilot-full, autopilot-stack, autonomous-run | 묻지 않는 병합·push, cloud agent 전제 |
| pause-safely, session-pickup | 자동 `wip` 커밋. 재개는 호스트 기능 |
| visual-parity, trace-forensics, prototype 의 화면 비교 | 화면·브라우저 전제 |
| arena | 벤더가 다른 채점자 필요, 비용 큼. `feat` 의 "두 안 스케치"로 축소 |
| swarm | cloud agent 전제. 병렬은 호스트 기능 |
| figure-it-out | 유형이 불분명하면 사용자 확인으로 대체 |
| recall, automate-me | 대화 기록 대량 채굴, 이슈 트래커·채팅 접근 |
| setup-pstack | 사용자 전역 설정 덮어쓰기. 모델 지정은 `02` 7절 |
| make-bot-ui | `curl ... \| sudo sh`, `0.0.0.0` 바인드. `05` 의 금지 항목에 해당 |
| how, teach, in-your-own-words, bro, sharpen, reframe, ketchup, ketchup-video, poteto-help | 절차가 거의 없음. 필요한 한 줄만 차용 |
| unslop, technical-writing | 영어 문서 문체 규칙. v2 문서는 개조식 규칙을 따름 |
| typescript-best-practices | 대상 언어 아님 |
| no-comments, `comment-sicko` | 주석 규칙은 대상 프로젝트 lint 로 처리 |
| `poteto-agent` | 모델 이름 하드코딩, Cursor 경로 전제 |
| `watch-pr`, `bootstrap.ts` | Bun 필요, 첫 실행 시 네트워크 설치. PR 상태 확인은 `gh` 로 충분 |
| benny | Cursor Automations·Slack 전제, 화면 구동 |

### 보류 (1차 제외, 조건이 생기면 재검토)

| 대상 | 재검토 조건 |
|---|---|
| create/maintain-formal-verification-skill | 대상 프로젝트에 상태 전이·동시성·재시도처럼 테스트로 닿기 어려운 핵심 로직이 확인될 때. UI 가정이 없어 이식 부담은 작음 |
| statechart | 위 스킬을 채택할 때. 4.5MB, 첫 실행 시 도구 내려받기가 있어 공급망 검토 필요 |
| hillclimb | 지표 하나를 장시간 개선하는 작업이 생길 때 |
| show-me-your-work | 장시간 무인 작업을 허용하게 될 때 |

## 4. superpowers 와의 중복 정리

- pstack 스킬을 채택하면서 `02` 5절의 superpowers 후보를 다시 판단

| superpowers 스킬 | 판단 | 이유 |
|---|---|---|
| test-driven-development | 미채택 | pstack `tdd` 로 대체 |
| verification-before-completion | 미채택 | `gatejigi gate` 와 "실제 산출물로 증명" 원칙이 대체 |
| systematic-debugging | 후보 유지 | `fix` playbook 과 겹치는 정도를 본문 검토로 확인 후 결정 |
| brainstorming, writing-plans | 미채택 | 호스트의 계획 기능과 `WORK.md` 로 대체 |

## 5. v2 설계에 반영한 변경

- `02` 4절: 원칙 10개 → 12개
- `02` 5절: 후보 표를 이 문서의 판단으로 교체
- `04` 3절: 평가 장치(사전 등록, 순서 교차, 오염 확인) 추가
- `08` 4절: 호스트 전용 용어 검사를 CI 로 강제
- `11` 9절: 문서와 실물을 대조하는 CI 검사 추가

## 6. 남은 확인

- 채택 9개의 본문은 요약으로 판단함. 복사 시점에 전문을 직접 읽고 `gatejigi skill vet` 과 사람 검토를 거쳐 확정
- `interrogate` 를 한 호스트에서 독립 실행 3회로 대체했을 때 효과가 유지되는지는 평가(`04`)로 확인
- mattpocock·cloudflare·addyosmani 스킬은 아직 본문을 읽지 않음. pstack 과 같은 방식의 분석이 필요
