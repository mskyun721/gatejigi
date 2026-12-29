---
type: feat
risk: high
risk_reason: 호스트 hook(hooks, hosts)과 gate·증거 기록(core) 변경
base: origin/main
---
## 목표

- 수동 명령 없이 모든 세션과 subagent 의 모델·토큰을 기록하고, 작업별 합계와 품질 지표를 조회

## 범위 / 비범위

- 범위: 사용량 hook, `gatejigi usage`, `gatejigi report`, gate 실행 이력, `escaped_from` 표시, doctor 점검
- 비범위: claude 외 호스트의 사용량, 원문 수집, 외부 수집기 연결, 차단 규칙 수·교훈 반영 경로 지표

## 완료 조건

- 같은 응답은 한 번만 집계 — `tests/test_usage.py::test_firing_again_adds_only_what_is_new`, `test_a_forked_session_does_not_count_the_copied_answers_again`, `test_an_answer_a_subagent_file_repeats_is_written_once`
- subagent 별 기록 — `tests/test_usage.py::test_subagents_are_recorded_under_their_own_name`
- 읽지 못한 사용량은 null 과 사유 — `tests/test_usage.py::test_unreadable_usage_is_null_with_a_reason_until_it_can_be_read`
- 작업별 합계 조회 — `tests/test_usage.py::test_usage_groups_by_work_and_shows_the_estimate`
- 주간 지표 출력 — `tests/test_usage.py::test_first_try_rate_uses_the_first_full_verify_of_each_work`

## 위협 모델

- 세션 기록의 프롬프트·소스·비밀값이 사용량 파일로 새어 나감 → 정해진 필드만 옮기고 본문은 읽지 않음, 테스트로 확인
- 설정하지 않은 저장소에 파일이 생겨 커밋됨 → `.gatejigi/` 가 ignore 된 저장소에만 기록
- 기록 파일의 이름에 제어 문자를 넣어 터미널 출력을 조작 → 읽을 때 출력 가능한 문자만 남기고 길이 제한
- hook 실패나 지연이 작업을 막음 → 항상 종료 코드 0, 제한 시간 30초
- 연결된 worktree 에서 주 worktree 로 쓰기 → `.gatejigi/` 아래의 정해진 파일에만 추가, 경로가 밖으로 나가면 거부
- 남는 위험: 기록은 로컬 파일이라 누구나 고칠 수 있음. gate 판정에는 쓰지 않음

## 결정

- 세션 합계가 아니라 응답 단위로 기록: 세션 기록은 늦게 써질 수 있고, hook 은 중복 실행될 수 있으며, 갈라진 세션은 이전 응답을 복사해 가짐. 응답 ID 로 세면 세 경우 모두 합계가 맞음
- 세션 종료 외에 턴 종료에도 기록: 창이 닫히면 종료 hook 이 실행되지 않을 수 있음
- 작업은 종료 시점이 아닌 응답 시점의 브랜치로 귀속: 세션 하나가 여러 작업을 오가도 나뉨
- 이력은 주 worktree 에 보관: 병합 뒤 worktree 를 지우면 ignore 된 파일도 사라짐
- 테스트를 여러 프로세스로 실행(개발 의존성 `pytest-xdist` 추가): 이 변경 전에도 로컬에서 289초로 상한 300초에 가까웠고, 병렬 실행으로 약 37초
- 측정하지 못한 지표는 0 으로 적지 않고 "측정하지 않음" 으로 출력

## 결과

- 상태: 구현 완료
- 실측: 실제 세션 3개(파일 74개, 약 100MB)에서 응답 2,855개, 출력 3,197,969 토큰으로 별도 계산과 일치. 줄 단위로 더하면 약 2.5배. hook 1회 0.2~0.4초
- 실제 호스트 확인: 플러그인으로 불러온 짧은 세션에서 본 세션과 subagent 가 자동 기록됨 (claude, 2026-12-29)
- 남은 것: 프로젝트 설정(`.claude/settings.json`)으로 등록한 경우와 창 강제 종료는 확인하지 않음
