---
kind: manual
title: gatejigi 설치와 사용
status: draft
date: 2026-12-25
---

# gatejigi 설치와 사용

## 개요

- 대상 독자: gatejigi 를 자기 프로젝트에 처음 붙여 쓰려는 개발자
- 다루는 것: 설치, 프로젝트 적용, 작업 하나를 시작해 push 하기까지의 순서, 자주 보는 오류
- 다루지 않는 것: 검사별 세부 규칙과 설정 항목 전체. 이 내용은 `README.md` 에 있음
- gatejigi 가 하는 일: 검사를 실행해 증거를 남기고(`verify`), 그 증거로 통과 여부를 판정하고(`gate`), 커밋·push·CI 시점에 그 판정을 강제함
- gatejigi 가 하지 않는 일: 코드 작성, 문서 작성과 게시, 다이어그램
- 예시 출력의 출처: 0.12.0 을 임시 프로젝트(소스 1개, 테스트 1개, 프로필 `generic`)에 적용해 실행한 결과 (2026-12-25, macOS)

## 시작하기 전에

| 필요한 것 | 조건 | 없을 때 |
|---|---|---|
| Python | 3.11 이상 | 설치 불가 |
| `uv` 또는 `pipx` | 버전 조건 없음 | 설치 명령을 실행할 수 없음 |
| git 저장소 | 원격 `origin` 과 기준 브랜치(`origin/main`) | 변경을 비교할 기준이 없음 |
| gitleaks | 버전 조건 없음. macOS 는 `brew install gitleaks` | 로컬 판정이 "미완" 으로 남고 CI 에서는 실패 |
| 호스트 CLI | 1개 이상(claude, codex, gemini, copilot). API 로만 쓰면 불필요 | 스킬과 guard hook 을 쓸 대상이 없음 |

- `gatejigi` 실행 파일은 `PATH` 에 있어야 함. git hook 이 `gatejigi` 를 이름으로 호출하기 때문

## 사용 방법

### 설치하기

```bash
uv tool install git+https://github.com/mskyun721/gatejigi
gatejigi --version
```

```
gatejigi 0.12.0
```

- `pipx install git+https://github.com/mskyun721/gatejigi` 로도 설치 가능
- API 실행(`gatejigi run`)까지 쓰려면 `uv tool install "gatejigi[api] @ git+https://github.com/mskyun721/gatejigi"`
- 확인하지 못함: 위 `uv tool install` 명령은 이 문서를 쓰면서 실행하지 않음. 예시 출력은 저장소의 개발 환경(`uv sync`)에서 실행한 결과

### 프로젝트에 적용하기

1. 무엇을 쓸지 먼저 확인

```bash
cd <대상 프로젝트>
gatejigi setup --dry-run
```

```
프로필: generic
  create  gatejigi.toml
  create  THREAT-MODEL.md
  create  .claude/skills/plan/SKILL.md
  create  .claude/skills/tdd/SKILL.md
  create  .claude/skills/work/SKILL.md
  create  .git/hooks/pre-commit
  create  .git/hooks/pre-push
  create  .claude/settings.json
  skip    guard hook (gemini)  (guard hook 미지원: 승인 모드·sandbox 설정에 의존)
  create  .github/workflows/gatejigi.yml
  append  .gitignore
권장 deny 규칙 (claude): .claude/settings.json 에 직접 추가
```

- 위 출력은 일부만 옮긴 것. 설치된 호스트마다 스킬 줄이 더 나옴(`.agents/skills`, `.gemini/skills`, `.github/skills`)
- 마지막에 출력되는 권장 deny 규칙은 gatejigi 가 써 주지 않음. 붙여 넣을 수 있는 JSON 형태로 출력되므로 그 내용을 호스트 설정 파일(claude 는 `.claude/settings.json`)의 같은 키에 직접 추가

2. 적용

```bash
gatejigi setup          # 계획을 보여 주고 확인을 받음. 확인을 생략하려면 --yes
```

3. 상태 점검

```bash
gatejigi doctor
```

```
[ok] config: gatejigi.toml 읽힘
[ok] version: gatejigi 0.12.0
[ok] managed-files: 9개 일치
[ok] git-hooks: pre-commit, pre-push
[ok] guard: claude, copilot
[ok] usage: claude
[warn] deny-rules: 권장 deny 규칙 없음: claude 11개 (gatejigi setup --dry-run 이 목록을 출력)
[ok] scanner: gitleaks
[warn] threat-model: THREAT-MODEL.md 가 빈 틀 그대로임: risk: high 작업의 gate 가 실패함
```

- `[warn]` 은 적용 실패가 아님. 각 줄의 괄호 안 안내대로 처리
- CI, git hook, guard hook 을 빼고 적용하려면 `--no-ci`, `--no-hooks`, `--no-guard`

### 검사 명령 채우기

- `gatejigi setup` 이 만든 `gatejigi.toml` 은 검사 자리가 주석으로 비어 있음. `static` 과 `unit` 을 채우지 않으면 gate 가 실패
- 프로젝트의 lint 명령과 단위 테스트 명령을 `argv` 배열로 기록

```toml
[checks.static]
argv = ["python3", "-m", "compileall", "-q", "src", "tests"]
timeout_sec = 120

[checks.unit]
argv = ["python3", "-m", "unittest", "discover", "-s", "tests"]
timeout_sec = 300
```

- 위 명령은 예시 프로젝트의 것. 어떤 언어든 자기 프로젝트의 lint 명령과 테스트 명령을 인자 단위로 나눠 기록
- 버그 수정(`fix/<name>` 브랜치)을 할 프로젝트는 `[checks.regression]` 도 채움. 비어 있으면 `fix` 작업의 gate 가 실패
- 리팩토링(`refactor/<name>` 브랜치)의 동작 보존 확인(`gatejigi verify --prove-behavior`)도 같은 명령을 사용. 확인하지 않으면 gate 가 사람 확인으로 출력
- 위험 경로는 `[risk] paths` 에 있음. 기본값은 `**/auth/**`, `**/security/**`

### 적용 내용을 기준 브랜치에 올리기

- 판정 기준(`gatejigi.toml`)은 기준 브랜치(`origin/main`)에서 읽음. 적용한 내용을 먼저 병합해야 이후 작업이 그 기준으로 판정됨

```bash
git checkout -b chore/gatejigi-setup
git add -A
git commit -m "chore: gatejigi 적용"
gatejigi verify
gatejigi gate
git push -u origin chore/gatejigi-setup     # 이후 PR 로 병합
```

```
gate: 통과
사람 확인 필요:
  - 기준 파일 첫 도입: 현재 파일로 판정함 (gatejigi.toml)
  - 판정 기준·CI 파일 변경: .github/workflows/gatejigi.yml
  - 판정 기준·CI 파일 변경: THREAT-MODEL.md
```

- 첫 적용에서는 "기준 파일 첫 도입" 이 나오는 것이 정상
- gitleaks 가 없으면 판정이 `gate: 미완` 으로 나오고 "판정하지 못함" 에 `secrets` 줄이 추가됨

### 작업 하나 진행하기

1. 브랜치 만들기. 이름은 `<type>/<name>`, `<type>` 은 `feat`, `fix`, `refactor`, `chore`

```bash
git checkout -b feat/subtract
```

2. 작업 문서가 필요한지 판단

| 상황 | 작업 문서 |
|---|---|
| `chore` 작업 | 불필요 |
| 위험 경로를 건드리지 않고 로직 변경 50줄 이하 | 불필요 |
| 로직 변경 50줄 초과 | `docs/work/<type>/<name>/WORK.md` 필요 |
| 위험 경로 변경 | 필요. `risk: high`, 사유, `## 위협 모델` 절 포함 |

- 줄 수는 gate 가 센 값 기준. 예시 프로젝트에서는 소스와 테스트 변경을 합쳐 141줄로 셈
- 최소 형식은 아래와 같음. 예시 프로젝트에서 이 형식으로 "WORK.md 없음" 실패가 사라짐

```markdown
---
type: feat
risk: low
base: origin/main
---
## 목표

- 연산 함수 20개 추가

## 범위 / 비범위

- 범위: `src/calc.py`, `tests/test_calc.py`

## 완료 조건

- 단위 테스트 통과

## 결정

- 없음

## 결과

- 상태: 구현 완료
```

- `risk: high` 일 때의 추가 절과 `## 기획` 절 작성법은 `README.md` 의 "작업 문서", "위협 모델" 절

3. 구현. 동작이 바뀌는 코드는 테스트를 함께 변경. 테스트 없이 로직만 바꾸면 gate 가 아래처럼 알림

```
사람 확인 필요:
  - 테스트 변경 없는 로직 변경: 4줄
```

4. 검사 실행과 판정

```bash
gatejigi verify
gatejigi gate
```

```
[passed] conflicts (0.1s)
[passed] skills (0.0s)
[passed] secrets (0.0s)
[passed] static (0.0s)
[passed] unit (0.0s)
gate: 통과
```

| 판정 | 종료 코드 | 다음 행동 |
|---|---|---|
| 통과 | 0 | 커밋 후 push |
| 실패 | 1 | 출력된 실패 항목을 고치고 `gatejigi verify` 부터 다시 |
| 미완 | 2 | 실행하지 못한 검사의 도구를 설치. push 전 hook 은 사유를 출력하고 통과시키지만 CI 에서는 실패 |

- "사람 확인 필요" 항목은 실패가 아님. PR 본문에 옮겨 검토자가 확인
- 파일을 고치면 증거가 무효가 됨. 고친 뒤에는 `gatejigi verify` 를 다시 실행

5. 커밋하고 push

```bash
git add -A
git commit -m "feat: 뺄셈 추가"
git push -u origin feat/subtract
```

- 커밋 시점: 스테이징된 변경의 비밀 스캔
- push 시점: `gatejigi gate` 실행. 판정이 실패이면 push 가 거부되고, 미완이면 사유를 출력한 뒤 push 됨
- PR 을 열면 CI 가 `gatejigi verify` 와 `gatejigi gate` 를 다시 실행

### 코딩 에이전트와 함께 쓰기

- 적용이 끝난 프로젝트에서 호스트 CLI 를 평소처럼 실행. 별도 명령 없음
- 설치되는 스킬은 3개

| 스킬 | 내용 |
|---|---|
| `plan` | 기획서를 받아 요구사항과 PR 분할을 `WORK.md` 의 `## 기획` 절에 작성 |
| `tdd` | 동작이 바뀌는 코드를 쓰기 전에 실패하는 테스트로 확인하고, 끝나면 `gatejigi verify` 실행 |
| `work` | 작업을 유형과 위험으로 나누고, 위험하거나 큰 변경이면 gate 가 읽는 `WORK.md` 작성 |

- guard hook 은 호스트가 도구를 실행하기 직전에 호출을 살핌. 비밀 파일 접근은 거부, `git push`·PR 생성·배포 명령은 gate 를 먼저 실행
- guard hook 지원: claude, copilot(신뢰한 폴더). codex 는 미확인, gemini 는 미지원
- 에이전트가 우회하더라도 git hook 과 CI 가 같은 판정을 다시 수행

### 호스트 없이 API 로 실행하기

```bash
uv tool install "gatejigi[api] @ git+https://github.com/mskyun721/gatejigi"
export ANTHROPIC_API_KEY=<키>      # 또는 ant auth login
cd <대상 프로젝트>
gatejigi run "주문 조회 API 에 기간 필터를 추가"
```

- 같은 guard 규칙과 gate 를 거침. 종료 코드 0 은 모델이 작업을 끝냈다는 뜻이며 판정은 `gatejigi gate` 로 따로 확인
- 옵션과 기록 위치는 `README.md` 의 "API 로 실행" 절
- 이 절의 명령은 이 문서를 쓰면서 실행하지 않음

### 사용량과 지표 보기

```bash
gatejigi usage            # 최근 7일, 작업별 토큰과 추정 비용
gatejigi report           # 최근 7일, 통과율과 재작업
```

- 호스트 hook 이 자동으로 기록하므로 준비할 것 없음. 지원 호스트는 claude
- 기록이 없으면 `gatejigi doctor` 의 `usage` 줄 확인

### 제거하기

```bash
gatejigi uninstall
```

- `gatejigi.lock` 에 기록된 파일, git hook, guard hook 설정을 삭제. 직접 고친 파일과 `gatejigi.toml` 은 남음
- 도구를 지우려면 hook 을 먼저 제거한 뒤 `uv tool uninstall gatejigi`. 순서가 바뀌면 hook 이 `gatejigi` 를 찾지 못해 커밋과 push 가 막힘
- 이 절의 명령은 이 문서를 쓰면서 실행하지 않음

## 문제 해결

| 보이는 문구 | 원인 | 해결 |
|---|---|---|
| `.git/hooks/pre-commit: line 3: exec: gatejigi: not found` | `gatejigi` 가 `PATH` 에 없음. 커밋과 push 가 모두 막힘 | `uv tool install` 로 설치하고 `gatejigi --version` 확인 |
| `secrets: 실행하지 못함 (실행 파일 없음: gitleaks)` | gitleaks 미설치 | `brew install gitleaks` 후 `gatejigi verify` |
| `현재 작업 트리의 증거 없음: gatejigi verify 실행` | `verify` 뒤에 파일을 고침 | `gatejigi verify` 다시 실행 |
| `push 대상(HEAD)과 작업 트리가 다름: 커밋하거나 변경을 치운 뒤 gatejigi verify` | 커밋하지 않은 변경이 있는 채로 push | 커밋하거나 변경을 치운 뒤 `gatejigi verify`, 다시 push |
| `WORK.md 없음 (로직 변경 141줄): docs/work/feat/big/WORK.md` | 로직 변경이 50줄을 넘는데 작업 문서 없음 | 출력된 경로에 `WORK.md` 작성 후 `gatejigi verify` |
| `regression: 검사 자리가 비어 있음 (gatejigi.toml 의 [checks.regression])` | `fix` 브랜치인데 회귀 증명 명령 없음 | `[checks.regression]` 을 채워 기준 브랜치에 병합 |
| `[warn] deny-rules: 권장 deny 규칙 없음` | 호스트 설정에 권장 규칙 없음 | `gatejigi setup --dry-run` 이 출력한 규칙을 호스트 설정에 직접 추가 |
| `[warn] architecture: ARCHITECTURE.md 없음: 에이전트에게 구조 문서 초안을 요청할 것` | 프로젝트에 구조 문서 없음 | 에이전트에게 `ARCHITECTURE.md` 초안을 요청하고 사람이 확정 |

## 참고

- `README.md`: 검사별 규칙, 설정 항목, guard hook 규칙, API 실행 옵션, 명령 표
- `CHANGELOG.md`: 버전별 변경
