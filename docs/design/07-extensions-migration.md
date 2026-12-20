---
title: 기존 기능 처분·이행
status: draft
date: 2026-12-13
---

# 07. 기존 기능 처분·이행

## 1. 기존 MCP 도구 처분 요약

| 묶음 | 도구 | 처분 |
|---|---|---|
| 작업 문서 | `feature_scaffold`, `feature_gate_check`, `feature_list_artifacts`, `feature_archive`, `feature_render_view`, `handoff_validate` | `gatejigi gate` 로 대체 (`01`) |
| 역할 wrapper | `plan_run`, `backend_run`, `review_run`, `audit_run`, `qa_run`, `release_run`, `investment_run` | 삭제 (투자 기능은 이식하지 않음) |
| 프로젝트 | `project_init`, `project_list`, `project_register`, `project_unregister`, `project_rebind`, `project_use` | 삭제. 대상은 현재 디렉터리 |
| 실행 기록 | `run_*`, `runs_list` | 삭제 (`06`) |
| 관측 | `observe_*`, `otel_*`, `usage_*` | `gatejigi usage` 로 축소 (`06`) |
| 스킬 | `skill_*` | 플러그인 관리 + `skills.lock` (`02`, `05`) |
| 경험 | `experience_add`, `experience_list` | 삭제 (`04`) |
| 표준 | `standards_list`, `standards_read` | 삭제. 파일 직접 읽기 |
| 게시 | `confluence_*`, `notion_sync_feature`, `publish_*` | 이식하지 않음. 호스트에 설치된 문서 스킬 사용 |
| SPEC | `spec_*` | 삭제. SPEC 은 일반 markdown 으로 유지 |
| Apidog | `apidog_*` | 삭제 (`03`) |
| 그래프 | `graph_impact`, `graph_status` | 삭제. graphify 도입 여부는 미결정 (`02` 9절) |
| 진단 | `doctor`, `hello` | `gatejigi doctor` 하나로 축소 |

- 결과: MCP 서버 없음. 핵심은 CLI 명령 7개
  - `gatejigi setup`, `verify`, `gate`, `skill vet`, `usage`, `report`, `doctor`
  - 그 외 `eval`(변경 실험 `04`, 호스트 스모크 `08`), `worktrees`(병합된 worktree 정리, `02`)
- 기존 코드 약 15,000줄(서버) 중 이식 대상: 검증 실행, 위험 교차 검사, hook 명령 파서, 사용량 추출

## 2. 범위에서 빼는 것과 넣는 것

| 기능 | 결정 | 내용 |
|---|---|---|
| 투자 리서치 | 제외 (사용자 결정) | investment 역할, 템플릿, `investment_run` 을 이식하지 않음. 기존 저장소에만 남음 |
| 문서화(다이어그램, 게시, 외부 문서 받아 오기) | 제외 (사용자 결정) | 호스트에 설치된 다른 스킬을 사용. gatejigi 는 명령·스킬을 두지 않음 |
| DB 검토 | 1차 범위 (사용자 결정) | `09` |
| RAG(임베딩 검색) | 제외 (사용자 결정) | 코드는 이름·심볼 검색과 직접 읽기, 문서는 받아 온 것을 직접 읽음. 색인·임베딩 저장소를 두지 않음 |
| 코드 그래프(graphify) | 미결정 | P3 의 비교 실험 결과로 결정 (`02` 9절) |

- 별도 확장 플러그인은 현재 없음. 이후 개발과 무관한 기능이 생기면 핵심에 넣지 않고 별도 플러그인으로 분리

## 3. 이행 단계

| 단계 | 내용 | 완료 기준 |
|---|---|---|
| P0 뼈대 | 저장소 구조, 패키징, 모든 명령의 진입점, `gatejigi setup`/`doctor`, 네 호스트 탐지·설치 경로와 지원표 확정, 저장소 CI(workflow 보안 규칙 포함, `05` 8절), README (`11` 9절) | `11` 9절: 깨끗한 환경에서 설치 → `gatejigi setup` → `gatejigi doctor` 성공, 재실행 시 변경 없음, `uninstall` 로 원복 |
| P0.5 gate | `gatejigi verify`/`gate`, 증거 형식, git hook, guard hook, 비밀 스캔, base 기준 판정(`05` 3절) | 플랫폼 저장소 자신이 그 시점에 정의된 검사(lint, 단위 테스트)로 `gatejigi gate` 를 통과해야 push 가능 |
| P1 테스트 | 프로필 구조와 `generic`·`kotlin-gradle` 프로필(`12` 4절), `checks/` 템플릿, 기본 대상 프로젝트에 T0~T3 적용, 회귀 증명, 약화 감지, 사람 확인 라벨, 인증·인가 테스트, 정본 점검과 차단 규칙 추가 절차 (`03` 4절) | `03` 11절 |
| P2 보안 | 스캔 도구 연결(지적 지문과 기준선 포함), 의존성 점검(패키지 실존 확인 포함), `skill vet` 과 점검기 선택, `skills.lock`, `THREAT-MODEL.md`, 증거 등급, 판정 상태 미완, 보안 통제 제거 감지, guard 규칙 묶음과 프로젝트 규칙 형식, git hook 관리 도구 연동, CI 결과 출력(항목의 파일·줄 구조화 포함), 스캐너 결과 SARIF 수용, 약화 감지 신호 추가(조용한 실패, 테스트 변경 없는 로직 변경, Kotlin 테스트 패턴 보강), 스킬 점검기 비교 시험 | `05` 12절 중 스캔·의존성·`skills.lock`·위협 모델 항목 |
| P3 평가 | 기존 과제 이식, 보안 행동 케이스, L2 gate, 기준선 | 이식한 과제와 보안 행동 케이스가 실행되고 L2 가 PR 에서 동작 |
| P4 DB 검토 | DB 검사 4종, `db-review` 스킬, gate 연결 | `09` 7절 |
| P5 스킬 | `learn-project`·`architect` 스킬(`12`), 라우터, playbook 10개(유형 4, 공통 6), `plan` 스킬과 요구사항-테스트 대응 검사(완료 조건이 가리키는 테스트 실존 확인, 시나리오·미답 표기·선행 표기와 번호 대조 포함), 거르기 단계의 기각 부류, 생성 테스트 유지 기준, 작업 종료 단계 hook, `attacker` 결과 형식, 일반 스킬 작성(외부 스킬 참고, `02` 5절), subagent 2개, 네 호스트 설치 확인 | 각 playbook 에 평가 케이스와 ablation 결과, `04` 5절 케이스 통과, `08` 8절 |
| P6 관측 | 사용량 hook, `gatejigi usage`, `gatejigi report` | `06` 6절, `04` 의 주간 지표 출력 |

- 단계 완료 기준은 그 단계까지 만든 산출물로만 판정. 기능별 문서의 성공 기준 중 뒤 단계 산출물이 필요한 항목은 위 표의 해당 단계에서 충족
- 순서 근거
  - P0~P4 가 강제 계층. 스킬(P5)보다 먼저 만들어야 스킬 효과를 측정 가능
  - P5 는 P3 의 평가가 있어야 채택·삭제를 근거로 결정 가능
  - 보안(P2)을 평가(P3)보다 앞에 둠. 스킬을 작성하는 P5 전에 `skill vet` 이 있어야 하고, 평가를 CI 에서 돌리기 전에 CI 보안 규칙이 있어야 함
  - 보안 항목은 P2 에 몰지 않고 P0 부터 나눠 넣음 (`05` 11절)
  - 비슷한 프로젝트 검토에서 채택한 항목은 `docs/research/similar-projects-review.md` 3절 표의 단계에 배치. 영역별 도구 검토의 채택 항목은 `docs/research/similar-tools-by-area-review.md` 3절 표
- 각 단계는 독립 PR 묶음. 단계마다 별도 계획 수립

## 4. 병행 운영

- 기존 agent-platform 저장소는 수정하지 않고 유지
- 기본 대상 프로젝트는 P1 완료 시점부터 신규 플랫폼의 검사를 사용
- 기존 플랫폼 사용 중단 시점: P5 완료 후, 진행 중인 작업 문서가 없을 때
- 기존 대상 프로젝트의 `docs/<type>/<name>/` 문서는 그대로 보존, 변환하지 않음

## 5. 위험

| 위험 | 대응 |
|---|---|
| 기획이 형식만 채워짐 | 요구사항을 테스트와 번호로 연결, 평가에 기획 케이스 (`04`) |
| 문서 승인 단계가 없어져 검토가 약해짐 | PR 리뷰 일원화, `risk: high` 는 위협 모델과 독립 검토 필수 |
| 같은 PR 에서 판정 기준을 낮춤 | 기준 파일을 base 에서 읽고 변경은 지정 검토자 승인 (`05` 3절) |
| 필수 보안 검사가 작업을 느리게 함 | 변경 경로에 해당하는 검사만 실행, 전체 스캔은 주간 |
| 평가 비용 증가 | PR 은 태그 부분 집합, 전체는 주간, 비용 상한 |
| 외부 스킬·플러그인 변경으로 동작이 달라짐 | 버전·커밋 고정, 갱신 시 L2 평가 |
| 호스트 기능(내장 평가, hook 입력 형식) 변경 | 호스트 의존 지점을 `gatejigi` 의 얇은 어댑터 한 곳에 모음 |
| 호스트별 기능 차이 | 강제력은 `gatejigi`·git hook·CI 에 두고, hook·평가·관측 차이는 `08` 지원표로 명시 |
| 스킬을 읽지 못하는 호스트 존재 | `AGENTS.md` 에 playbook 경로를 적어 직접 읽게 하는 대체 경로 |
| 스킬·검사가 첫 프로필(Kotlin)에 치우침 | 핵심에 언어 이름 금지를 CI 로 검사, 두 번째 언어 fixture 로 평가 (`12` 9절) |
| Kotlin 변이 테스트의 무료 도구 한계 | T4 를 참고 지표로만 두고 gate 에서 제외 |

## 6. 미결 사항

- `00` 10절의 D2~D5 확인
- `08` 5절 지원표의 "확인 필요" 항목을 P0 에서 확정
- 코드 그래프 도입 여부 (P3 평가 결과 후)
