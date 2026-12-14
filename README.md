# gatejigi

코딩 에이전트의 개발 작업에 기획·검증·보안 gate 를 붙이는 스킬 묶음과 작은 CLI.
강제는 CLI, git hook, CI 에 있어 어느 호스트로 작업해도 같은 검사를 거친다.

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
| CI workflow | `.github/workflows/gatejigi.yml` |
| 무시 목록 | `.gitignore` 에 `.gatejigi/` 한 줄 |

- 내용이 다른 파일이 이미 있으면 덮어쓰지 않고 알려 준다.
- 다시 실행해도 결과가 같다. 계획만 보려면 `gatejigi setup --dry-run`.
- 쓴 파일은 `gatejigi.lock` 에 기록된다. `gatejigi setup --check` 로 원본과 달라졌는지 확인한다.
- 옵션: `--profile <이름>`, `--host <이름>`, `--no-ci`, `--no-hooks`, `--yes`.

적용 후 상태는 `gatejigi doctor` 로 점검한다.

## 검사와 판정

```bash
gatejigi verify   # 검사를 실행하고 증거를 남김
gatejigi gate     # 증거로 통과 여부를 판정
```

- 검사 명령은 `gatejigi.toml` 의 `[checks.<이름>]` 에 `argv` 배열로 정의한다. `static` 과 `unit` 은 필수 자리이며 비어 있으면 실패한다.
- 정의한 검사 외에 비밀 스캔(`secrets`)과 충돌 표시 검사(`conflicts`)가 항상 실행된다. 비밀 스캔은 끌 수 없다.
- 증거는 `.gatejigi/evidence/<작업 트리 해시>.json` 에 남는다. 커밋하지 않은 상태에서도 동작하고, 파일을 고치면 증거가 무효가 되어 다시 `verify` 해야 한다.
- 판정 기준(`gatejigi.toml`)은 `project.base` revision 에서 읽는다. 같은 변경에서 기준을 고쳐도 이전 기준으로 판정된다. `project.base` 는 `origin/main` 같은 원격 브랜치로 둔다.
- 저장소 최상위에서 실행한다. 중첩된 git 저장소는 submodule 로 등록하거나 `.gitignore` 에 넣는다.
- `gate` 는 실패 항목과 다시 실행할 명령을 출력한다. "사람 확인 필요" 항목은 실패가 아니며, PR 검토자가 확인할 목록이다.
- 실행하지 못한 검사는 통과가 아니다. 비밀 스캐너가 없으면 로컬에서는 경고, CI 에서는 실패한다.

| 시점 | 실행되는 것 |
|---|---|
| 커밋 전 (`pre-commit`) | 스테이징된 변경의 비밀 스캔 |
| push 전 (`pre-push`) | `gatejigi gate`. 커밋하지 않은 변경이 있으면 실패 |
| CI | `gatejigi verify` 후 `gatejigi gate` |

### 작업 문서

- 브랜치 이름 `<type>/<name>` 이 `docs/work/<type>/<name>/WORK.md` 를 가리킨다. `<type>` 은 `fix`, `feat`, `refactor`, `chore`.
- 위험 경로(`gatejigi.toml` 의 `risk.paths`)를 건드리지 않고 로직 변경이 50줄 이하이면 문서 없이 통과한다. `chore` 는 문서가 없다.
- 위험 경로를 바꾸면 문서의 `risk` 가 `high` 여야 한다.

```markdown
---
type: fix
risk: low            # low | high
risk_reason:         # high 일 때 필수
base: origin/main
---
## 목표
## 범위 / 비범위
## 완료 조건
## 결정
## 결과
```

### 비밀 스캐너

비밀 스캔은 [gitleaks](https://github.com/gitleaks/gitleaks) 를 쓴다. 로컬에는 직접 설치한다(macOS: `brew install gitleaks`). CI workflow 는 고정된 버전을 체크섬 확인 후 설치한다.

## 되돌리기

```bash
gatejigi uninstall
```

`gatejigi.lock` 에 기록된 파일과 gatejigi 이 설치한 git hook 을 지운다. 설치 후 직접 고친 파일과 `gatejigi.toml` 은 남긴다.

## 명령

| 명령 | 설명 | 상태 |
|---|---|---|
| `gatejigi setup` | 대상 프로젝트에 설정·스킬·hook·CI 를 적용 | 사용 가능 |
| `gatejigi doctor` | 설치 상태와 부족한 도구를 점검 | 사용 가능 |
| `gatejigi uninstall` | setup 이 쓴 관리 파일을 제거 | 사용 가능 |
| `gatejigi hook` | git hook 과 CI 가 부르는 진입점 | 사용 가능 |
| `gatejigi update` | 관리 파일을 새 버전으로 갱신 | 준비 중 |
| `gatejigi verify` | 검사를 실행하고 증거를 기록 | 사용 가능 |
| `gatejigi gate` | 증거로 통과 여부를 판정 | 사용 가능 |
| `gatejigi skill` | 스킬 점검 (skill vet) | 준비 중 |
| `gatejigi eval` | 스킬 변경 실험과 호스트 스모크 | 준비 중 |
| `gatejigi usage` | 토큰·비용 사용량 조회 | 준비 중 |
| `gatejigi report` | 주간 지표 보고 | 준비 중 |
| `gatejigi worktrees` | 병합된 worktree 정리 | 준비 중 |
| `gatejigi publish` | 문서를 외부 위키에 게시 | 준비 중 |
| `gatejigi fetch` | 외부 위키 페이지를 받아 옴 | 준비 중 |

준비 중인 명령은 안내를 출력하고 종료 코드 2 로 끝난다.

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
uv sync
uv run pytest
sh scripts/smoke_install.sh
```

## 라이선스

MIT. `LICENSE` 참조.
