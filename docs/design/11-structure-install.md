---
title: 저장소 구조·패키징·설치
status: draft
date: 2026-12-13
---

# 11. 저장소 구조·패키징·설치

## 1. 목적

- 기존: 한 사람의 로컬 환경(절대 경로, 프로젝트 레지스트리, 개인 설정)에 맞춰 자란 구조. 다른 사람이 가져가려면 `setup.sh`, MCP 등록, 레지스트리 작성, 호스트별 동기화를 따로 해야 함
- 신규: 처음부터 배포물로 설계
  - 설치 1줄, 적용 1줄
  - 개인·회사 고유 값은 추적 파일에 없음
  - 구현은 뼈대(구조, 패키징, 설치 흐름)부터 만들고 기능을 채움

## 2. 배포 단위

- 배포물은 Python 패키지 `gatejigi` 하나. 스킬·템플릿·hook 을 패키지 데이터로 포함
  - 저장소를 clone 하지 않아도 설치만으로 전부 사용 가능
  - 네 호스트 모두 같은 경로로 설치 (`08`)
- 같은 저장소가 Claude Code 플러그인 형식도 만족 (루트의 `skills/`, `agents/`, `hooks/`, `.claude-plugin/`)
  - 용도: `claude plugin eval` 의 대상(`04`), 플러그인 설치를 선호하는 Claude Code 사용자
  - 원본은 하나이며 패키지 빌드 시 같은 폴더를 포함
- 내려받은 스크립트를 바로 실행하는 설치 방식(`curl | sh`)은 제공하지 않음 (`05` 의 금지 항목과 일관)

## 3. 저장소 구조

```
gatejigi/
├── README.md                    # 설치, 빠른 시작, 명령 요약
├── LICENSE
├── CHANGELOG.md
├── pyproject.toml               # 패키지 gatejigi, 진입점 gatejigi
├── CLAUDE.md                    # 이 저장소 개발용 지침 (배포 제외)
├── .claude-plugin/
│   ├── plugin.json
│   └── marketplace.json
├── skills/                      # 지침 층 원본
│   ├── work/
│   │   ├── SKILL.md             # 진입 스킬, 원칙 12개
│   │   └── playbooks/           # 유형 4개, 공통 6개
│   ├── db-review/
│   └── <일반 스킬>/              # 직접 작성. 원문 그대로 들인 것은 vendor/skills.lock 에 기록
├── agents/                      # verifier.md, attacker.md
├── hooks/                       # hooks.json (판별 로직은 src/gatejigi/security)
├── src/gatejigi/
│   ├── cli.py                   # 명령 진입점
│   ├── core/                    # config, diff, evidence, verify, gate, risk
│   ├── checks/                  # regression, weakening, worktype, db
│   ├── security/                # skill_vet, scanners
│   ├── hosts/                   # base, claude, codex, gemini, copilot
│   ├── setup/                   # detect, plan, apply, doctor
│   ├── usage/                   # 사용량 기록, report
├── templates/                   # 대상 프로젝트에 놓는 파일
│   ├── profiles/                # <이름>/profile.toml, gatejigi.toml (generic, kotlin-gradle)
│   ├── ci/                      # github-actions.yml
│   ├── githooks/                # pre-commit, pre-push
│   └── WORK.md
├── evals/                       # 평가 케이스, baseline.json
├── vendor/skills.lock
├── tests/
└── docs/
    ├── design/
    └── research/
```

- 구조 규칙
  - 호스트에 따라 달라지는 코드는 `src/gatejigi/hosts/` 에만 둠. 다른 모듈은 호스트 이름을 모름
  - 대상 프로젝트에 쓰이는 파일은 전부 `templates/` 또는 `skills/`·`agents/`·`hooks/` 에서 나옴. 코드 안에 파일 내용을 문자열로 두지 않음
  - `core/` 는 `checks/`, `security/`, `setup/` 을 import 하지 않음. 의존 방향은 바깥에서 안으로

## 4. 설치와 적용

```bash
# 1. 설치 (한 번)
uv tool install git+https://github.com/<owner>/<repo>     # 또는 pipx install

# 2. 적용 (대상 프로젝트마다)
cd <대상 프로젝트>
gatejigi setup
```

- 패키지 저장소(PyPI) 게시는 이름 확정 후 결정. 그 전까지 git 주소로 설치

### `gatejigi setup` 이 하는 일

| 순서 | 동작 | 결과 |
|---|---|---|
| 1 | 탐지 | 언어, 빌드 도구(Gradle, Maven, pyproject 등), 모듈 목록, 이미 있는 구조 문서와 lint 설정, 설치된 호스트 CLI, CI 종류 |
| 2 | 계획 출력 | 만들 파일·바꿀 파일 목록과 diff. 여기까지는 아무것도 쓰지 않음 |
| 3 | 확인 | 사용자 승인. `--yes` 로 생략, `--dry-run` 은 2에서 종료 |
| 4 | `gatejigi.toml` 생성 | 탐지한 프로필의 템플릿 기반. 이미 있으면 건드리지 않음 |
| 5 | 스킬 설치 | 탐지한 호스트 각각의 프로젝트 범위 위치에 복사 |
| 6 | git hook 설치 | pre-commit, pre-push. 기존 hook 이 있으면 덮지 않고 연결 방법 안내. hook 관리 도구가 있으면 직접 설치하지 않고 그 도구 설정에 넣을 내용을 출력 |
| 7 | CI workflow 추가 | 탐지한 CI 종류의 템플릿. 이미 있으면 건너뜀 |
| 8 | `.gitignore` 갱신 | `.gatejigi/` 추가 |
| 9 | 점검 | `gatejigi doctor` 실행, 부족한 외부 도구(스캐너 등)와 설치 방법 출력. 구조 문서가 없으면 `learn-project` 실행을 안내 (`12` 5절) |

- 옵션: `--profile <이름>`, `--host <목록>`, `--no-ci`, `--no-hooks`, `--scope user`
- 여러 번 실행해도 같은 결과 (멱등). 이미 적용된 항목은 건너뜀
- 쓰지 않는 것
  - 호스트의 권한·설정 파일: 권장 내용을 출력만 하고 사용자가 적용
  - 대상 프로젝트의 `AGENTS.md`·`CLAUDE.md` 본문: 권장 문단을 출력만 함
  - 대상 프로젝트 밖의 경로 (`--scope user` 를 명시한 경우 제외)
- git hook 관리 도구 연동
  - 감지 대상: `.pre-commit-config.yaml`, `lefthook.yml`, `.husky/`
  - 감지되면 `.git/hooks/` 에 쓰지 않고, 해당 도구 설정에 넣을 `gatejigi hook <단계>` 호출을 출력. 그 설정 파일은 gatejigi 가 수정하지 않음
  - pre-commit 용 hook 정의 파일을 gatejigi 저장소에 제공. 대상 프로젝트가 버전을 고정해 받으므로 실행 경로와 버전 어긋남 문제가 줄어듦
  - `gatejigi doctor` 가 관리 도구 설정의 호출 유무와 고정 버전 일치를 확인
  - 관리 도구가 없으면 직접 설치
- 외부 스캐너(gitleaks 등)는 자동 설치하지 않음. `gatejigi doctor` 가 누락을 알리고, 누락된 검사는 `blocked` 로 기록. 보안 검사의 `blocked` 는 CI 에서 실패하므로 CI 템플릿은 스캐너를 버전 고정으로 설치 (`05` 2절·8절)
- `gatejigi setup` 이 놓는 보안 파일: `THREAT-MODEL.md` 빈 틀, `CODEOWNERS` 예시(없을 때만), 최소 권한 workflow 템플릿

### 관리 파일 추적

- `gatejigi setup` 이 쓴 파일의 경로·해시·패키지 버전을 대상 프로젝트의 `gatejigi.lock` 에 기록 (추적 파일)
- `gatejigi setup --check`: 관리 파일이 원본과 달라졌는지 보고. CI 에서 사용 가능
- `gatejigi update`: 패키지 버전을 올린 뒤 관리 파일을 갱신. 사용자가 고친 파일은 덮지 않고 diff 를 보여 줌
- `gatejigi uninstall`: `gatejigi.lock` 에 기록된 파일만 제거. `gatejigi.toml` 과 `docs/work/` 는 남김

## 5. 설정 계층

| 계층 | 위치 | 추적 | 내용 |
|---|---|---|---|
| 기본값 | 패키지 내부 | - | 검사 정의의 기본, 위험 경로 기본 패턴 |
| 프로젝트 | 대상의 `gatejigi.toml` | 추적 | 검사 명령, 위험·DB 경로, 격리 목록, 고정할 `gatejigi` 버전 |
| 개인·환경 | 대상의 `.gatejigi/local.toml` | 미추적 | 개인 선호 |
| 비밀 | 환경 변수, OS 키링 | - | 토큰 |

- 추적 파일에 들어가면 안 되는 것: 절대 경로, 사용자 이름, 회사·프로젝트 이름, 사내 주소
- 저장소 CI 가 추적 파일에서 절대 홈 경로 패턴을 검사

## 6. 팀에서 쓰는 경우

- 한 사람이 `gatejigi setup` 을 실행하고 결과를 커밋
  - 커밋되는 것: `gatejigi.toml`, `gatejigi.lock`, 프로젝트 범위 스킬, CI workflow
  - 커밋되지 않는 것: git hook(개인 저장소 설정), `.gatejigi/`
- 다른 사람은 `gatejigi` 설치 후 `gatejigi setup` 을 실행하면 git hook 만 추가로 설치됨
- CI 는 `gatejigi.toml` 에 고정된 버전의 `gatejigi` 을 설치해 실행. 로컬과 CI 의 버전이 다르면 `gatejigi doctor` 가 경고
- `gatejigi` 을 설치하지 않은 사람도 스킬은 읽을 수 있고, gate 는 CI 에서 적용

## 7. 프로필

- 프로필 = `gatejigi.toml` 템플릿 + CI 템플릿 + 검사 도구 대응표 + 언어별 판정 패턴 + 스킬 참고 파일의 묶음. 상세는 `12` 4절
- 1차 제공: `kotlin-gradle`(기본 대상), `generic`(검사 명령을 비워 둔 최소 구성)
- 검사가 `argv` 명령으로 정의되므로 언어와 무관. 다른 스택은 `generic` 에서 명령만 채우면 됨
- 프로필 추가는 `templates/` 에 파일을 넣는 것으로 끝나야 함. 코드 수정이 필요하면 구조 위반

## 8. 버전과 배포

- 버전 규칙: 유의적 버전. `gatejigi.toml`·`gatejigi.lock`·증거 형식이 깨지는 변경은 주 버전 증가
- 릴리스: git 태그. 플러그인 버전과 패키지 버전을 같게 유지
- 릴리스 전 검사: 패키지 빌드, 깨끗한 임시 디렉터리에서 설치 후 `gatejigi setup --dry-run`, 평가 전체 실행(`04`)
- 형식 변환: 이전 버전의 `gatejigi.toml` 은 `gatejigi update` 가 변환, 변환 불가 시 중단하고 안내

## 9. 뼈대 우선 구현 (P0)

- 기능보다 구조를 먼저 고정
  - 3절의 폴더와 빈 모듈, `pyproject.toml`, 패키지 데이터 포함 설정
  - 모든 명령의 진입점과 도움말. 미구현 명령은 "미구현"을 출력하고 종료 코드 2
  - `gatejigi setup --dry-run` 과 `gatejigi doctor` 는 P0 에서 실제 동작
  - `hosts/` 의 공통 인터페이스와 네 호스트의 탐지·설치 경로
  - 저장소 자체 CI: lint, 단위 테스트, 깨끗한 환경 설치 시험, 플러그인 형식 검증(`claude plugin validate`)
  - 문서 대조 검사: README 의 명령·스킬 이름·개수·링크가 실물과 맞는지, 스킬 본문에 호스트 전용 용어가 없는지 (`08` 4절)
  - README: 설치와 `gatejigi setup` 까지
- P0 완료 기준
  - 빈 디렉터리와 샘플 Gradle 프로젝트에서 설치 → `gatejigi setup` → `gatejigi doctor` 가 오류 없이 끝남
  - 두 번째 `gatejigi setup` 이 아무것도 바꾸지 않음
  - `gatejigi uninstall` 후 `gatejigi.toml` 외 관리 파일이 남지 않음

## 10. 기존 기능 처분

| 기존 | 처분 |
|---|---|
| `scripts/setup.sh`, MCP 등록 절차 | `gatejigi setup` 으로 대체 |
| `.agent-projects.json`, `.agent-config.json` | `gatejigi.toml`, `.gatejigi/local.toml` |
| `mcp-server/` 패키지 구조 | `src/gatejigi/` 로 재구성. MCP 서버 없음 |
| `standards/`, `templates/`(문서 템플릿 18종), `workflows/` | `skills/`, `templates/`(대상에 놓는 파일만) |
| `init-project`, `/doctor`, `project_init` | `gatejigi setup`, `gatejigi doctor` |

## 11. 성공 기준

- 이 저장소를 처음 보는 사람이 README 의 두 줄로 자기 프로젝트에 적용 가능
- 추적 파일에 개인·회사 고유 값 0건
- 관리 파일 전부가 `gatejigi.lock` 으로 추적되고 `gatejigi uninstall` 로 원복

## 12. 구현자에게 맡기는 것

- 패키지 빌드 도구와 패키지 데이터 포함 방식
- `gatejigi.lock` 형식
- 공개 저장소 이름과 패키지 이름 (현재 이름은 임시)
