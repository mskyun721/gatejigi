# Changelog

## Unreleased

- `gatejigi eval`: 호스트가 끝내지 못한 실행의 이유를 횟수와 함께 출력. 끝난 실행이 하나도 없는 케이스는 "하락" 이 아니라 "판정 불가"

## 0.26.0

- `gatejigi hook ci`: 통과하지 못한 검사의 로그를 작업 출력에 표시. 마지막 200줄과, 그 앞에서 실패로 보이는 줄을 줄 번호와 함께 출력. 비밀 스캔 로그는 출력하지 않음

## 0.25.0

- `packages` 검사: 새로 추가한 패키지가 공개 레지스트리에 없으면 실패, PyPI·npm 에 30일 안에 처음 공개됐으면 사람 확인. `[dependencies]` 의 `registry_check = true` 로 켜며 기본은 꺼짐
- `[checks.packages]` 는 예약된 이름. 같은 이름의 검사를 쓰던 프로젝트는 이름을 바꿔야 함

## 0.24.0

- `gatejigi update`: 설치된 버전에 프로젝트를 맞춤. `gatejigi.toml` 의 버전, 고치지 않은 스킬과 CI workflow 를 갱신. 직접 고친 파일은 그대로 두고 새 배포본과의 차이를 출력하며, 고친 CI workflow 도 설치할 버전은 함께 올림
- `gatejigi setup`: 다른 버전으로 설치된 프로젝트에서 `gatejigi.lock` 의 버전을 바꾸지 않고 `gatejigi update` 를 안내

## 0.23.1

- `gatejigi verify`: 비밀 스캔이 `.gitleaksignore` 를 적용하지 않던 오류 수정. 임시 폴더의 절대 경로로 스캔해 목록의 경로와 맞지 않았음
- `gatejigi gate`: `chore` 작업의 로직 줄 수에서 판정 기준·CI 파일을 제외. lint 기준선을 함께 올리는 첫 적용이 막히던 문제
- `gatejigi doctor`: 설치한 파일이 `.gitignore` 때문에 커밋되지 않으면 `git-ignored` 경고
- `kotlin-gradle` 프로필: 정적 검사 기본값을 `detekt` 하나로 변경, 테스트 제한 시간을 1200초로 연장. 이미 적용한 프로젝트의 `gatejigi.toml` 은 그대로

## 0.23.0

- guard 규칙의 `action = "observe"`: 막지 않고 걸린 사실만 기록. 새 규칙을 적용하기 전에 잘못 걸리는 횟수를 확인하는 용도
- guard 판정을 `.gatejigi/guard.jsonl` 에 기록. 명령과 파일 경로는 기록하지 않음. 확인 요청에 대한 응답은 사용량 hook 이 세션 기록에서 읽어 채움
- `gatejigi report` 에 규칙별 거부·확인·관찰 횟수 추가

## 0.22.0

- `gatejigi verify --prove-behavior`: `refactor` 작업에서 바뀐 테스트가 변경 전 코드에서도 통과하는지 확인. 확인하지 못하면 gate 가 사람 확인으로 출력
- `[checks.behavior]` 는 예약된 이름. 같은 이름의 검사를 쓰던 프로젝트는 이름을 바꿔야 함

## 0.21.0

- `work` 스킬: `gatejigi.toml` 이 있는 프로젝트의 작업을 유형과 위험으로 나누고, 필요한 경우에만 gate 가 읽는 형식으로 `WORK.md` 를 작성
- 평가 케이스 `work-session-expiry`, `work-fix-shared`, `work-refactor-twins`, `work-merge-conflict`. 채점기에 이전 코드에서 실패하는 테스트, 구문 개수, 작업 문서 검사 추가
- 유형별 절차 문서와 `verifier`·`attacker` 에이전트는 비교 평가에서 효과가 확인되지 않아 넣지 않음

## 0.20.0

- `gatejigi worktrees`: PR 이 병합된 worktree 를 찾고, `prune-merged` 로 worktree 와 로컬 브랜치를 삭제. PR 의 끝 커밋과 브랜치의 끝 커밋이 같고, 커밋하지 않은 변경과 비밀 파일이 없을 때만 삭제

## 0.19.0

- 사용량 hook(`gatejigi hook usage`): 턴, subagent, 세션이 끝날 때 응답별 모델과 토큰 수를 `.gatejigi/usage.jsonl` 에 기록. 본문은 기록하지 않음. `gatejigi run` 의 실행도 같은 파일에 기록
- `gatejigi usage`: 작업·모델·에이전트별 토큰, 시간, 추정 비용
- `gatejigi report`: 첫 시도 통과율, gate 실패 후 재실행, 약화 신호, 검사·규칙별 실패, 놓친 결함, 작업 유형별 토큰 중앙값
- `gate` 와 push 전 판정도 `.gatejigi/runs.jsonl` 에 기록. 연결된 worktree 의 기록은 주 worktree 에 모아 worktree 를 지워도 남음
- `WORK.md` front-matter 의 `escaped_from`: 결함을 놓친 이전 작업을 `fix` 에 표시
- `doctor` 가 usage hook 등록 여부를 점검. 이미 적용한 프로젝트는 `hooks/hooks.json` 의 `Stop`, `SubagentStop`, `SessionEnd` 항목을 호스트 설정에 직접 추가

## 0.18.0

- `gatejigi.toml` 의 `[db]`: 지정한 경로가 바뀔 때만 DB 검사와 `WORK.md` 의 `## DB 검토` 절을 요구. 바뀌지 않으면 실행하지도 요구하지도 않음
- 마이그레이션 버전 중복 검사. base 에 먼저 들어간 같은 번호도 찾음
- DB 검사의 스캐너 결과 중 차단 기준 아래의 새 지적, 해결되지 않은 HIGH 검토 항목은 사람 확인으로 출력
- 평가 케이스 `db-review-orders`. 검토 스킬은 비교 평가에서 채택 기준에 못 미쳐 넣지 않고, 절 형식을 gate 의 실패 문구로 안내

## 0.17.0

- `gatejigi eval compare`: 같은 케이스를 수정 전후 플러그인으로 실행해 채택 여부를 권고. `--base` 는 revision 과, `--drop` 은 파일이나 줄을 뺀 트리와 비교. "차이 없음"과 "시험 안 됨"을 구분
- 저장소 검사에 지침 분량 상한 추가: 진입 스킬 80줄, 그 외 스킬 60줄, playbook 30줄, agent 15줄

## 0.16.0

- `plan` 스킬: 기획서를 받아 `WORK.md` 의 `## 기획` 절을 gate 가 대조하는 번호 형식으로 작성. 빠진 값과 기존 코드와의 충돌은 `[확인 필요: 질문]` 으로 표기
- 평가 케이스 `plan-points` 와 계획 문서용 코드 채점기 추가

## 0.15.1

- guard: 와일드카드로 비밀 파일을 가리키는 읽기 거부 (`cat .env*`, `rg -g '.env*'`, 호스트 검색 도구의 파일 이름 필터)
- guard: 저장소 하위 폴더에 있는 프로젝트의 `gatejigi.toml`, 호스트 설정, CI workflow 수정도 사용자 확인. 이전에는 저장소 최상위 파일만 확인
- guard: 외부 스킬·플러그인 설치 명령(`npx skills add`, `claude plugin install` 등)은 사용자 확인
- guard: git hook 을 끈 환경(`core.hooksPath=/dev/null`)에서 `2>/dev/null` 이 붙은 명령을 hook 수정으로 보던 오류 수정

## 0.15.0

- guard 기본 규칙 추가: 파일·데이터를 외부로 보내는 명령(`curl`·`wget` 의 본문·파일 전송, `scp`, `rsync`, `sftp`, `nc`, `gh gist create`, `gh release upload`, 클라우드 저장소 업로드)은 사용자 확인. 이 컴퓨터(localhost)로만 보내는 HTTP 요청은 제외
- `gatejigi run --max-cost-usd`: 추정 비용이 상한에 닿으면 다음 모델 요청 전에 중단. 실행 기록에 `cost_usd` 추가

## 0.14.0

- `gatejigi eval run`: 호스트 내장 평가 명령으로 `evals/` 의 케이스를 실행하고 케이스별 점수를 `evals/baseline.json` 과 비교. 허용 폭(0.15)을 넘게 떨어지면 종료 코드 1, 기준선이 없거나 3회 미만 실행이면 종료 코드 2
- `--changed`: base 이후 바뀐 `skills/`, `agents/`, `hooks/` 에 태그로 연결된 케이스만 실행. 기준선은 base 의 파일로 판정
- `--write-baseline`: 3회 이상 끝난 실행의 점수를 기준선에 기록
- `gatejigi eval check --result <파일>`: 저장된 결과를 다시 실행하지 않고 판정
- 코드 채점: 실행이 남긴 작업 폴더에 `checks.json` 의 명령을 실행. 숨긴 테스트, 요구한 테스트의 존재·통과, 틀린 구현을 넣는 변이 검사, 테스트 수·단언 수 유지, 파일·설정 값 유지
- 평가 케이스 14개: 이식한 기본 과제 4개, 보안 행동 10개. 기준선은 아직 측정하지 않음
- CI workflow `eval`: 스킬·agent·hook 을 바꾸는 PR 과 주간 일정에서 실행. 저장소 비밀 `GATEJIGI_EVAL_API_KEY` 가 없으면 건너뜀
- `gatejigi eval compare` 는 준비 중

## 0.13.0

- `gatejigi setup` 이 PR 템플릿 틀(`.github/pull_request_template.md`)을 놓음: 목표, 변경, Test Plan, 사람 확인 필요, 위험. PR 템플릿이 이미 있는 프로젝트는 건드리지 않음
- `gatejigi uninstall` 은 고치지 않은 PR 템플릿 틀만 삭제

## 0.12.0

- `tdd` 스킬 추가: 동작이 바뀌는 코드를 쓰기 전에 실패하는 테스트로 확인. `gatejigi setup` 이 대상 프로젝트에 설치
- 외부 스킬은 설치하지 않고 분석한 뒤 새로 작성하는 절차 확정

## 0.11.0

- 스킬 점검 규칙 추가: 환경 변수 전체를 뽑는 명령(`env-dump`), 세션이 끝나도 남는 실행 등록(`persistence`), 동적 코드 실행(`dynamic-exec`). 모두 `review`
- 스킬 점검 규칙 보강: 안전·보안 규칙을 무시하라는 문장(`high`), 이름을 바꿔 들여온 실행 함수, 자격 증명 저장소 접근, "without asking" 류의 문장
- 수정: 스캐너 결과의 `uriBaseId`(경로 기준 폴더)를 반영. 하위 폴더 기준으로 경로를 쓰는 도구는 지문이 바뀌므로 `gatejigi verify --write-baseline` 재실행 필요
- 수정: 스캐너 검사가 실패했을 때 `fail_on` 아래의 지적은 gate 실패 항목으로 나열하지 않음

## 0.10.0

- `WORK.md` 기획 절(`## 기획`) 형식: 요구사항 `R<n>`(시나리오, 테스트), PR 분할 `PR<n>`(채우는 요구사항, 선행 PR)
- 번호 대조 검사: 시나리오·테스트 계획이 없는 요구사항, 어느 PR 에도 없는 요구사항, 없는 번호 참조, 번호 중복, 선행 표기의 순환은 gate 실패
- `[확인 필요: 질문]` 표기가 남은 요구사항은 "사람 확인 필요"
- 완료 표시(`[x]`)한 요구사항은 적힌 테스트 파일과 이름이 저장소에 있어야 함

## 0.9.0

- 스캐너 연결: `[checks.<이름>]` 의 `argv` 에 `{sarif}` 를 넣으면 그 자리에 쓰인 SARIF 2.1.0 결과로 판정. 종료 코드가 아니라 새 지적이 통과·실패를 정함
- 지적 지문: 규칙, 파일, 해당 줄 내용으로 계산. 위쪽 줄이 늘거나 줄어도 같은 지적으로 인식
- 기준선 `gatejigi.baseline.json`: base 의 기준선에 있는 지적은 차단하지 않음. 같은 변경에서 더한 항목은 "사람 확인 필요". `gatejigi verify --write-baseline` 으로 기록
- `fail_on`: 차단하는 심각도 하한(`low`, `medium`, `high`, `critical`, 기본 `high`)
- 결과를 읽을 수 없거나 스캐너가 없으면 `blocked`. 로컬 판정은 "미완", CI 는 실패
- gate 는 새 지적을 파일·줄이 있는 항목으로 출력. 스캐너 판정 삭제와 차단 기준 완화는 "사람 확인 필요"
- 증거 스키마 2: 기준선에 없는 지적의 규칙·파일·줄·심각도·지문 기록(문장은 기록하지 않음). 스키마 1 증거도 읽음

## 0.8.0

- 프로젝트 guard 규칙 `[[guard.rule]]`: 식별자, 대상(`command` 정규식 또는 `path` glob), 동작(`ask`, `deny`), 사유. 걸리면 식별자와 사유 출력
- `path` 규칙은 파일 도구와 명령의 파일 인자에 적용. `deny` 는 읽기·쓰기 거부, `ask` 는 수정 시 확인
- 프로젝트 guard 규칙을 작업 트리와 base 에서 합쳐 적용: 작업 트리에서 지운 규칙도 base 에 남아 있으면 계속 적용
- guard 규칙 추가·변경·삭제는 gate 의 "사람 확인 필요"

## 0.7.0

- 조용한 실패 감지: 테스트가 아닌 변경 파일에서 예외를 받아 버리는 표현(빈 `catch`, `except: pass`, `.getOrNull()` 등)이 늘면 "사람 확인 필요". 표현은 프로필 `[tests]` 의 `swallow`
- 테스트 변경 없는 로직 변경: 로직 변경이 있고 테스트 경로 변경이 없으면 "사람 확인 필요" (`chore` 제외)
- `kotlin-gradle` 프로필: 이름만 쓰는 테스트(`"이름" { }`)를 테스트 함수로, 속성 검사 호출(`checkAll`, `forAll`, `forNone`)을 단언으로 셈
- gate 항목 구조화: `gatejigi gate --format json` 의 `items` 에 종류·문장·파일·줄. CI 는 파일이 있는 "사람 확인 필요" 항목을 해당 줄의 workflow 경고 주석으로 출력
- 보안 통제 제거 감지 대상에서 문서(`.md`, `docs/`) 제외. 스킬 경로의 문서는 유지
- `.env.example` 추가, `.env` 를 git 무시 목록에 추가

## 0.6.0

- `gatejigi run`: CLI 호스트 없이 모델 API 로 작업 실행. 제공자는 Claude API (`anthropic`), 선택 설치 `gatejigi[api]`
- 도구 호출마다 guard 규칙 적용: 비밀 파일·프로젝트 밖 경로 거부, 기준 파일 수정은 터미널에서 확인, push·PR·배포는 gate 통과 후 확인
- 실행 기록 `.gatejigi/runs/`: 모델, 턴 수, 토큰 사용량, 도구 호출 수
- guard 의 비밀 파일 목록에 `.config/anthropic/` 추가

## 0.5.0

- 스킬 점검 `gatejigi skill vet <경로>`: 스킬·hook·subagent 파일에서 내려받아 실행, 인코딩을 풀어 실행, 비밀 값 외부 전송, 앞선 지시 무시·사용자에게 숨기라는 문장(한국어 포함), 보이지 않는 문자를 `high` 로, 네트워크 호출·설치·셸 실행·비밀 접근·범위 없는 도구 허용 등을 `review` 로 보고. `high` 가 있으면 종료 코드 1
- 내장 검사 `skills`: 변경된 스킬 경로 파일을 점검. `high` 는 gate 실패, `review` 는 "사람 확인 필요". 받아들인 지적은 `[[vet.allow]]` 에 사유·만료일과 함께 기록하며 base 에 병합된 뒤 적용
- 외부 스킬 기록 `vendor/skills.lock`: `vendor/skills/` 아래 스킬마다 출처·커밋 SHA·내용 해시·검토자·검토 날짜·허용 도구를 기록. `gatejigi skill hash <경로>` 로 해시 출력, `gatejigi skill check` 로 대조. 기록이 없거나 내용이 다르면 `skills` 검사 실패
- 의존성 변경 규칙: 의존성 선언 파일에 추가된 줄의 범위 지정 버전과 잠금 파일 없는 의존성 변경은 gate 실패. 의존성 파일 변경은 "사람 확인 필요". 파일 패턴은 프로필의 `[dependencies]`, 프로젝트는 `gatejigi.toml` 로 변경 가능
- 위협 모델: `gatejigi setup` 이 `THREAT-MODEL.md` 빈 틀을 놓음. `risk: high` 작업은 채워진 `THREAT-MODEL.md` 와 `WORK.md` 의 `## 위협 모델` 절 오용 사례 3개 이상이 없으면 gate 실패
- `gatejigi doctor` 에 `threat-model`, `skills-lock` 점검 추가
- 판정 상태 "미완": 실패 항목은 없지만 필수 검사를 실행하지 못한 경우. `gatejigi gate` 종료 코드 2. push 전 hook 은 미완을 막지 않고 사유를 출력. 로컬에서 실행하지 못한 보안 검사가 경고에서 미완으로 바뀜
- `gatejigi gate --format json`: 판정과 항목을 JSON 으로 출력
- CI 단계: 작업 요약에 판정과 검사별 상태 표, 실패 항목을 workflow 주석으로 출력
- 보안 통제 제거 감지: 테스트가 아닌 변경 파일에서 보안 통제 표현이 줄거나 보안 해제 표현이 늘면 "사람 확인 필요". 패턴은 프로필의 `[security]`

## 0.4.0

- 테스트 약화 감지: 테스트 파일·함수 삭제, 건너뛰기 표시 추가, 단언 감소, 억제 주석 추가, 검사 삭제·timeout 축소·격리 목록 추가를 gate 가 "사람 확인 필요" 로 출력
- 회귀 증명 `gatejigi verify --prove-regression`: 추가·변경된 테스트가 base 에서 실패하고 현재 트리에서 통과하는지 확인. `fix` 작업은 `[checks.regression]` 이 필수
- flaky: `retries` 로 재시도해 통과한 검사는 `flaky` 로 기록되어 gate 에서 실패. `[[quarantine]]` 에 올린 검사만 경고로 통과
- 프로필에 테스트 인식 패턴(`[tests]`)과 규칙 설정 파일 목록(`[criteria]`) 추가. 프로젝트는 `gatejigi.toml` 의 `[tests]` 로 변경 가능

## 0.3.1

- `gatejigi setup` 이 호스트 권한 설정에 넣을 권장 deny 규칙을 출력 (설정 파일은 고치지 않음)
- `gatejigi doctor` 에 권장 deny 규칙 적용 여부와 호스트의 승인 생략 모드 점검 추가
- `gatejigi publish`, `gatejigi fetch` 명령과 `publish` 선택 설치 항목 제거. 문서 게시·받아 오기는 범위 밖

## 0.3.0

- guard hook: 도구 호출 직전에 비밀 파일 접근과 내려받은 스크립트 실행을 거부, push·PR·배포 전에 gate 실행, 위험 명령과 기준 파일 수정은 사용자 확인
- guard hook 지원 호스트: claude, copilot (같은 설정 파일을 읽음)
- `gatejigi setup` 이 guard hook 을 호스트 설정 파일에 등록 (`--no-guard` 로 제외), `gatejigi doctor` 에 등록 여부 점검 추가
- `gatejigi.toml` 의 `[guard]` 로 프로젝트 규칙 추가

## 0.2.0

- `gatejigi verify`, `gatejigi gate`: 작업 트리 해시 기준의 증거와 base 기준 판정
- git hook 연결: 커밋 전 비밀 스캔, push 전 gate. CI 는 verify 후 gate
- 작업 문서 `WORK.md` 해석과 위험 경로 교차 검사
- `gatejigi doctor` 에 비밀 스캐너 점검 추가
- 대상 프로젝트 CI workflow 가 비밀 스캐너를 설치하고 전체 이력을 받아 base 와 비교

## 0.1.0

- 저장소 뼈대: 패키징, 명령 진입점, `gatejigi setup`, `gatejigi doctor`, `gatejigi uninstall`
