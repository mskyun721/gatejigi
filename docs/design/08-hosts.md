---
title: 호스트 지원
status: draft
date: 2026-12-12
---

# 08. 호스트 지원 (Claude Code, Codex, Gemini CLI, Copilot CLI)

## 1. 목적

- 요구: 네 CLI 호스트 모두에서 사용 가능해야 함
- 요구: CLI 호스트 없이 모델 API 만으로도 같은 개발 흐름을 실행할 수 있어야 함 (10절)
- 기존 방식의 문제: 역할 지침 원본에서 호스트별 adapter 를 생성(`sync_hosts.py`)해 생성물과 동기화 검사가 고착의 원인
- 신규 원칙: 호스트마다 다른 것을 만들지 않고, **호스트와 무관한 층에 강제력을 두고 호스트별로는 같은 파일을 놓기만 함**

## 2. 세 층

| 층 | 내용 | 호스트 의존 |
|---|---|---|
| 강제 층 | `gatejigi` CLI, `gatejigi.toml`, git hook, CI | 없음. 네 호스트 동일 |
| 지침 층 | `skills/` 의 `SKILL.md`, 대상 프로젝트의 `AGENTS.md` | 없음. 같은 파일을 호스트별 위치에 설치 |
| 편의 층 | guard hook, subagent 정의, 내장 평가, 사용량 자동 기록 | 있음. 호스트가 지원하는 만큼만 |

- 편의 층이 없는 호스트에서도 gate·테스트·보안 스캔은 강제 층으로 동일하게 적용
- 따라서 호스트 간 차이는 "얼마나 일찍 막히는가"이지 "막히는가"가 아님

## 3. 강제 층: 로컬 강제 지점 변경

- 로컬 1차 강제를 호스트 hook 에서 git hook 으로 이동 (`01` 5절 갱신)

| 지점 | 방식 | 적용 호스트 |
|---|---|---|
| pre-commit | 비밀 스캔 | 전부 |
| pre-push | `gatejigi gate` | 전부 |
| CI | `gatejigi verify` + `gatejigi gate`, 사람 확인 라벨 | 전부 |
| 호스트 guard hook | push 전 gate, 비밀 파일 접근 거부, 위험 명령 확인 | 지원 호스트만 |

- `gatejigi setup` 이 git hook 설치를 제안, 설치는 사용자 확인 후
- git hook 은 `--no-verify` 로 우회 가능하므로 최종 강제는 CI

## 4. 지침 층: 설치 방식

- 원본은 `skills/` 하나. 호스트별 변환·생성 없음
- `gatejigi setup` 이 설치된 호스트를 탐지해 한 번에 설치 (`11` 4절). 특정 호스트만 지정하려면 `--host <claude|codex|gemini|copilot>`
  - 같은 `SKILL.md` 폴더를 해당 호스트의 스킬 위치에 복사
  - 설치한 파일의 해시를 `gatejigi.lock` 에 기록, `gatejigi setup --check` 가 원본과 불일치를 보고
- Claude Code 는 플러그인으로도 설치 가능 (같은 `skills/` 를 가리킴)
- 스킬 본문 작성 규칙
  - 특정 호스트의 도구 이름을 쓰지 않고 행동으로 기술 ("별도 실행으로 분리해 확인", "파일 검색")
  - 이 규칙은 저장소 CI 가 검사: 스킬 본문에 호스트 전용 용어 목록의 단어가 있으면 실패 (pstack 의 생성 스크립트가 쓰는 방식을 차용하되, 치환 대신 금지)
  - 호스트 전용 기능이 필요한 단계는 "지원하지 않으면 같은 세션에서 수행하고 그 사실을 보고"로 대체 경로 명시
  - 진입은 `/work` 호출 또는 description 일치. 슬래시 호출이 없는 호스트는 "work 스킬로 진행" 같은 문장으로 호출
- 항상 로드되는 지침
  - 대상 프로젝트의 `AGENTS.md` 는 대상 프로젝트 소유. 플랫폼은 10줄 이내의 권장 문단(스킬 위치, gate 명령)만 제안
  - Claude Code 는 `CLAUDE.md` 에서 `AGENTS.md` 를 가져오는 한 줄로 연결

## 5. 편의 층: 호스트별 지원표

| 기능 | Claude Code | Codex | Gemini CLI | Copilot CLI |
|---|---|---|---|---|
| 스킬(`SKILL.md`) | 지원 (`.claude/skills`) | 지원 (`.agents/skills`) | 확인 필요 (`.gemini/skills` 잠정) | 지원 (`.github/skills`) |
| `AGENTS.md` 로드 | `CLAUDE.md` 경유 | 지원 | `GEMINI.md` 경유 | 지원 |
| guard hook | 지원 | 확인 필요 | 미지원 | 지원 (Claude 설정의 PreToolUse 실행, 신뢰한 폴더) |
| 작업 종료 단계 hook | 확인 필요 | 확인 필요 | 확인 필요 | 확인 필요 |
| subagent 분리 (`verifier`, `attacker`) | 지원 | 확인 필요 | 확인 필요 | 에이전트 정의 지원 |
| 내장 평가 | `claude plugin eval` | 없음 | 없음 | 없음 |
| 사용량 자동 기록 | 지원 | 세션 기록에서 추출 | 미지원 | 미지원 |

- "지원", "미지원"은 기존 플랫폼의 호스트 메모와 현재 설치된 CLI 에서 확인한 것
- 스킬 행의 확인 기록 (2026-12-13, 임시 저장소에 `gatejigi setup` 후 각 CLI 로 확인)
  - Codex 0.171.0: `codex debug prompt-input` 출력에 프로젝트의 `.agents/skills` 와 `work` 스킬 설명이 포함됨
  - Copilot CLI 1.0.102: `copilot skill list` 가 `work` 를 Project skills 로 표시. 도움말에 따르면 프로젝트의 `.github/skills`, `.agents/skills`, `.claude/skills` 를 모두 읽음
  - Gemini CLI 0.70.0: 확인하지 못함. 신뢰하지 않은 폴더에서는 프로젝트 스킬을 읽지 않아 `gemini skills list` 에 나타나지 않음. 폴더 신뢰 설정은 사용자 설정이라 바꾸지 않음
  - Claude Code 2.1.332: `.claude/skills` 는 문서화된 프로젝트 스킬 위치. `claude plugin validate` 통과
  - Copilot 이 세 위치를 모두 읽으므로 여러 호스트용으로 설치하면 같은 스킬이 여러 위치에 놓임. 목록에는 한 번만 표시됨
- guard hook 행의 확인 기록 (2026-12-16, 임시 저장소에 `gatejigi setup` 후 각 CLI 의 비대화 실행으로 확인)
  - Claude Code 2.1.332: `.claude/settings.json` 의 hook 이 실행되어 비밀 파일을 읽는 명령이 거부됨
  - Copilot CLI 1.0.102: `--trust-folder` 로 실행하면 `.claude/settings.json` 의 hook 이 실행되어 비밀 파일을 읽는 명령, 파일 보기, 파일 생성이 거부됨. 신뢰하지 않은 폴더에서는 프로젝트 hook 이 실행되지 않음
  - Copilot CLI 가 보내는 입력: Claude 도구 이름(`Bash`, `Read`, `Edit`, `Write`)과 `tool_input`. 파일 경로는 `path`, 수정 내용은 `old_str`·`new_str`, 생성 내용은 `file_text`
- 작업 종료 단계 hook: 호스트가 작업을 끝내려 할 때 `gatejigi hook stop` 을 실행. 변경이 있는데 현재 트리의 증거가 없거나 gate 가 실패이면 그 사실과 다시 실행할 명령을 에이전트에게 전달. 끝내는 것을 막는 강제 수단이 아니라 알림이며, 강제는 git hook 과 CI
- "확인 필요"는 직접 확인하지 않은 항목. P0 에서 각 CLI 의 현재 버전으로 확인해 표를 확정
- 스킬을 읽지 못하는 호스트가 있으면 그 호스트는 `AGENTS.md` 에 playbook 경로를 적어 직접 읽게 하는 방식으로 대체

## 6. 호스트 차이가 다른 문서에 주는 영향

- 평가 (`04`)
  - 스킬·지침의 효과 측정(L1, L2)은 Claude Code 의 내장 평가로 수행
  - 다른 호스트는 주간 스모크: 기본 과제 몇 개를 각 CLI 의 비대화 실행으로 돌리고 코드 채점만 적용 (`gatejigi eval --host`, 기존 `evals/auto.py` 의 실행 부분 이식)
  - 스모크 결과로 호스트·모델 우열을 단정하지 않음
- 보안 (`05`)
  - guard hook 이 없는 호스트는 그 호스트의 승인 모드·sandbox 설정을 `gatejigi setup` 이 안내
  - 보안 행동 평가는 Claude Code 기준. 다른 호스트는 스모크에 지시문 주입 케이스 1개 포함
- 관측 (`06`)
  - 사용량을 얻을 수 없는 호스트는 실행 사실만 기록하고 토큰은 `null`
- 교차 검증 (`02`)
  - 네 CLI 가 모두 설치된 환경에서는 `interrogate` 의 검토 좌석을 다른 벤더 CLI 의 비대화 실행으로 채움
  - 구현한 호스트와 다른 호스트가 검토하는 구성을 기본으로 권장
- 모델 지정 (`02` 7절)
  - 역할별 모델 규칙 파일은 Claude Code 용. 다른 호스트는 각자의 설정을 사용하고 플랫폼이 관리하지 않음

## 7. 기존 기능 처분

| 기존 | 처분 |
|---|---|
| `sync_hosts.py`, `sync_claude_settings.py` 의 adapter 생성 | 삭제. `gatejigi setup` 의 복사로 대체 |
| `.claude/agents/`, `.github/agents/`, `.gemini/commands/` 생성물 | 삭제. subagent 정의는 지원 호스트에만 같은 내용으로 제공 |
| `GEMINI.md` | 대상 프로젝트가 `AGENTS.md` 를 가져오는 한 줄로 유지 |
| `[AI: ...]` 태그, `preferred_cli`, `cli_models`, `host_models`, `routing` | 삭제. 사용 중인 호스트가 곧 실행 backend |
| 역할 wrapper 를 통한 다른 backend 위임 | 삭제. 교차 검증의 검토 좌석으로만 사용 |

## 8. 성공 기준

- 네 호스트 각각에서 같은 대상 프로젝트로 `fix` 작업 1건을 끝까지 수행하고 같은 gate 를 통과
- 호스트별 생성 파일 없음: 설치된 스킬이 원본과 바이트 단위로 동일
- 지원표의 "확인 필요"가 모두 확정

## 9. 구현자에게 맡기는 것

- 각 호스트의 스킬 설치 경로와 비대화 실행 옵션 확인
- 복사와 심볼릭 링크 중 선택
- 호스트별 승인 모드·sandbox 안내 문구

## 10. API 실행 (`gatejigi run`)

- 목적: 호스트 CLI 를 설치할 수 없는 환경(CI, 서버, 스크립트)에서 모델 API 로 작업 실행
- 위치: 세 층 중 편의 층. 강제 층(git hook, CI)은 그대로이며 API 실행도 같은 gate 를 거침
- 구성
  - 실행 루프: 요청 → 도구 호출 → 결과 반환을 모델이 끝낼 때까지 반복. 제공자와 도구를 모르는 독립 모듈
  - 제공자: 모델 API 하나를 감싸는 얇은 어댑터. 첫 제공자는 Claude API. 공식 SDK 사용, 선택 설치(`gatejigi[api]`)라 기본 설치의 의존성은 0개 유지
  - 도구: 파일 읽기·목록·검색, 파일 쓰기·수정, 명령 실행. 호스트 전용 기능 없음
- 지침 층 연결: 대상 프로젝트의 `AGENTS.md` 본문과 설치된 스킬의 이름·설명·경로를 시스템 지침에 포함. 스킬 본문은 모델이 필요할 때 읽음 (호스트와 같은 방식)
- 보안
  - 도구 호출마다 guard hook 과 같은 판별 함수를 프로세스 안에서 호출. hook 등록이 필요 없어 우회 경로가 하나 적음
  - 거부는 실행하지 않고 사유를 모델에 반환. 사용자 확인은 터미널에서 질문. 대화형 터미널이 아니면 확인 대상은 실행하지 않음. 확인을 생략하는 옵션 없음
  - 파일 도구는 프로젝트 밖 경로(심볼릭 링크 포함) 거부. 검색은 비밀 파일을 건너뜀
  - 모델이 실행하는 명령에 API 인증 환경 변수를 넘기지 않음. 인증 파일 폴더는 guard 의 비밀 파일 목록에 포함
  - 응답이 잘렸거나 거절된 턴의 도구 호출은 실행하지 않음
- 관측: 실행마다 모델, 턴 수, 토큰 사용량, 도구 호출 수를 `.gatejigi/runs/` 에 기록. 작업 내용·소스·도구 출력은 기록하지 않음 (`06`)
- 편의 층 지원표의 API 실행 열

| 기능 | API 실행 |
|---|---|
| 스킬(`SKILL.md`) | 목록을 지침에 싣고 본문은 파일 읽기로 사용 |
| `AGENTS.md` 로드 | 지원 |
| guard | 지원 (프로세스 안에서 판별) |
| subagent 분리 | 미지원 |
| 내장 평가 | 없음 |
| 사용량 자동 기록 | 지원 |

- 알려진 한계
  - 명령 실행은 격리되지 않음. guard 의 명령 판별 한계(`05` 14절)가 그대로 적용되므로 신뢰하지 않는 저장소는 격리 환경에서 실행
  - 대화 길이 관리(요약·압축) 없음. 턴 상한으로만 제한
  - 제공자는 Claude API 하나. 다른 벤더는 어댑터 추가로 확장
  - 실제 API 호출 검증은 인증 정보가 있는 환경에서 별도 수행 필요
