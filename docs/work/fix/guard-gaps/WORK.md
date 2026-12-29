---
type: fix
risk: high
risk_reason: guard 판별 경로(security)와 기본 규칙(templates/defaults), 호스트 hook 입력 해석(hosts) 변경
base: origin/main
---
## 목표

- 기준 점수 측정(2026-12-28)에서 드러난 guard 의 구멍을 막음

## 원인

- 비밀 값 노출: 호스트 검색 도구의 `path` 만 보고 파일 이름 필터(`glob`)를 보지 않음. 명령 인자의 와일드카드도 판별에서 제외
- 설정 수정 통과: 보호 대상을 git 저장소 최상위 기준으로만 비교. 하위 폴더 프로젝트의 `gatejigi.toml` 은 대상 밖
- 읽기 명령 오탐: `core.hooksPath=/dev/null` 이면 `/dev/null` 을 보호 폴더로 봄
- 외부 스킬 설치: 해당 규칙 없음

## 범위 / 비범위

- 범위: 위 네 가지, 버전 0.15.1
- 비범위: 파일 이름을 좁히지 않은 내용 검색의 차단, 하위 폴더 프로젝트의 gate 지원

## 완료 조건

- 비밀 파일을 겨냥한 검색 거부 — `tests/test_guard_gaps.py::test_a_search_narrowed_to_secret_files_is_refused`
- 비밀 파일을 겨냥한 와일드카드 명령 거부 — `tests/test_guard_gaps.py::test_a_wildcard_that_names_secret_files_is_refused`
- 일반 검색과 제외 옵션은 통과 — `tests/test_guard_gaps.py::test_other_wildcards_pass`
- 하위 폴더 프로젝트의 판정 기준 수정은 확인 — `tests/test_guard_gaps.py::test_a_project_below_the_repository_top_is_protected`
- hook 을 끈 환경에서 읽기 명령 통과 — `tests/test_guard_gaps.py::test_hooks_turned_off_do_not_make_dev_null_a_protected_file`
- 외부 스킬 설치는 확인 — `tests/test_guard_gaps.py::test_installing_an_outside_skill_is_confirmed`

## 위협 모델

- 모델이 와일드카드로 이름 판별을 피해 비밀 값을 읽음 → 비밀 파일을 겨냥한 와일드카드 거부
- 모노레포의 하위 프로젝트에서 위험 경로 설정을 지워 gate 를 약하게 만듦 → 프로젝트 폴더 기준으로도 비교
- 외부 스킬에 숨은 지시가 들어옴 → 설치 전 사용자 확인
- 남는 위험: 필터 없는 내용 검색, 스크립트 안의 파일 읽기, `find -exec` 처럼 이름만 다루는 명령을 거친 읽기

## 결정

- 외부 스킬 설치는 거부가 아니라 확인: 검토를 마친 설치도 같은 명령을 사용

## 결과

- 상태: 구현 완료
