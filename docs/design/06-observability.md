---
title: 관측
status: draft
date: 2026-12-12
---

# 06. 관측

## 1. 목적

- 기존: `run_start/end/heartbeat/checkpoint` 수동 기록, OTel collector, transcript 귀속, 사용량 보고서, LLM 조회 화면. 관련 코드 약 2,500줄
- 유지할 요구: 실행 단위마다 모델과 토큰이 기록될 것
- 신규: 사람이나 에이전트가 기록 명령을 부르지 않아도 hook 이 자동 기록

## 2. 기록 방식

- hook: 세션 종료와 subagent 종료 시점에 실행
- 원천: 호스트가 남기는 세션 기록의 사용량 필드만 읽음
- 저장: 대상 프로젝트 `.gatejigi/usage.jsonl` (git ignore)
- 한 줄의 필드

| 필드 | 내용 |
|---|---|
| 시각 | 종료 시각 |
| 작업 키 | 브랜치 이름과 `WORK.md` 경로 |
| 구분 | 메인 세션 또는 subagent 이름 |
| 모델 | 모델 ID |
| 토큰 | 입력, 출력, 캐시 읽기, 캐시 쓰기 |
| 소요 | 벽시계 시간 |

- 미수집: 원문 프롬프트, 소스, 도구 출력
- 사용량을 읽지 못한 경우 0 으로 채우지 않고 `null` 과 사유 기록
- 기록 실패는 경고만 하고 작업을 막지 않음

## 3. 조회

- `gatejigi usage --since <날짜> [--by work|model|agent]`
- `gatejigi report` (`04` 6절)가 품질 지표와 함께 출력
- 벽시계 시간은 사람 대기 시간을 포함하므로 모델 지연으로 해석하지 않음

## 4. 선택 기능

- 호스트의 OpenTelemetry 내보내기를 켜면 외부 수집기로 전송 가능
- 플랫폼은 수집기 구성 파일을 제공하지 않음. 설정 방법만 README 에 기재

## 5. 기존 기능 처분

| 기존 | 처분 |
|---|---|
| `run_start/end/heartbeat/checkpoint/resume`, `runs_list` | 삭제. 재개는 호스트 세션 재개 사용 |
| `.local/state.db` | 삭제, `usage.jsonl` 로 대체 |
| `otel_collector`, `otel_summary`, `scripts/otel/` | 삭제 |
| `observe_capture` (원문 수집) | 삭제 |
| `observe_collect`, `native_sessions.py` | 사용량 추출 부분만 이식 |
| `usage_report`, `usage_summary`, `observe_efficiency` | `gatejigi usage`, `gatejigi report` 로 대체 |
| LLM 조회 화면(`llm_view`) | 삭제 |
| `models_refresh.py`, `role_tiers`, `model_tiers` | 삭제. 모델 지정은 `02` 7절 |

## 6. 성공 기준

- 수동 명령 없이 모든 세션과 subagent 의 모델·토큰이 기록
- 작업 키별 합계가 `gatejigi usage` 로 조회

## 7. 구현자에게 맡기는 것

- hook 이 받는 세션 기록 경로와 사용량 필드 위치 확인 (호스트 버전에 따라 다름)
- 한 세션이 여러 작업을 오간 경우의 귀속 규칙 (1차는 종료 시점 브랜치 기준)
