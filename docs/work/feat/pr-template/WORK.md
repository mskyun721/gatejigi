---
type: feat
risk: high
risk_reason: 기본 템플릿 폴더(templates/defaults)에 파일 추가, 설치와 제거 경로 변경
base: origin/main
---
## 목표

- `gate` 의 "사람 확인 필요" 항목과 테스트 계획을 PR 본문에 옮기는 수작업을 정해진 자리로 대체
- `gatejigi setup` 이 대상 프로젝트에 PR 템플릿 틀을 놓음

## 범위 / 비범위

- 범위: 틀 파일(`templates/defaults/pull_request_template.md`), 설치 계획(`src/gatejigi/setup/plan.py`), 제거(`src/gatejigi/setup/apply.py`), README, CHANGELOG, 버전 0.13.0
- 비범위: PR 본문 자동 채움, 위험 등급 라벨, 자동 병합, 검토 지식 파일

## 완료 조건

- 새 프로젝트에 틀 생성, 관리 파일(`gatejigi.lock`)에는 기록하지 않음 — `tests/test_plan.py::test_fresh_project_gets_a_pr_template_frame`
- PR 템플릿이 이미 있으면 건드리지 않음(저장소 최상위, `.github`, `docs`, 여러 템플릿 폴더, 대소문자 무관) — `tests/test_plan.py::test_a_project_with_its_own_pr_template_keeps_it`
- `--no-ci` 와 지원하지 않는 CI 에서는 생략 — `tests/test_plan.py::test_pr_template_follows_the_ci_decision`
- 고친 틀은 제거 때 남김 — `tests/test_uninstall.py::test_uninstall_keeps_a_pr_template_someone_wrote_in`

## 위협 모델

- 프로젝트가 쓰던 PR 템플릿을 설치가 덮어씀 → 템플릿이 어디에든 있으면 계획이 `unchanged` (`test_a_project_with_its_own_pr_template_keeps_it`)
- 팀이 고쳐 쓴 템플릿을 제거가 지움 → 틀과 내용이 같을 때만 삭제 (`test_uninstall_keeps_a_pr_template_someone_wrote_in`)
- `.github` 를 저장소 밖을 가리키는 링크로 바꿔 밖에 파일을 쓰게 함 → 쓰기와 삭제 모두 기존 경로 검사(`safe_dest`)를 거침 (`test_refuses_to_write_through_symlink_outside_root`)

## 결정

- 위협 모델 틀과 같은 방식: 프로젝트가 고쳐 쓰는 파일이므로 관리 파일로 기록하지 않고, 틀 그대로일 때만 제거
- 별도 옵션을 두지 않고 `--no-ci` 를 따름: 둘 다 같은 호스팅 서비스 전용 파일
- 틀의 절 구성은 코드 검토 병목을 다룬 외부 발표 요약(의도 → 필요성 → 테스트 계획 순서로 검토)을 참고. 원문과 언급된 스킬은 읽지 않음
- 내용 검사는 하지 않음: PR 본문은 저장소 밖에 있어 `gate` 가 읽을 수 없음

## 결과

- 상태: 구현 완료
