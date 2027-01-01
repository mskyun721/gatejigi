---
type: fix
risk: high
risk_reason: 평가 판정(`src/gatejigi/evals/`)과 비밀을 쓰는 CI workflow 변경
base: origin/main
---
## 목표

- CI 에서 전체 평가가 시작되지 못한 원인 제거
- 실행이 끝나지 못했을 때 이유를 작업 출력에서 확인

## 증상과 원인

- 2026-12-30 첫 CI 전체 평가에서 20개 과제의 모든 실행이 비용 없이 끝나고 "하락" 으로 판정됨
- 이유 출력을 넣고 다시 실행해 확인한 원인: `uv` 가 Linux 에서 `.venv` 를 캐시와 하드링크로 연결하는데, 호스트가 하드링크가 있는 플러그인 폴더를 거부
- 함께 고친 조건: 호스트 문서에 따르면 Bash 권한을 준 평가는 격리 수단이 없으면 실행을 모두 거부하며, Linux 는 `bubblewrap` 과 `socat` 필요. workflow 가 설치하지 않았음. 첫 실행이 이 조건에도 걸렸는지는 확인하지 못함
- 이유가 결과 파일에만 있어 작업 출력으로는 알 수 없었음

## 범위 / 비범위

- 범위: 끝나지 못한 이유 출력, 끝난 실행이 없는 케이스의 판정, `eval.yml` 의 격리 도구 설치와 `UV_LINK_MODE=copy`
- 비범위: 과제·채점기·기준 점수 수정

## 완료 조건

- 이유를 한 줄로, 같은 이유는 묶어 출력 — `tests/test_eval_cli.py::test_reasons_of_unfinished_runs_are_printed_once_with_their_count`
- 끝난 실행이 없으면 판정 불가 — `tests/test_eval_cli.py::test_case_whose_runs_all_failed_to_finish_is_unjudged`

## 위협 모델

- 실행이 남긴 오류 문장에 `::error::` 같은 줄을 넣어 작업 출력에서 workflow 명령으로 해석되게 함: 한 줄로 합치고 앞에 문구를 붙임 — `tests/test_eval_cli.py::test_reasons_of_unfinished_runs_are_printed_once_with_their_count`
- 모든 실행을 일부러 끝나지 못하게 해 회귀를 "판정 불가" 로 숨김: 종료 코드 2 라 CI 가 실패로 남음 — `tests/test_eval_cli.py::test_case_whose_runs_all_failed_to_finish_is_unjudged`
- 격리 없이 평가 명령이 실행돼 키나 runner 파일에 닿음: 격리 수단이 없으면 호스트가 실행을 거부하고, 설치 단계의 `bwrap` 시험 실행이 실패하면 job 이 평가 전에 멈춤 — `.github/workflows/eval.yml` 의 설치 단계

## 결정

- 일부만 끝나지 못한 케이스는 지금처럼 0점으로 넣음. 모두 끝나지 못한 경우만 판정 불가이며 종료 코드 2 라 CI 는 계속 실패
- 이유는 실행에서 온 문자열이라 제어 문자를 지우고 한 줄, 500자로 제한. workflow 명령으로 해석되지 않게 앞에 문구를 붙임
- user namespace 제한은 전체 해제 대신 호스트 문서의 `bwrap` 전용 AppArmor 프로필로 허용

## 결과

- 단위 테스트 통과. CI 실행 결과는 PR 에 기록
