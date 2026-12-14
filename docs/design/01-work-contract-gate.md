---
title: 작업 계약·증거·gate
status: draft
date: 2026-12-13
---

# 01. 작업 계약·증거·gate

## 1. 목적

- 기존: 계약 3종(light / work-v1 / full), 문서 최대 9개, 문서별 `status` 승격, 역할 간 `handoff_validate`
- 신규: 작업 문서 1개 + 기계가 만든 증거 + gate 명령 1개
- 원칙: 사람이 쓰는 것은 의도와 결정, 기계가 쓰는 것은 검증 결과

## 2. 작업 문서 `WORK.md`

- 위치: 대상 프로젝트 `docs/work/<type>/<name>/WORK.md`
- `<type>`: `fix`, `feat`, `refactor`, `chore` 네 가지. 브랜치 접두와 커밋 유형에 같은 이름 사용
- 유형별 진행 단계와 필수 검사는 `02` 3절
- `chore` 는 문서 없음, PR 본문으로 대체
- 조사(investigation)는 개발 유형이 아니며 문서·브랜치 없음. 답변만 반환

```markdown
---
type: fix
risk: low            # low | high
risk_reason:         # high 일 때 필수
base: origin/main    # 비교 기준 revision
---
## 목표
## 범위 / 비범위
## 완료 조건      # 검사 가능한 문장, 항목마다 검증 방법 1줄
## 기획           # feat 와 큰 refactor (아래 표, 02 3절)
## 위협 모델      # risk: high 일 때만. THREAT-MODEL.md 대비 변경분 (05 7절)
## DB 검토        # DB 경로 변경 시에만 (09 참조)
## 결정           # 선택과 버린 대안, 한 줄씩
## 결과           # 완료 후: 무엇이 바뀌었나, 남은 것
```

- 기획 절은 구현 계획. PO 가 준 기획서·요구사항을 입력으로 받아 개발을 어떻게 진행할지 정함 (`02` 3절)
- 기획 절의 하위 항목 (`feat` 필수 항목은 굵게)

| 항목 | 내용 | 필요한 경우 |
|---|---|---|
| **요구사항 출처** | PO 기획서·요구사항의 위치(링크 또는 파일)와 기준 시점 | 모든 `feat` |
| **요구사항 목록** | 출처에서 뽑은 동작을 `R1`, `R2` 로 번호 매김. 항목마다 검사 가능한 문장과 출처의 해당 부분 | 모든 `feat` |
| **확인 질문** | 출처에 없거나 모호한 것. 답과 답한 사람, 미답은 미정으로 표시 | 있을 때 |
| **영향 범위** | 바뀌는 모듈·API·테이블, 기존 동작에 주는 영향 | 모든 `feat` |
| **구현 방식** | 선택한 구조와 버린 대안, 이유 | 설계 선택이 있었을 때 |
| 흐름 | 정상·실패 흐름, 다이어그램 (`10` 3절) | 단계가 셋 이상이거나 외부 연동 |
| API 계약 | 요청·응답·오류 코드, OpenAPI 변경분 | API 추가·변경 |
| 데이터 | 테이블·필드·제약, 마이그레이션 | DB 변경 |
| **예외와 경계** | 출처가 다루지 않은 경우의 처리: 빈 값, 중복, 동시 요청, 권한 없음, 외부 장애 | 모든 `feat` |
| **테스트 계획** | 요구사항 번호별 확인 방법(단위·통합·API·수동) | 모든 `feat` |
| 작업 분할 | PR 단위, 순서, 각 PR 이 채우는 요구사항 번호 | 여러 PR |

- 요구사항의 원본은 PO 의 문서. 플랫폼은 그 문서를 만들거나 고치지 않고, 뽑은 목록과 출처만 기록
- 요구사항 번호는 테스트와 연결: 테스트 이름이나 태그에 `R1` 을 표시. 자동 테스트로 확인할 수 없는 항목은 `수동 확인` 으로 표시
- front-matter 는 4개 필드로 고정, 그 외 필드 추가 금지
- 문서 승인 상태(`draft`/`approved`) 없음. 승인은 PR 리뷰가 담당
- 작업과 문서의 연결: 브랜치 이름 `<type>/<name>` 이 `docs/work/<type>/<name>/WORK.md` 를 가리킴. gate 는 이 규칙으로만 문서를 찾음
- `WORK.md` 생략 조건은 gate 가 판정 (에이전트 판단 아님): 위험 경로 미변경이고 로직 변경 50라인 이하. 조건을 벗어나면 문서 없음으로 실패

## 3. 증거 `evidence`

- 위치: 대상 프로젝트 `.gatejigi/evidence/<tree-hash>.json` (git ignore, CI 는 artifact 로 보관)
- 키는 커밋이 아니라 내용 해시: 추적 파일과 미추적 파일을 포함한 작업 트리의 git tree 해시
  - 커밋하지 않은 상태에서도 검증·gate 가능 (커밋은 사용자 요청 시에만 하므로)
  - 커밋을 나누거나 합쳐도 내용이 같으면 증거 유효
- 생성 주체: `gatejigi verify` 만 생성. 에이전트·사람이 직접 쓰지 않음
- 항목: 검사 ID, 명령 해시, tree 해시, 상태, 소요 시간, 요약 수치(테스트 수, 발견 건수)
- 상태: `passed` / `failed` / `flaky` / `not_run` / `blocked`
  - Docker·DB 부재, 도구 미설치, 대상 언어 미지원, 시간 초과로 못 돌린 검사는 `blocked`, 통과로 취급하지 않음
  - 보안 검사의 `blocked` 는 CI 에서 실패 (`05` 2절)
  - 재시도로 통과한 검사는 `flaky`. 격리 목록(`03` 7절)에 없으면 gate 에서 실패로 취급
- 원문 출력 미저장. 실패 시 로그 경로만 기록
- 실행 이력: `gatejigi verify` 실행마다 `.gatejigi/runs.jsonl` 에 한 줄 추가 (시각, 작업 키, tree 해시, 검사별 상태). `04` 의 실사용 지표 원천
- 로컬 증거는 위조 가능하므로 빠른 피드백 용도. 최종 판정은 CI 재실행 결과

## 4. gate `gatejigi gate`

- 입력: 현재 작업 트리의 증거, `WORK.md` 의 `risk`, base 대비 변경 경로
- 판정 기준(위험 경로, DB 경로, 검사 정의, 격리 목록, 스캐너 기준선·예외, `THREAT-MODEL.md`, `CODEOWNERS`)은 base revision 에서 읽음. 같은 변경이 자기 기준을 낮추지 못하게 함 (`05` 3절)
- 필수 검사 결정. 아래 검사 이름은 도구가 아니라 검사 자리이며, 자리에 넣을 명령은 프로젝트의 `gatejigi.toml` 이 정함 (`12` 4절)

| 조건 | 필수 검사 |
|---|---|
| 모든 변경 | 정적 검사, 단위·구조 테스트, 비밀 스캔, 충돌 표시 잔존 검사 |
| 프로덕션 코드 변경 | 통합 테스트, 변경분 커버리지, 정적 보안 분석 |
| API 계약 변경 | API 자동 검증 (`03` T3) |
| 의존성 파일 변경 | 의존성 취약점 스캔, 버전 잠금 확인. 새 의존성 추가는 사람 확인 필요 (`05` 5절) |
| CI workflow 변경 | workflow 점검 (`05` 8절), 사람 확인 필요 |
| 스킬·hook·subagent 파일 변경 | 스킬 점검, `skills.lock` 해시 일치 |
| 판정 기준 파일 변경 | 이전 기준으로 판정, 사람 확인 필요 |
| 구조 변화 (새 최상위 폴더·모듈, 새 계층 간 의존, 새 프레임워크·라이브러리) | 사람 확인 필요 (`12` 6절) |
| DB 경로 변경 (`gatejigi.toml` 의 `db.paths`) | 마이그레이션 적용·안전성, 실행 계획, 응답 시간, DB 검토 절 (`09`) |
| `type: feat` | 기획 절의 필수 항목 존재, 요구사항 번호마다 대응 테스트 존재. `수동 확인` 항목은 사람 확인 필요 |
| `type: fix` | 회귀 증명 (`03` 5절) |
| `type: refactor` | 변경 전 통과하던 테스트의 재통과, API 계약 diff 없음 |
| `type: chore` | 정적 검사와 빌드. 의존성 변경이면 통합 테스트와 취약점 스캔 추가 |
| `risk: high` | `THREAT-MODEL.md` 존재, 위협 모델 절 존재, 사람 확인 필요 |
| 테스트 약화 신호 (`03` 6절) | 사람 확인 필요 |
| 회귀 증명이 `blocked` | 사람 확인 필요 |

- 위험 교차 검사: `risk: low` 선언인데 위험 경로(인증, 권한, 결제, 마이그레이션 등 `gatejigi.toml` 의 `risk.paths`) 변경 시 실패. 기존 플랫폼의 규칙 계승
- 유형 교차 검사: 선언한 유형과 실제 diff 가 어긋나면 실패

| 선언 | 어긋나는 diff |
|---|---|
| `chore` | 프로덕션 소스 경로 변경 |
| `refactor` | API 계약 파일 변경, 기존 테스트의 단언 변경 (후자는 사람 확인 필요) |
| `fix` | 새로 추가되거나 바뀐 테스트 없음 |
| `feat` | 기획 절의 요구사항 목록 없음, 미답 확인 질문이 남은 채 구현 변경 포함 |

- 증거의 tree 해시가 현재 작업 트리와 다르면 실패
- 출력: 통과 여부, 부족한 검사 목록, 각 검사를 실행하는 명령, 사람 확인 필요 항목

### 사람 확인 필요 항목

- 기계가 판정할 수 없는 항목은 gate 가 통과시키지 않고 "사람 확인 필요"로 출력
- 로컬: 목록을 보여 주고 push·PR 확인 단계에서 사용자에게 함께 제시
- CI: PR 에 `needs-human-ack` 라벨과 항목 목록을 남기고, 지정 검토자(CODEOWNERS)의 승인이 있어야 병합 가능하도록 branch protection 으로 강제
- `WORK.md` 에 적힌 사유나 에이전트가 남긴 기록은 검토자가 읽는 자료일 뿐, gate 통과 근거가 아님
- `verifier`·`attacker` subagent 의 결과와 "실행 중인 앱에서 확인함" 기록은 CI 가 재현할 수 없으므로 참고 기록으로만 취급. PR 본문에 첨부

## 5. 강제 지점

| 지점 | 방식 | 성격 |
|---|---|---|
| git hook | pre-commit 에서 비밀 스캔, pre-push 에서 `gatejigi gate`. 네 호스트와 사람 터미널에 동일 적용 | 로컬 1차 강제 |
| 호스트 guard hook | push·PR 직전 `gatejigi gate` 실행과 사용자 확인. 지원 호스트에만 (`08` 5절) | 더 이른 피드백 |
| CI | 같은 `gatejigi verify` + `gatejigi gate` 를 필수 status check 로 실행 | 최종 강제 |

- push·PR 은 gate 통과와 별개로 사용자 확인을 거침. guard hook 이 없는 호스트는 그 호스트의 승인 모드에 의존

## 6. 대상 프로젝트 설정 `gatejigi.toml`

```toml
[project]
base = "origin/main"

[checks.unit]
argv = ["./gradlew", "test", "--tests", "*unit*"]
tier = 1
timeout_sec = 300

[risk]
paths = ["**/auth/**", "**/security/**", "**/db/migration/**"]
```

- 명령은 `argv` 배열로만 정의, shell 미사용
- 검사 정의가 바뀌면 증거의 명령 해시가 달라져 기존 증거 무효
- 검사 정의·위험 경로 변경은 이전 기준으로 판정받고 지정 검토자 승인 후 적용 (`05` 3절)
- 보안 검사는 설정으로 끌 수 없음 (`05` 2절)

## 7. 기존 기능 처분

| 기존 | 처분 |
|---|---|
| light / work-v1 / full 계약 | `WORK.md` 하나로 통합 |
| PRD, TASK, API-SPEC, DECISIONS, TEST-PLAN, PR-BODY, RELEASE-NOTE, DEPLOY-CHECKLIST | 별도 문서는 삭제. 기획 내용(요구사항, 흐름, API 계약, 작업 분할)은 `WORK.md` 기획 절로 유지. API 계약의 원본은 OpenAPI 파일 |
| REVIEW, SECURITY-AUDIT, DB-REVIEW 문서와 `status` 승격 | 증거 항목과 `WORK.md` 의 조건부 절로 대체 |
| `feature_scaffold`, `feature_gate_check`, `handoff_validate`, `feature_archive` | `gatejigi gate` 로 대체 |
| 위험 교차 검사, 검증 프로필(argv, timeout) | 계승 |
| PR 로직 500라인 제한 | gate 의 경고 항목으로 계승 (실패 아님) |
| 검증 프로필 승인 절차 | 삭제 |

## 8. 구현자에게 맡기는 것

- 증거 JSON 스키마의 세부 필드명
- hook 이 명령 문자열에서 push·PR 을 식별하는 방법 (기존 `platform_hook.py` 의 파서 재사용 가능)
- CI workflow 의 job 분할

## 9. 구현 결정 (P0.5)

- 증거 JSON: `schema`, `tree`, `gatejigi_version`, `checks.<id>` 에 `status`, `command_hash`, `duration_ms`, `summary`, `log`, `note`
- tree 해시: 임시 index 를 HEAD 에서 시작해 `git add -A` 후 `write-tree`. `.gatejigi/` 는 항상 제외. 실제 index 는 복사하지 않음(같은 초 안에 다시 쓴 파일을 놓침)
- base 에 `gatejigi.toml` 이 없으면(첫 도입) 현재 파일로 판정하고 사람 확인 항목으로 출력. base 를 찾을 수 없으면 로컬은 같은 취급, CI 는 실패
- 검사가 작업 트리를 바꾸면 증거를 쓰지 않고 실패
- 비밀 스캔 대상은 무시 파일을 뺀 작업 트리 스냅샷. 명령은 `templates/defaults/checks.toml`
- `gatejigi.toml` 에 정의된 검사는 전부 필수. 조건부 필수, 유형 교차 검사, 격리 목록은 이후 단계
- 사람 확인 필요 항목은 gate 종료 코드에 영향을 주지 않음. CI 에서는 실행 요약에 기록
- 로직 변경 줄 수는 `*.md`, `docs/` 아래, `gatejigi.toml`, `gatejigi.lock`, setup 이 설치한 뒤 수정되지 않은 관리 파일을 뺀 추가·삭제 줄의 합. 테스트 파일 구분은 프로필 패턴이 생기는 P1 에서 반영
- `WORK.md` 의 `base` 필드는 형식만 검사. 비교 기준은 `--base`, CI 환경 값, `gatejigi.toml` 의 `project.base` 순
- 변경 경로와 줄 수는 실제 index 가 아니라 작업 트리 스냅샷 tree 를 base 와 비교해 구함. 이름 변경은 삭제와 추가로 취급. git 이 바이너리로 표시한 파일은 내용을 보고 텍스트면 양쪽 줄 수를 전부 셈
- `project.base` 가 원격 브랜치가 아니거나 base 쪽 설정과 값이 다르면 사람 확인 항목으로 출력. `--base` 와 CI 환경 값은 예외
- 관리 파일 제외는 `gatejigi.lock` 의 해시가 아니라 배포된 원본과 내용이 같은지로 판단
- 실행 위치는 저장소 최상위만 허용. submodule 로 등록되지 않은 중첩 저장소는 오류
- 검사 이름은 영문·숫자·`-`·`_` 만 허용. 로그 경로는 프로젝트 안인지 확인
- `pre-push` 는 작업 트리가 HEAD 와 같을 때만 통과. push 되는 것은 HEAD 이고 증거는 작업 트리 기준이기 때문
- 시간 초과 시 검사가 띄운 하위 프로세스까지 종료
