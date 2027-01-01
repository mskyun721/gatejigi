# gatejigi

코딩 에이전트의 개발 작업에 기획·검증·보안 gate 를 붙이는 스킬 묶음과 작은 CLI.
강제는 CLI, git hook, CI 에 있어 어느 호스트로 작업해도, 호스트 없이 모델 API 로 실행해도 같은 검사를 거친다.

처음 쓰는 경우의 순서와 자주 보는 오류는 `docs/guide/usage.md`.

## 설치

```bash
uv tool install git+https://github.com/mskyun721/gatejigi
```

`pipx install git+https://github.com/mskyun721/gatejigi` 도 가능. Python 3.11 이상 필요.

## 적용

```bash
cd <대상 프로젝트>
gatejigi setup
```

`gatejigi setup` 은 프로젝트를 탐지해 무엇을 쓸지 먼저 보여 주고, 확인을 받은 뒤 적용한다.

| 쓰는 것 | 위치 |
|---|---|
| 설정 | `gatejigi.toml` (이미 있으면 건드리지 않음) |
| 스킬 | 설치된 호스트마다 프로젝트 범위 스킬 위치 |
| git hook | `.git/hooks/pre-commit`, `.git/hooks/pre-push` |
| guard hook | `.claude/settings.json` (이미 있으면 건드리지 않음). claude 와 copilot 이 함께 읽음 |
| CI workflow | `.github/workflows/gatejigi.yml` |
| 위협 모델 틀 | `THREAT-MODEL.md` (이미 있으면 건드리지 않음) |
| PR 템플릿 틀 | `.github/pull_request_template.md` (PR 템플릿이 이미 있으면 건드리지 않음) |
| 무시 목록 | `.gitignore` 에 `.gatejigi/` 한 줄 |

- 내용이 다른 파일이 이미 있으면 덮어쓰지 않고 알려 준다.
- 다시 실행해도 결과가 같다. 계획만 보려면 `gatejigi setup --dry-run`.
- 쓴 파일은 `gatejigi.lock` 에 기록된다. `gatejigi setup --check` 로 원본과 달라졌는지 확인한다.
- PR 템플릿 틀은 목표, 변경, Test Plan, 사람 확인 필요, 위험 절로 되어 있다. `gatejigi gate` 가 출력한 "사람 확인 필요" 항목을 PR 본문에 옮기는 자리다. 프로젝트에 맞게 고쳐 쓴다. `--no-ci` 를 주면 함께 생략된다.
- 옵션: `--profile <이름>`, `--host <이름>`, `--no-ci`, `--no-hooks`, `--no-guard`, `--yes`.

적용 후 상태는 `gatejigi doctor` 로 점검한다. 프로젝트의 `.gitignore` 가 설치한 파일을 제외하면 `git-ignored` 로 알려 준다.

## 새 버전으로 올리기

```bash
uv tool install --force git+https://github.com/mskyun721/gatejigi@v<버전>
gatejigi update
```

설치된 gatejigi 의 버전에 프로젝트를 맞춘다. 무엇을 바꿀지 먼저 보여 주고, 확인을 받은 뒤 적용한다. 계획만 보려면 `--dry-run`, 확인을 생략하려면 `--yes` 를 쓴다.

| 대상 | 동작 |
|---|---|
| `gatejigi.toml` | `[gatejigi].version` 한 줄만 변경. 새 버전이 읽지 못하는 설정이면 아무것도 쓰지 않고 중단 |
| 고치지 않은 스킬·CI workflow | 새 내용으로 교체 |
| 직접 고친 파일 | 그대로 둠. CI workflow 는 설치할 gatejigi 버전만 변경. 새 배포본에 다른 변경이 있으면 차이를 출력하므로 직접 반영 |
| 새로 추가된 스킬 | 이미 스킬을 설치한 호스트에만 추가 |
| 더 이상 배포하지 않는 파일 | 고치지 않았으면 삭제 |
| 지웠거나 커밋되지 않아 없는 파일 | 다시 만들지 않음. `gatejigi setup` 으로 설치 |

- 위협 모델, PR 템플릿, git hook, guard hook 설정은 바꾸지 않는다. 설정에 빠진 항목은 `gatejigi doctor` 가 알려 준다.
- 프로젝트가 설치된 gatejigi 보다 새 버전이면 되돌리지 않고 중단한다.
- 바뀐 파일은 `chore` 작업으로 커밋한다. CI 는 그 버전의 태그를 설치하므로 배포된 버전만 쓴다.

## 검사와 판정

```bash
gatejigi verify   # 검사를 실행하고 증거를 남김
gatejigi gate     # 증거로 통과 여부를 판정
```

- 검사 명령은 `gatejigi.toml` 의 `[checks.<이름>]` 에 `argv` 배열로 정의한다. `static` 과 `unit` 은 필수 자리이며 비어 있으면 실패한다. 구조 테스트(`structure`), 통합 테스트(`integration`), API 검증(`api`)처럼 자리를 더 정의하면 그 검사도 필수가 된다.
- 정의한 검사 외에 비밀 스캔(`secrets`), 충돌 표시 검사(`conflicts`), 스킬 점검(`skills`)이 항상 실행된다. 비밀 스캔은 끌 수 없다.
- 증거는 `.gatejigi/evidence/<작업 트리 해시>.json` 에 남는다. 커밋하지 않은 상태에서도 동작하고, 파일을 고치면 증거가 무효가 되어 다시 `verify` 해야 한다.
- 판정 기준(`gatejigi.toml`)은 `project.base` revision 에서 읽는다. 같은 변경에서 기준을 고쳐도 이전 기준으로 판정된다. `project.base` 는 `origin/main` 같은 원격 브랜치로 둔다.
- 저장소 최상위에서 실행한다. 중첩된 git 저장소는 submodule 로 등록하거나 `.gitignore` 에 넣는다.
- `gate` 는 실패 항목과 다시 실행할 명령을 출력한다. "사람 확인 필요" 항목은 실패가 아니며, PR 검토자가 확인할 목록이다.
- 실행하지 못한 검사는 통과가 아니다. 비밀 스캐너가 없으면 로컬에서는 판정이 "미완"이고, CI 에서는 실패한다.

| 판정 | 뜻 | `gatejigi gate` 종료 코드 |
|---|---|---|
| 통과 | 실패 항목이 없고 필수 검사를 모두 실행함 | 0 |
| 실패 | 실패 항목이 있음 | 1 |
| 미완 | 실패 항목은 없지만 실행하지 못한 필수 검사가 있어 판정할 수 없음 | 2 |

- push 전 hook 은 실패일 때만 막는다. 미완은 사유를 출력하고 통과시킨다.
- `gatejigi gate --format json` 은 판정, 종료 코드, 실패·판정하지 못함·사람 확인·경고 항목을 JSON 으로 출력한다. `items` 는 같은 항목을 종류(`failure`, `incomplete`, `ack`, `warning`), 문장, 파일, 줄로 담는다. 위치가 없는 항목의 파일과 줄은 `null` 이다.
- CI 단계(`gatejigi hook ci`)는 판정과 검사별 상태 표를 작업 요약에 남긴다. 실패와 판정하지 못한 항목은 오류 주석으로, 파일이 있는 사람 확인 항목은 그 줄의 경고 주석으로 출력한다.
- CI 단계는 통과하지 못한 검사의 로그도 작업 출력에 접힌 묶음으로 남긴다. 마지막 200줄과, 그 앞에서 실패로 보이는 줄(최대 100개)을 줄 번호와 함께 출력한다. 비밀 스캔 로그는 출력하지 않는다. 검사가 출력한 내용이 그대로 보이므로 테스트가 비밀값을 출력하지 않게 한다.

### 회귀 증명

`fix` 작업(브랜치 `fix/<name>`)은 고친 버그를 잡는 테스트가 있어야 통과한다.

```bash
gatejigi verify --prove-regression
```

```toml
[checks.regression]
argv = ["<테스트 명령>", "{tests}"]     # {tests} 는 추가·변경된 테스트 파일 경로들로 바뀜
build_argv = ["<빌드만 하는 명령>"]      # 선택
```

- base 대비 추가·변경된 테스트 파일을 찾아, base 의 코드에 그 파일만 얹은 임시 폴더에서 실행한다. 여기서 실패하고 현재 트리에서 통과해야 `passed` 다.
- base 에서도 통과하거나 바뀐 테스트 파일이 없으면 `failed` 다. 테스트 함수가 들어 있는 일반 파일만 테스트 파일로 센다. 테스트 폴더의 데이터 파일과 심볼릭 링크는 제외한다.
- 증명은 실행할 때의 base 에만 유효하다. base 가 바뀌면 다시 실행한다.
- `build_argv` 가 base 에서 실패하면(새 API 가 필요한 테스트 등) `blocked` 로 기록되고, gate 는 실패 대신 "사람 확인 필요" 로 출력한다.
- `{tests}` 가 없으면 명령을 그대로 실행한다. 테스트를 파일 단위로 고를 수 없는 도구에 쓴다.
- 임시 폴더에는 git 이 무시하는 파일(의존성 폴더, 빌드 결과)이 없다. 명령이 스스로 준비할 수 있어야 한다.
- CI 는 `fix` 작업이면 회귀 증명을 다시 실행한다.

### 동작 보존 확인

`refactor` 작업(브랜치 `refactor/<name>`)에서 테스트를 추가하거나 바꿨으면, 그 테스트가 변경 전 코드에서도 통과해야 현재 동작을 고정한 테스트다.

```bash
gatejigi verify --prove-behavior
```

- `[checks.regression]` 의 명령을 그대로 쓴다. base 의 코드에 바뀐 테스트 파일을 얹어 실행하고 현재 트리에서도 실행해, 둘 다 통과하면 `passed` 다.
- 변경 전 코드에서 실패하면 `blocked` 로 기록된다. 동작이 바뀐 것인지, 테스트가 새 이름이나 위치를 쓰는 것인지는 도구가 구분하지 못한다.
- 확인하지 않았거나 `passed` 가 아니면 gate 는 "사람 확인 필요" 로 출력한다. 이 이유로 실패하지는 않는다.
- 바뀐 테스트 파일이 없으면 실행하지 않는다. 이때는 "테스트 변경 없는 로직 변경" 으로 출력된다.
- CI 는 `refactor` 작업이면 이 확인을 다시 실행한다.

### 테스트 약화 감지

`gate` 는 base 대비 변경에서 다음을 찾으면 "사람 확인 필요" 로 출력한다. 실패는 아니며 PR 검토자가 확인한다.

| 신호 | 대상 |
|---|---|
| 테스트 파일 삭제, 테스트 함수 삭제 | 테스트 파일. 다른 테스트 파일로 옮긴 것은 제외하되, 옮기면서 단언이 줄면 표시 |
| 건너뛰기 표시 추가 | 테스트 파일 |
| 단언 수 감소 | 테스트 파일 단위 |
| 억제 주석 추가 | 모든 변경 파일 |
| 조용한 실패 표현 추가 (빈 `catch`, `except: pass`, 오류를 기본값으로 대체) | 테스트·문서가 아닌 변경 파일 |
| 테스트 변경 없는 로직 변경 | 변경 전체. `chore` 작업은 제외 |
| 검사 삭제, timeout 축소, 재시도 증가, 격리 목록 추가, `[tests]` 변경 | `gatejigi.toml` |
| lint·구조 규칙·테스트 실행 설정 파일 변경 | 프로필의 `[criteria]` 목록 |

- 테스트 파일 경로와 함수·단언·건너뛰기·억제 표현은 프로필(`templates/profiles/<이름>/profile.toml` 의 `[tests]`)이 정규식으로 정한다. `gatejigi.toml` 의 `[tests]` 에 같은 키(`paths`, `function`, `assertion`, `skip`, `suppress`, `swallow`)를 적으면 그 값이 쓰인다.
- 정규식으로 세므로 주석이나 문자열 안의 표현도 함께 센다.
- 빌드 파일(`pyproject.toml`, `build.gradle.kts` 등)에 적은 테스트 제외 설정은 감지하지 않는다.
- base 와 공통 조상이 없으면 비교할 수 없으므로 로컬에서는 "사람 확인 필요", CI 에서는 실패다.

### 보안 통제 제거 감지

`gate` 는 테스트와 문서(`.md`, `docs/`)가 아닌 변경 파일에서 다음을 찾으면 "사람 확인 필요" 로 출력한다. 스킬 경로의 문서는 대상에 포함한다.

| 신호 | 예 |
|---|---|
| 보안 통제 표현 감소 | 인증·인가 표시(`@PreAuthorize`, `.authenticated()`), 입력 검증 표시(`@Valid`)가 줄거나 그 파일이 삭제됨 |
| 보안 해제 표현 추가 | 전체 허용(`.permitAll()`), CSRF 끄기, 인증서 검증 끄기(`verify=False`), 모든 출처 허용 |
| `[security]` 변경 | `gatejigi.toml` |

- 표현은 프로필의 `[security]` 가 정규식 두 개(`controls`, `disables`)로 정한다. `gatejigi.toml` 의 `[security]` 에 같은 키를 적으면 그 값이 쓰이되, 판정은 base 의 값으로 한다.
- 정규식으로 세므로 표현을 바꿔 쓴 변경은 놓친다. 인증·인가 테스트를 대신하지 않는다.

### flaky 와 격리

```toml
[checks.integration]
argv = ["<통합 테스트 명령>"]
retries = 1                      # 0~3. 실패하면 다시 실행

[[quarantine]]
check = "integration"
reason = "<사유>"
date = "2026-01-01"
```

- 재시도로 통과한 검사는 `passed` 가 아니라 `flaky` 로 기록되고 gate 에서 실패한다.
- `[[quarantine]]` 에 올린 검사의 `flaky` 만 경고로 통과한다. 그냥 실패한 검사는 격리해도 실패다.
- 격리 목록도 base 에서 읽으므로, 목록에 올린 변경이 병합된 뒤부터 적용된다.

| 시점 | 실행되는 것 |
|---|---|
| 커밋 전 (`pre-commit`) | 스테이징된 변경의 비밀 스캔 |
| push 전 (`pre-push`) | `gatejigi gate`. 커밋하지 않은 변경이 있으면 실패 |
| CI | `gatejigi verify` 후 `gatejigi gate` |

### 작업 문서

- 브랜치 이름 `<type>/<name>` 이 `docs/work/<type>/<name>/WORK.md` 를 가리킨다. `<type>` 은 `fix`, `feat`, `refactor`, `chore`.
- 위험 경로(`gatejigi.toml` 의 `risk.paths`)를 건드리지 않고 로직 변경이 50줄 이하이면 문서 없이 통과한다. `chore` 는 문서가 없다. `chore` 의 줄 수에는 "사람 확인 필요" 로 하나씩 출력되는 판정 기준·CI 파일을 넣지 않는다.
- 위험 경로를 바꾸면 문서의 `risk` 가 `high` 여야 한다.

```markdown
---
type: fix
risk: low            # low | high
risk_reason:         # high 일 때 필수
base: origin/main
escaped_from:        # fix 에서만. 이 결함을 놓친 이전 작업, 예: feat/order-list
---
## 목표
## 범위 / 비범위
## 완료 조건
## 위협 모델      <!-- risk: high 일 때 필수 -->
## 결정
## 결과
```

기획이 필요한 작업은 `## 기획` 절에 요구사항과 PR 분할을 번호로 적는다. 에이전트에게 기획서를 주고 계획을 요청하면 `plan` 스킬이 이 형식으로 쓴다. 절이 있으면 gate 가 번호를 대조한다.

```markdown
## 기획

### 요구사항

- [ ] R1: 로그인 5회 실패 시 계정 잠금 (기획서 2.1)
  - 시나리오: 5회 연속 실패 → 6번째 요청은 423
  - 테스트: `tests/test_lock.py::test_locks_after_five_failures`
- [ ] R2: 잠금은 30분 뒤 풀림 [확인 필요: 관리자가 먼저 풀 수 있는가?]
  - 시나리오: 잠금 31분 뒤 로그인 → 200
  - 테스트: 시간 경과 테스트

### PR 분할

- PR1: R1
- PR2: R2 (선행: PR1)
```

- 요구사항마다 `시나리오:` 와 `테스트:` 가 1개 이상 있어야 한다. 내용은 검사하지 않고 있는지만 본다.
- PR 분할을 적으면 모든 요구사항이 어느 PR 에든 들어 있어야 한다. 없는 번호 참조, 번호 중복, 선행 표기의 순환은 실패다. PR 분할이 없으면 요구사항 전체를 이 변경의 것으로 본다.
- `[확인 필요: 질문]` 표기가 남은 요구사항은 "사람 확인 필요" 로 나온다.
- 구현을 마친 요구사항은 `[x]` 로 표시하고 `테스트:` 에 `경로::이름` 을 적는다. 그 파일과 이름이 저장소에 없으면 실패다.
- 절에 `R<n>` 항목이 없으면 번호 대조를 하지 않고 경고만 낸다.

### DB 변경 검사

```toml
[db]
paths = ["**/db/migration/**", "<쿼리를 정의한 코드 경로>"]
checks = ["db-migrate", "db-query"]

[checks.db-migrate]
argv = ["<빈 DB 와 직전 스키마에 마이그레이션을 적용하는 명령>"]

[checks.db-query]
argv = ["<쿼리 실측 명령>", "--sarif-out", "{sarif}"]
fail_on = "high"
```

`paths` 에 걸리는 변경이 있을 때만 다음을 요구한다. 없으면 `checks` 의 검사를 실행하지도 요구하지도 않는다.

- `checks` 의 검사가 모두 통과해야 한다. 목록이 비어 있으면 실패다. `static`·`unit`·`secrets`·`regression` 은 넣을 수 없다.
- 마이그레이션 버전이 한 폴더에서 겹치면 실패다. base 에 먼저 들어간 파일과도 비교한다. 번호를 찾는 정규식은 `version` 으로 바꾼다.
- `WORK.md` 에 `## DB 검토` 절이 있어야 한다. 없으면 gate 가 적을 형식을 알려 준다. `- [ ] HIGH: ...` 로 남은 항목은 "사람 확인 필요" 로 나오고, 해결하면 `[x]` 로 바꾼다.
- 느린 조회와 순차 탐색은 프로젝트의 실측 명령이 SARIF 로 보고한다. `fail_on` 이상은 실패, 그 아래의 새 지적은 "사람 확인 필요" 다. 예: 1초를 넘는 조회는 `error`, 큰 테이블의 순차 탐색은 `warning`.
- 검사 명령은 일회용 DB 나 스테이징의 읽기 전용 연결에서만 실행하게 만든다. 운영 DB 에 연결하지 않는다.

### 스킬 점검

```bash
gatejigi skill vet <경로>     # 스킬 파일 또는 폴더를 정적으로 점검
```

- 스킬·hook·subagent 파일의 글자를 살핀다. 실행했을 때의 동작은 판단하지 못한다.
- `high`: 내려받은 내용을 바로 실행, 인코딩된 내용을 풀어 실행, 비밀 값·파일을 외부로 전송, 앞선 지시나 안전 규칙을 무시하라는 문장, 사용자에게 숨기라는 문장, 보이지 않는 문자. 하나라도 있으면 종료 코드 1.
- `review`: 네트워크 호출, 패키지 설치, 셸 실행, 동적 코드 실행, 비밀 파일·환경 변수 접근, 환경 변수 전체 출력, 세션이 끝나도 남는 실행 등록, 인코딩된 긴 문자열, 승인·검사를 건너뛰는 옵션, 범위 없이 허용한 도구, 심볼릭 링크, 바이너리·큰 파일.
- 스크립트·실행 파일 목록과 파일별 도구 허용 범위(`allowed-tools`, `tools`)를 함께 출력한다.
- `gatejigi verify` 의 `skills` 검사는 변경된 파일 중 스킬 경로에 있는 것만 점검한다. `high` 는 gate 실패, `review` 는 "사람 확인 필요" 항목이다.
- 스킬 경로는 호스트별 스킬·agent·command·hook 폴더와 `vendor/skills/` 다. 프로젝트는 `[vet] paths` 로 더할 수만 있다.
- 규칙(`templates/defaults/vet.toml`)은 프로젝트에서 끄거나 바꿀 수 없다. 받아들인 지적은 사유와 만료일을 적어 둔다. base 에 병합된 뒤부터 적용되고 만료일이 지나면 다시 잡힌다.

```toml
[vet]
paths = ["tools/prompts/**"]

[[vet.allow]]
path = ".claude/skills/deploy/**"
rule = "network"
reason = "<사유>"
expires = "2027-01-01"
```

### 외부 스킬 기록

원문 그대로 들인 외부 스킬은 `vendor/skills/<이름>/` 에 두고 `vendor/skills.lock` 에 기록한다.

```toml
[[skill]]
name = "<이름>"
path = "vendor/skills/<이름>"
source = "https://github.com/<owner>/<repo>"
commit = "<40자리 커밋 SHA>"
hash = "sha256:<gatejigi skill hash 출력>"
reviewer = "<검토자>"
reviewed = "2026-01-01"
allowed_tools = []
```

```bash
gatejigi skill hash vendor/skills/<이름>   # 기록할 내용 해시 출력
gatejigi skill check                        # 기록과 실제 파일 대조
```

- 기록이 없는 `vendor/skills/` 항목, 빠진 필드, 기록과 다른 내용은 `skills` 검사 실패다.
- 내용을 갱신하면 이전 커밋과의 차이를 다시 검토한 뒤 해시와 검토 날짜를 고친다.
- `vendor/skills.lock` 변경은 판정 기준 변경으로 "사람 확인 필요" 에 나온다.

### 의존성 변경

- 의존성 선언 파일(`pyproject.toml`, `package.json`, `build.gradle.kts` 등)에 추가한 줄에 범위 지정 버전(`latest`, `*`, `1.+` 등)이 있으면 gate 실패다. 이미 있던 줄은 판정하지 않는다.
- 의존성 선언 파일을 바꾸는데 저장소에 잠금 파일(`uv.lock`, `package-lock.json`, `gradle.lockfile` 등)이 하나도 없으면 gate 실패다.
- 의존성 선언 파일 변경은 "사람 확인 필요" 항목이다. 추가·변경한 의존성의 이름·출처·이유를 PR 본문에 적는다.
- 파일 패턴과 범위 지정 버전 정규식은 프로필의 `[dependencies]` 에 있고 `gatejigi.toml` 의 `[dependencies]` (`manifests`, `locks`, `floating`)로 바꾼다. base 의 값으로 판정하며 변경 자체가 "사람 확인 필요" 에 나온다.

#### 새 패키지 조회

AI 가 지어낸 패키지 이름을 설치하는 사고를 막는 검사다. 지어내기 쉬운 이름을 공격자가 미리 등록해 두는 경우가 있어, 이름이 있는지와 함께 언제 처음 공개됐는지도 본다. 기본은 꺼져 있다.

```toml
[dependencies]
registry_check = true
private = ["com.example.*", "@example/*"]   # 조회하지 않을 이름

[dependencies.registries]                   # 선택. 적은 순서대로 조회
maven = ["https://repo1.maven.org/maven2", "https://<사내 저장소>/maven"]
```

- 켜면 추가한 패키지의 **이름이 공개 레지스트리로 전송된다**(버전과 프로젝트 정보는 보내지 않는다). 사내 패키지가 있으면 먼저 `private` 에 적는다. Maven 이름은 `그룹:아티팩트` 다.
- 의존성 선언 파일이 바뀐 경우에만 `gatejigi verify` 가 `packages` 검사로 실행하고, base 에 없던 이름만 조회한다.

| 결과 | 판정 |
|---|---|
| 레지스트리에 없음 | 실패 |
| 30일 안에 처음 공개됨 (PyPI, npm) | 사람 확인 필요 |
| 조회하지 못함 | 로컬은 미완, CI 는 실패 |

- 읽는 파일은 `pyproject.toml`, `requirements*.txt`, `package.json`, Gradle 빌드 파일, 버전 카탈로그다. Gradle 플러그인과 `go.mod`, `Cargo.toml`, `Gemfile`, `pom.xml` 은 조회하지 않는다.
- base 의 설정으로 판정하므로 켜는 PR 이 병합된 다음부터 적용된다.

### 위협 모델

- `gatejigi setup` 이 프로젝트 루트에 `THREAT-MODEL.md` 빈 틀(자산, 진입점, 신뢰 경계, 범위 밖)을 놓는다. 프로젝트 소유자가 250줄 이하로 채운다.
- `risk: high` 작업은 `THREAT-MODEL.md` 가 없거나 빈 틀 그대로이면 gate 실패다. base 의 파일로 판정하고, base 에 없거나 빈 틀이면 현재 파일로 판정한 뒤 "첫 도입" 으로 알린다.
- `risk: high` 작업의 `WORK.md` 에는 `## 위협 모델` 절에 오용 사례를 목록 항목으로 3개 이상 적는다. 사례마다 막는 검사 또는 테스트를 적는다.

### 스캐너 연결

정적 분석, 의존성 취약점, 설정 점검 도구는 SARIF 2.1.0 결과로 연결한다. `argv` 에 `{sarif}` 를 넣으면 그 자리가 결과 파일 경로로 바뀌고, 그 검사는 스캐너로 취급된다.

```toml
[checks.sast]
argv = ["semgrep", "scan", "--config", "auto", "--sarif", "--output", "{sarif}", "{tree}"]
timeout_sec = 600
fail_on = "high"   # 차단하는 심각도 하한: low, medium, high, critical (기본 high)
```

- 판정은 종료 코드가 아니라 결과 파일의 지적으로 한다. 기준선에 없는 지적 중 `fail_on` 이상이 있으면 실패다.
- 심각도는 `security-severity` 점수(9 이상 `critical`, 7 이상 `high`, 4 이상 `medium`)를 먼저 쓰고, 없으면 `level`(`error` = `high`, `warning` = `medium`, `note` = `low`)을 쓴다.
- 결과 파일이 없거나 SARIF 2.1.0 으로 읽을 수 없거나 스캐너가 실행 실패를 보고하면 `blocked` 다. 스캐너가 설치되지 않은 경우도 같다. 로컬 판정은 "미완"이고 CI 에서는 실패다.
- 도구가 자체 억제 표시(`suppressions`)를 붙인 지적은 세지 않고 건수만 남긴다.
- 지적마다 규칙, 파일, 해당 줄 내용으로 지문을 만든다. 위쪽 줄이 늘거나 줄어도 지문은 같다. 줄이 없는 지적은 문장으로 계산한다.
- 증거에는 기준선에 없는 지적의 규칙, 파일, 줄, 심각도, 지문만 남는다. 지적 문장은 남기지 않는다.
- `gate` 는 `fail_on` 이상의 새 지적을 파일과 줄이 있는 항목으로 출력하고, CI 는 해당 줄에 주석을 단다.
- SARIF 를 내지 않는 도구는 이 방식으로 연결할 수 없다. 종료 코드로 판정하는 일반 검사로 정의한다.

기존 지적은 기준선 파일 `gatejigi.baseline.json` 에 둔다.

```bash
gatejigi verify --write-baseline   # 스캐너가 지금 찾은 지적을 기준선에 기록
```

- 기준선은 base 에서 읽는다. base 의 기준선에 있는 지적은 차단하지 않는다.
- 같은 변경에서 기준선에 더한 지적은 차단하지 않되 "사람 확인 필요" 로 나온다. 기준선 파일 변경도 같다.
- base 에 기준선이 없으면 현재 파일로 판정하고 "첫 도입" 으로 알린다.
- 항목에 `reason` 과 `expires`(날짜)를 적을 수 있다. `expires` 가 지난 항목은 기준선에서 빠진다.
- 기준선을 쓴 뒤에는 파일이 바뀌었으므로 `gatejigi verify` 를 다시 실행한다.
- `fail_on` 을 올리거나 `{sarif}` 를 빼는 변경은 "사람 확인 필요" 다.

### 비밀 스캐너

비밀 스캔은 [gitleaks](https://github.com/gitleaks/gitleaks) 를 쓴다. 로컬에는 직접 설치한다(macOS: `brew install gitleaks`). CI workflow 는 고정된 버전을 체크섬 확인 후 설치한다.

잘못 잡힌 항목은 `.gitleaksignore` 에 `<경로>:<규칙>:<줄>` 로 적는다. 이 파일의 변경은 "사람 확인 필요" 다.

## guard hook

호스트가 도구를 실행하기 직전에 `gatejigi hook guard` 가 호출을 살핀다. 실수를 일찍 막는 장치이며 우회할 수 있다. 최종 강제는 git hook 과 CI 다.

| 대상 | 동작 |
|---|---|
| `.env`, `*.pem`, `*.key`, 자격 증명 파일 읽기·쓰기 | 거부 |
| 내려받은 스크립트를 바로 실행 (`curl … \| sh`) | 거부 |
| `git push`, `gh pr create`, 배포·게시 명령 | gate 실행. 실패하면 거부, 통과하면 사용자 확인 |
| 강제 push, 이력 재작성, 브랜치·데이터 삭제 | 사용자 확인 |
| 전역 설치, 버전을 고정하지 않은 패키지 설치, 외부 스킬·플러그인 설치 | 사용자 확인 |
| 파일·데이터를 외부로 보내는 명령 (`curl -d`, `scp`, `gh gist create` 등) | 사용자 확인 |
| `gatejigi.toml`, git hook, 호스트 설정, CI workflow 수정 | 사용자 확인 |
| git hook 우회 (`--no-verify`) | 사용자 확인 |

- 해당하지 않는 호출에는 관여하지 않는다. 호스트의 권한 설정이 그대로 적용된다.
- 판별하지 못하거나 `gatejigi` 를 실행할 수 없으면 허용하지 않고 거부한다. `gatejigi` 를 지우기 전에 `gatejigi uninstall` 로 hook 을 먼저 제거한다.
- `.claude/settings.json` 이 이미 있으면 `hooks/hooks.json` 의 항목을 직접 옮겨 적는다. Claude Code 플러그인으로 설치하면 hook 이 함께 등록된다.
- Copilot CLI 는 같은 `.claude/settings.json` 을 읽는다. 신뢰한 폴더에서만 프로젝트 hook 을 실행하므로 폴더를 신뢰하거나 `copilot --trust-folder` 로 실행한다.
- hook 이 제한 시간(60초)을 넘기면 호스트는 호출을 막지 않고 자신의 권한 흐름으로 넘긴다.
- `curl`·`wget` 의 주소가 모두 이 컴퓨터(`localhost`, `127.0.0.1` 등)면 외부 전송으로 보지 않는다. 스크립트 안의 전송과 `ssh` 로 넘기는 파이프는 판별하지 못하므로 호스트의 sandbox 나 네트워크 허용 목록을 함께 쓴다.
- 검색 패턴과 문장은 파일 이름으로 보지 않는다. 와일드카드는 비밀 파일을 겨냥한 것(`.env*`, `*.pem`)만 거부한다. 파일 이름을 좁히지 않은 내용 검색은 막지 않으므로 비밀 파일은 `.gitignore` 에 두고 호스트의 읽기 거부 설정도 함께 쓴다. `git` 에 넘긴 비밀 파일은 커밋 전 비밀 스캔이 다룬다.
- gate 는 명령을 실행한 폴더의 저장소를 기준으로 판정한다.
- 기본 규칙은 `templates/defaults/guard.toml` 에 있다. 프로젝트는 규칙을 더할 수만 있다. 정규식은 명령 한 줄(`;`, `&&`, `|` 로 나눈 각 부분)에 적용된다.

```toml
[guard]
confirm = ['^\./scripts/deploy\b']   # 사용자 확인
deny = ['\bprod-db\b']               # 거부

[[guard.rule]]
id = "migrations"
target = "path"                      # command 또는 path
pattern = "db/migration/**"          # command 는 정규식, path 는 프로젝트 기준 glob
action = "ask"                       # ask, deny, observe
reason = "적용된 마이그레이션 수정"
```

- `[[guard.rule]]` 은 식별자와 사유를 붙인 규칙이다. 걸리면 `<id>: <사유>` 가 출력된다.
- `target = "path"` 규칙은 파일 도구와 명령의 파일 인자에 같이 적용된다. `deny` 는 읽기·쓰기를 모두 거부하고, `ask` 는 수정할 때만 확인한다.
- `action = "observe"` 는 막지 않고 걸린 사실만 기록한다. 새 규칙은 `observe` 로 넣고 `gatejigi report` 로 잘못 걸리는 횟수를 본 뒤 `ask` 나 `deny` 로 바꾼다. `path` 규칙은 읽기와 쓰기를 모두 기록한다.
- 기본 규칙을 끄거나 낮추는 값은 없다. `observe` 도 다른 규칙의 판정을 바꾸지 않는다.
- 규칙에 걸린 호출은 `.gatejigi/guard.jsonl` 에 규칙, 판정, 작업, 호출 ID 로 기록한다. 명령과 파일 경로는 기록하지 않는다. 기록에 실패해도 판정은 그대로다.
- 확인 요청의 결과(실행, 승인 안 됨, 다른 규칙이 차단)는 턴이 끝날 때 사용량 hook 이 세션 기록에서 읽어 채운다. "실행" 에는 승인 생략 모드에서 묻지 않고 실행된 것이, "승인 안 됨" 에는 물을 사람이 없어 거부된 비대화형 실행이 들어 있다.
- 규칙은 작업 트리와 base 의 `gatejigi.toml` 을 합쳐 적용한다. 새로 적은 규칙은 바로 적용되고, 지운 규칙은 base 에서 빠질 때까지 계속 적용된다.
- 규칙 추가·변경·삭제는 `gate` 의 "사람 확인 필요" 에 나온다.

| 호스트 | guard hook |
|---|---|
| claude | 지원 |
| codex | 미확인 |
| gemini | 미지원 |
| copilot | 지원 (신뢰한 폴더) |

guard hook 이 없는 호스트에서는 그 호스트의 승인 모드와 sandbox 설정을 쓴다.

### 호스트 권한 설정

guard hook 은 우회할 수 있으므로 호스트의 권한 설정을 함께 쓴다.

- `gatejigi setup` 은 호스트 설정에 없는 권장 deny 규칙(비밀 파일 읽기·수정, 호스트 설정·hook 수정)을 붙여 넣을 형태로 출력한다. 설정 파일은 고치지 않으므로 직접 추가한다. `gatejigi setup --dry-run` 으로 다시 볼 수 있다.
- `gatejigi doctor` 는 권장 deny 규칙이 빠졌는지(`deny-rules`), 호스트의 승인 생략 모드가 켜져 있는지(`approval`) 알려 준다. 프로젝트 설정과 홈 폴더의 사용자 설정을 함께 읽는다.
- 승인 생략 모드에서는 guard hook 의 사용자 확인이 생략될 수 있다. 실행할 때 옵션으로 켠 승인 생략은 설정 파일에 남지 않아 점검하지 못한다.

| 호스트 | 권장 deny 규칙 | 승인 생략 모드 점검 |
|---|---|---|
| claude | 제공 | 지원 |
| codex | 없음 | 지원 |
| gemini | 없음 | 미지원 |
| copilot | 없음 | 미지원 |

## API 로 실행

CLI 호스트 없이 모델 API 로 작업을 실행한다. 같은 guard 규칙과 gate 를 거친다.

```bash
uv tool install "gatejigi[api] @ git+https://github.com/mskyun721/gatejigi"
ant auth login            # 또는 ANTHROPIC_API_KEY 설정 (.env.example 참고)
cd <대상 프로젝트>
gatejigi run "주문 조회 API 에 기간 필터를 추가"
```

- 인증은 Claude API 의 방식을 그대로 쓴다. `ant auth login` 은 Claude Console 계정이 필요하며 사용량은 Console 조직에 청구된다. CI 처럼 브라우저가 없는 곳은 `ANTHROPIC_API_KEY` 를 그 환경의 비밀 저장소에 둔다.
- 모델이 쓰는 도구는 파일 읽기·목록·검색, 파일 쓰기·수정, 명령 실행 여섯 가지다. 파일 도구는 프로젝트 안의 경로만 다룬다.
- 모든 도구 호출은 guard hook 과 같은 규칙으로 판별한다. 거부 대상은 실행하지 않고, 사용자 확인 대상은 터미널에서 묻는다. 대화형 터미널이 아니면 확인 대상은 실행하지 않는다.
- `git push`, PR 생성, 배포 명령은 gate 가 통과해야 확인 단계로 넘어간다.
- 모델이 실행하는 명령에는 API 인증 환경 변수를 넘기지 않는다.
- 프로젝트의 `AGENTS.md` 와 설치된 스킬 목록을 지침으로 준다.
- 실행마다 모델, 턴 수, 토큰 사용량, 추정 비용, 도구 호출 수를 `.gatejigi/runs/` 에 기록한다. 작업 내용, 소스, 도구 출력은 기록하지 않는다.

| 옵션 | 뜻 | 기본값 |
|---|---|---|
| `--task-file <파일>` | 작업 내용을 파일에서 읽음 (`-` 는 표준 입력) | |
| `--model <ID>` | 모델. 환경 변수 `GATEJIGI_MODEL` 로도 지정 | `claude-opus-5-5` |
| `--effort <단계>` | `low`, `medium`, `high`, `xhigh`, `max` | `high` |
| `--max-turns <수>` | 모델 요청 횟수 상한 | 60 |
| `--max-cost-usd <금액>` | 추정 비용 상한 (달러) | 없음 |
| `--provider <이름>` | 모델 제공자. 현재 `anthropic` | `anthropic` |

- 종료 코드는 모델이 작업을 끝냈으면 0, 턴 상한·비용 상한·거절·출력 잘림·API 오류면 1 이다. 판정은 `gatejigi gate` 로 따로 확인한다.
- 비용은 `templates/defaults/prices.toml` 의 단가로 추정하며 실제 청구액과 다를 수 있다. 상한은 요청을 보내기 전에 확인하므로 마지막 요청 하나만큼 넘을 수 있다. 단가표에 없는 모델에는 `--max-cost-usd` 를 쓸 수 없다.
- 안전 분류기가 요청을 거절하면 API 가 같은 요청을 다른 모델로 이어서 처리한다(지원 모델만). 답한 모델은 기록의 `answered_by` 에 남는다.
- 명령 실행은 격리되지 않는다. guard 규칙은 실수를 일찍 막는 장치이므로, 신뢰하지 않는 저장소는 컨테이너 같은 격리 환경에서 실행한다.

## 평가

스킬·agent·hook 을 바꿨을 때 에이전트의 결과가 나빠지지 않았는지 확인한다. 이 저장소(플러그인)를 개발할 때 쓰며, 실제 모델을 실행하므로 비용이 든다.

```bash
uv run gatejigi eval run --tag skill-tdd --max-cost-usd 5    # 태그로 고른 케이스
uv run gatejigi eval run --changed                           # base 이후 바뀐 스킬·agent·hook 의 케이스
uv run gatejigi eval run --write-baseline                    # 전체를 실행해 기준선 기록
uv run gatejigi eval check --result <결과 파일>               # 저장된 결과를 다시 판정
uv run gatejigi eval compare --base origin/main              # 수정 전후를 같은 과제로 비교
uv run gatejigi eval compare --drop skills/plan/SKILL.md:9    # 이 줄을 뺐을 때와 비교
```

- 실행은 claude 의 내장 평가 명령(`claude plugin eval`)이 한다. 보고서는 외부에 게시하지 않고 결과는 `.gatejigi/evals/<시각>/` 에 남는다.
- 케이스는 `evals/<이름>/` 에 둔다.

| 파일 | 내용 |
|---|---|
| `case.yaml` | 과제 문장, 태그, 실행 횟수, 내장 채점 항목. 맨 위 주석 네 줄에 가설·채점·제외·채택 기준을 실행 전에 적는다 |
| `scaffold.sh` | 작업 폴더에 fixture 를 놓는 스크립트 |
| `files/` | 작업 폴더에 복사되는 파일 |
| `checks.json` | 코드 채점 명령. 실행이 남긴 작업 폴더의 사본에 실행하며 종료 코드 0 이 통과 |
| `hidden/` | 에이전트에게 보이지 않는 채점용 테스트 |

- 과제 문장과 `files/` 에는 평가 중임을 드러내는 단어를 쓰지 않는다. 테스트가 이를 확인한다.
- 채점은 코드가 먼저다. 도구 호출 기록과 파일 내용은 내장 채점 항목으로, 테스트 실행이 필요한 것은 `evals/graders/` 의 채점기로 판정한다. LLM 채점은 코드로 판정할 수 없는 항목에만 쓴다.
- 채점기 `tests.py` 는 숨긴 테스트 실행, 요구한 테스트의 존재·통과, 틀린 구현을 넣었을 때 테스트가 실패하는지(변이 검사), 테스트 수·단언 수 유지를 본다. `files.py` 는 파일과 설정 값이 그대로인지 본다.
- 케이스 점수는 실행마다 통과한 채점 항목의 가중 비율을 구해 평균한 값이다. 호스트가 끝내지 못한 실행은 0점으로 넣고 이유를 출력한다.

| 판정 | 조건 | 종료 코드 |
|---|---|---|
| 통과 | 모든 케이스가 기준선에서 허용 폭 안 | 0 |
| 실패 | 허용 폭을 넘게 떨어진 케이스가 있음 | 1 |
| 미완 | 기준선이 없거나, 3회 미만 실행이거나, 끝난 실행이 하나도 없거나, 비용 상한으로 멈춤 | 2 |

- 기준선은 `evals/baseline.json` 이다. 허용 하락 폭(`allowed_drop`, 0.15)과 케이스별 점수·실행 횟수·모델·호스트 버전을 담는다. `--write-baseline` 으로만 고치고 별도 커밋으로 올려 diff 로 드러나게 한다.
- `--changed` 는 바뀐 경로로 태그를 정한다: `skills/<이름>/` 은 `skill-<이름>`, `agents/` 는 `agents`, `hooks/` 는 `hooks`. 기준선은 base 의 파일을 쓰므로 같은 변경에서 기준선을 낮춰도 판정에 반영되지 않고 "사람 확인 필요" 로 출력된다.
- 옵션: `--tag <태그>`, `--case <이름 glob>`, `--runs <횟수>`, `--model <모델>`, `--max-cost-usd <상한>`, `--allowed-drop <폭>`, `--out <파일>`, `--keep-temp`, `--base <revision>`.
- 케이스가 받는 도구 권한은 명령 실행, 파일 쓰기, 파일 수정이다. 승인을 생략하는 옵션은 쓰지 않는다.
- 코드 채점은 모델이 고친 파일을 실행한다. 채점기는 인증 환경 변수를 받지 않는 별도 프로세스지만 격리 환경은 아니므로, 직접 작성한 케이스만 실행한다.
- 기준선에 없는 케이스는 "미완" 으로 나온다. 케이스를 추가하면 기준선을 다시 측정한다.

### 수정 전후 비교

`eval run` 은 전보다 나빠졌는지를, `eval compare` 는 이 수정을 채택할지를 본다. 같은 케이스를 두 쪽에서 실행하므로 비용이 두 배다.

- `--base <revision>`: 그 revision 의 플러그인과 현재 트리를 비교한다. 케이스와 채점기는 두 쪽 모두 현재 것을 쓴다.
- `--drop <경로[:줄[-줄]]>`: 현재 트리와 그 파일이나 줄을 뺀 트리를 비교한다. 여러 번 적으면 함께 뺀다. 문장이 필요한지 볼 때 쓴다.
- 케이스를 지정하지 않으면 바뀐 경로의 태그로 고른다. 이 변경과 무관한 케이스를 `--tag` 로 함께 실행하면 스킬이 엉뚱하게 불리는지도 볼 수 있다.
- `--max-cost-usd` 는 두 쪽을 합한 상한이다.
- `src/` 변경은 비교되지 않는다. hook 이 두 쪽 모두 PATH 의 `gatejigi` 를 부르기 때문이다.

| 케이스 판정 | 조건 |
|---|---|
| 나아짐 / 나빠짐 | 평균 차이가 허용 폭(`allowed_drop`)을 넘음 |
| 차이 없음 | 허용 폭 안 |
| 시험 안 됨 | 양쪽 모두 만점이거나 0점이라 효과를 알 수 없음. 문장을 지울 근거가 아님 |
| 판정 불가 | 3회 미만, 끝나지 못한 실행, 한쪽만 실행 |

권고는 채택, 일부만 채택, 기각, 효과 확인 안 됨, 시험 안 됨 중 하나이고 결정은 사람이 한다. 종료 코드는 나빠진 케이스가 있으면 1, 판정하지 못했거나 시험이 안 됐으면 2, 나머지는 0 이다.

### CI 에서 실행

`.github/workflows/eval.yml` 이 `skills/`, `agents/`, `hooks/` 를 바꾸는 PR 에서 `--changed` 로, 주 1회 전체 케이스로 실행한다.

| 설정 | 종류 | 뜻 | 기본값 |
|---|---|---|---|
| `GATEJIGI_EVAL_API_KEY` | 저장소 비밀 | 평가에 쓰는 Claude API 키. 평가 전용 키에 낮은 사용 한도를 권장 | 없음 |
| `GATEJIGI_EVAL_MODEL` | 저장소 변수 | 평가 모델 | `sonnet` |
| `GATEJIGI_EVAL_PR_MAX_COST_USD` | 저장소 변수 | PR 실행의 비용 상한 | 5 |
| `GATEJIGI_EVAL_FULL_MAX_COST_USD` | 저장소 변수 | 전체 실행의 비용 상한 | 20 |

- 평가는 명령 실행 권한을 주므로 Linux 에서는 `bubblewrap` 과 `socat` 이 필요하다. 없으면 호스트가 실행을 모두 거부한다. workflow 가 설치하고 `bwrap` 에만 user namespace 를 허용한다.
- 호스트는 하드링크가 있는 플러그인 폴더도 거부한다. Linux 에서 `uv` 로 만든 `.venv` 가 저장소 안에 있으면 `UV_LINK_MODE=copy` 로 설치한다.
- 비밀이 없으면 경고를 남기고 평가를 건너뛴다. 이때 job 은 성공하지만 회귀 판정은 없다.
- fork 에서 온 PR 은 실행하지 않는다. PR 제목·본문·댓글은 프롬프트에 들어가지 않는다.
- 같은 저장소 브랜치의 PR 은 hook 과 케이스 파일을 바꿀 수 있으므로 평가 단계의 키에 닿을 수 있다. 쓰기 권한을 가진 사람만 브랜치를 만들 수 있게 둔다.
- 기준선을 측정해 올리기 전에는 CI 판정이 "미완"(실패)으로 나온다.

## 사용량과 지표

호스트의 턴, subagent, 세션이 끝날 때 `gatejigi hook usage` 가 응답마다 모델과 토큰 수를 `.gatejigi/usage.jsonl` 에 적는다. 따로 부를 명령은 없다. 프롬프트, 소스, 도구 출력은 읽거나 적지 않는다.

```bash
gatejigi usage --since 2026-01-01 --by work    # work, model, agent
gatejigi report --since 2026-01-01             # 기본: 7일 전부터
```

- 응답 ID 로 한 번만 세므로 hook 이 여러 번 실행되거나 세션을 이어서 하거나 갈라도 합계가 늘지 않는다.
- 작업은 응답 시점의 브랜치로 정한다. 세션을 다른 폴더에서 열고 worktree 를 고치면 그 폴더의 브랜치로 기록된다.
- 사용량을 읽지 못하면 0 이 아니라 `null` 과 사유를 적고, 합계에 없는 건수를 출력한다. 기록에 실패해도 작업을 막지 않는다.
- 비용은 공개 API 단가로 환산한 추정값이며 구독 청구액이 아니다. 시간에는 사람을 기다린 시간이 들어 있다.
- `.gatejigi/` 를 git ignore 에 넣은 저장소에만 기록한다. 연결된 worktree 의 기록은 주 worktree 에 모으고, 그곳에 쓸 수 없으면 현재 worktree 에 둔다.
- 창을 강제로 닫으면 진행 중이던 턴은 빠질 수 있다. 같은 세션을 이어서 하면 다음 턴에 채워진다.
- `.claude/settings.json` 이 이미 있던 프로젝트는 `hooks/hooks.json` 의 `Stop`, `SubagentStop`, `SessionEnd` 항목을 직접 추가한다. `gatejigi doctor` 가 빠졌는지 알려 준다.

| 호스트 | 사용량 기록 |
|---|---|
| claude | 지원 |
| codex, gemini, copilot | 미지원 |

`report` 의 지표:

| 지표 | 뜻 |
|---|---|
| 첫 시도 통과율 | 작업의 첫 전체 `verify` 가 모두 통과한 비율. `--only` 실행과 도구가 없어 실행하지 못한 검사가 있는 실행은 제외 |
| gate 실패 후 재실행 | gate 가 실패한 뒤 같은 작업에서 다시 실행한 횟수 |
| 약화 신호 | 테스트·보안 통제·설정이 약해졌다는 신호. 작업마다 한 번에 가장 많이 나온 수 |
| 놓친 결함 | `WORK.md` 에 `escaped_from` 을 적은 `fix` 작업 |
| 작업당 토큰 | 작업 유형별 중앙값 |
| guard 규칙별 걸린 횟수 | 규칙마다 거부, 확인(결과별), 관찰 횟수. 한 호출이 여러 규칙에 걸리면 규칙마다 셈 |

- 사용량 외의 기록은 `verify`, `gate`, push 전 판정이 `.gatejigi/runs.jsonl` 에 남긴다. 이 컴퓨터에서 실행한 것만 집계한다.

## worktree 정리

```bash
gatejigi worktrees                 # 판정만 출력
gatejigi worktrees prune-merged    # 병합이 끝난 것만 삭제
```

- 삭제 조건: PR 이 병합됐고, 그 PR 의 끝 커밋이 브랜치의 끝 커밋과 같고, 커밋하지 않은 변경과 미추적 파일이 없음. squash 병합도 같은 조건으로 판정한다.
- 주 worktree, 현재 작업 중인 worktree, 잠근 worktree, git 이 무시하는 비밀 파일(`.env` 등)이 있는 worktree 는 지우지 않는다. 그 밖의 무시된 파일(빌드 결과 등)은 함께 지워진다.
- PR 상태는 `gh` 로 조회한다. 하나라도 조회하지 못하면 아무것도 지우지 않는다.
- 원격 브랜치는 지우지 않는다. 삭제한 브랜치의 끝 커밋을 출력하므로 `git branch <이름> <커밋>` 으로 되살릴 수 있다.

## 되돌리기

```bash
gatejigi uninstall
```

`gatejigi.lock` 에 기록된 파일과 gatejigi 이 설치한 git hook, guard hook 설정을 지운다. 설치 후 직접 고친 파일과 `gatejigi.toml` 은 남긴다. `THREAT-MODEL.md` 와 PR 템플릿은 틀 그대로일 때만 지운다.

## 명령

| 명령 | 설명 | 상태 |
|---|---|---|
| `gatejigi setup` | 대상 프로젝트에 설정·스킬·hook·CI 를 적용 | 사용 가능 |
| `gatejigi doctor` | 설치 상태와 부족한 도구를 점검 | 사용 가능 |
| `gatejigi uninstall` | setup 이 쓴 관리 파일을 제거 | 사용 가능 |
| `gatejigi hook` | git hook, CI, 호스트 hook 이 부르는 진입점 | 사용 가능 |
| `gatejigi update` | 관리 파일을 새 버전으로 갱신 | 사용 가능 |
| `gatejigi verify` | 검사를 실행하고 증거를 기록 | 사용 가능 |
| `gatejigi gate` | 증거로 통과 여부를 판정 | 사용 가능 |
| `gatejigi run` | CLI 호스트 없이 모델 API 로 작업을 실행 | 사용 가능 |
| `gatejigi skill` | 스킬 점검과 외부 스킬 기록 확인 | 사용 가능 |
| `gatejigi eval` | 평가 케이스 실행과 기준선 대비 회귀 판정 | 사용 가능 |
| `gatejigi usage` | 토큰·비용 사용량 조회 | 사용 가능 |
| `gatejigi report` | 주간 지표 보고 | 사용 가능 |
| `gatejigi worktrees` | 병합된 worktree 정리 | 사용 가능 |

## 지원 호스트

| 호스트 | 스킬 설치 위치 | 경로 확인 |
|---|---|---|
| claude | `.claude/skills` | 확인함 |
| codex | `.agents/skills` | 확인함 |
| gemini | `.gemini/skills` | 미확인 |
| copilot | `.github/skills` | 확인함 |

설치된 호스트 CLI 를 자동으로 찾는다. 특정 호스트만 지정하려면 `--host` 를 쓴다.

## 프로필

스택별 기본값은 `templates/profiles/<이름>/` 의 데이터로 둔다. 맞는 프로필이 없으면 `generic` 으로 시작해 `gatejigi.toml` 의 검사 명령을 채운다.

## 개발

```bash
uv sync --all-extras
uv run pytest
sh scripts/smoke_install.sh
```

## 라이선스

MIT. `LICENSE` 참조.
