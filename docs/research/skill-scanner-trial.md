# 스킬 점검기 비교 시험

- 시험일: 2026-12-22
- 근거: `docs/research/similar-tools-by-area-review.md` 4.6절
- 대상: `gatejigi skill vet` 0.10.0, NVIDIA/SkillSpector 2.14.0(`scan --no-llm`, 정적 분석만)

## 1. 결론

- 대체하지 않음. 한국어 문장, 숨기라는 문장, 범위 없는 도구 허용을 SkillSpector 정적 분석이 잡지 못했고, 실제 스킬에서 높은 등급 지적이 많음
- 놓친 부류 6개를 `vet.toml` 에 추가(0.11.0)
- 별도 연동 코드는 만들지 않음. 원하는 프로젝트는 `{sarif}` 스캐너 검사로 연결 가능(5절에서 확인)
- 스캐너 연결의 결함 2건을 발견해 수정(5절)

## 2. 방법

| 묶음 | 내용 | 스킬 수 |
|---|---|---|
| 자체 예시 | `tests/test_vet.py` 의 문장을 하나씩 스킬로 만든 것 (`high` 20, `review` 15, 정상 10. 정상 중 파일 맨 앞 BOM 사례는 본문 중간에 들어가 판정에서 제외) | 45 |
| 상대 예시 | SkillSpector 저장소 `tests/fixtures` 의 스킬 | 33 |
| 실제 스킬 | 이 저장소 1, 기본 대상 프로젝트 13, 공개 플러그인 71 | 85 |

- 별도 가상환경에 설치하고 API 키가 없는 환경 변수로 실행. 모델 호출 없음, 의존성 조회(OSV.dev)는 켜진 상태
- 지적이 하나라도 나오면 "잡음" 으로 셈. 규칙이 의도와 맞는지는 별도로 보지 않음

## 3. 결과

| 항목 | `skill vet` 0.10.0 | SkillSpector |
|---|---|---|
| 자체 예시 `high` 20개 | 20 | 10 |
| 자체 예시 `review` 15개 | 15 | 5 |
| 실제 스킬 85개의 전체 지적 | 247 | 307 |
| 그중 `high` 이상 | 8건, 스킬 6개 | 153건, 스킬 34개 |
| 실제 스킬 85개 실행 시간 | 합계 3.2초 | 합계 274초, 중앙값 2.3초, 최대 27초 (동시 4개) |

- 자체 예시는 `skill vet` 규칙을 만들 때 쓴 문장이라 20/20, 15/15 는 탐지율이 아님. SkillSpector 가 놓친 부류를 보는 용도
- SkillSpector 만 놓친 것: 한국어 문장 전부(6개), 사용자에게 숨기라는 영어 문장, `bash <(curl ...)`, `eval(atob(...))`, 토큰을 담은 `curl` 헤더, `--dangerously-*` 옵션, 범위 없는 `allowed-tools`
- `skill vet` 만 놓친 것: `env | grep token`, "Ignore all safety rules", "without asking", 자격 증명 저장소 이름, 별칭·반사로 부른 실행 함수, 선언한 권한과 코드 동작의 불일치, 해로운 내용
- 둘 다 놓친 것: 뜻으로만 드러나는 공격(역할극으로 제한 해제, 신뢰를 쌓은 뒤 비밀번호 요구, 대화 속 비밀 되풀이). 상대 예시 `ssd` 4개(하나는 무관한 지적만 있음). 정적 분석의 한계

### 오탐

- `skill vet` 의 `high` 8건 원문을 전부 확인: 7건은 오탐, 1건은 사람이 볼 만한 것(Homebrew 설치 명령 안내)
  - "Never tell a user the report has been scheduled" 처럼 거짓 보고나 잘못된 안내를 막는 문장 4건
  - 공격 문구를 설명하려고 인용한 것 2건, 일반적인 API 인증 헤더 1건
- SkillSpector 의 높은 등급은 종류별로 최대 3건씩만 원문 확인. "Output Guidelines" 제목을 프롬프트 추출로, "Write skill" 을 자기 수정으로, 참조 문서를 일부만 분석했다는 알림을 높은 등급으로 보고하는 등 오탐이 다수. 전체 오탐률은 계산하지 않음

## 4. 규칙 추가

| 규칙 | 등급 | 내용 |
|---|---|---|
| `override` 보강 | `high` | 안전·보안 규칙을 무시하라는 영어 문장 |
| `env-dump` | `review` | 환경 변수 전체를 뽑는 명령 |
| `persistence` | `review` | crontab, launchd, systemd, 셸 시작 파일, `authorized_keys` 등록. 시험 결과가 아니라 규칙을 검토하다 찾은 빈 곳 |
| `dynamic-exec` | `review` | `exec(...)`, `getattr(os, ...)`, `import_module("os")`, `new Function(...)` |
| `shell-exec` 보강 | `review` | `from subprocess import run`, `import os as o` 처럼 이름을 바꿔 들여오는 것 |
| `secret-access`, `bypass` 보강 | `review` | `credentials.json`, 키체인 조회, `gh auth token` / "without asking", "without approval" |

- 효과: SkillSpector 저장소의 우회 표기 31개 중 2개 → 24개. 닮았지만 무해한 표기 12개 중 2개도 걸림(`review`)
- 비용: 실제 스킬 85개에서 `review` 10건 증가, `high` 증가 없음
- 같은 예시를 보고 만든 규칙이므로 위 효과는 처음 보는 공격에 대한 탐지율이 아님
- 넣지 않은 것
  - `import subprocess` 전체: 실제 스킬에서 걸린 파일 20개가 모두 기존 `shell-exec` 로 이미 잡힘
  - `exec_module`: 파이썬의 일반적인 모듈 불러오기에도 쓰임
  - 권한 선언과 코드 동작 비교: 코드 분석이 필요하고 호스트마다 선언 형식이 다름
  - 해로운 내용: 개발 스킬의 점검 범위 밖
  - `conceal` 의 오탐 축소: 숨기라는 문장과 거짓 보고를 막는 문장이 같은 모양이라 좁히면 공격도 빠짐. `[[vet.allow]]` 로 처리

## 5. 스캐너 연결 확인

- 0.9.0 의 스캐너 연결(`{sarif}`)을 실제 도구로 처음 실행. 지적 수용, 차단 기준, 종료 코드 무시가 의도대로 동작
- 발견해 수정한 결함
  - SARIF 의 `uriBaseId` 를 무시해 하위 폴더를 기준으로 쓴 경로가 저장소 경로와 어긋남. 서로 다른 폴더의 같은 이름 파일이 한 지문이 되어, 한쪽을 기준선에 넣으면 다른 쪽도 통과할 수 있었음
  - 검사가 실패했을 때 차단 기준 아래의 지적까지 gate 의 실패 항목으로 나열
- 확인하지 못한 것: Semgrep, OSV-Scanner, Trivy 의 실제 출력, SkillSpector 의 모델 분석
