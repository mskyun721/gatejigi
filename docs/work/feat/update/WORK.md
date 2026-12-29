---
type: feat
risk: high
risk_reason: 프로젝트의 CI workflow, 스킬, 판정 기준 파일의 버전을 쓰고 배포가 끝난 파일을 삭제
base: origin/main
---
## 목표

- 새 버전으로 올릴 때 손으로 고치던 세 곳(`gatejigi.toml`, CI workflow, `gatejigi.lock`)과 스킬을 명령 하나로 갱신

## 범위 / 비범위

- 범위: `gatejigi update [--dry-run] [--yes]`, `setup` 의 버전 기록과 안내, 버전 0.24.0
- 비범위: gatejigi 자체의 설치·업그레이드, 위협 모델·PR 템플릿·hook 갱신, 이전 설정 형식의 변환(형식이 바뀐 적이 없어 변환할 대상 없음)

## 완료 조건

- 고치지 않은 파일과 버전 표기를 모두 갱신 — `tests/test_update.py::test_untouched_files_and_every_version_move_to_the_new_one`
- 다시 실행하면 변경 없음 — `tests/test_update.py::test_a_second_run_changes_nothing`
- 고친 파일은 그대로 두고 차이를 출력 — `tests/test_update.py::test_an_edited_file_is_kept_and_the_new_text_is_shown`
- 고친 CI workflow 는 설치 버전만 변경 — `tests/test_update.py::test_an_edited_workflow_keeps_its_edits_but_installs_the_new_version`
- 설정은 버전 외에 그대로 — `tests/test_update.py::test_config_keeps_everything_but_the_version`
- 읽지 못하는 설정이면 쓰기 전에 중단 — `tests/test_update.py::test_a_config_the_new_version_cannot_read_stops_the_update`
- 배포가 끝난 파일은 고치지 않았을 때만 삭제 — `tests/test_update.py::test_a_file_no_longer_shipped_goes_unless_it_was_edited`

## 위협 모델

- `gatejigi.lock` 을 조작해 프로젝트 밖 파일을 쓰거나 지움 → 모든 경로를 쓰기 전에 확인하고 벗어나면 중단
- `gatejigi.lock` 의 원본 경로로 패키지 밖 파일을 읽어 옴 → 패키지 데이터 안의 파일만 원본으로 인정
- 사용자의 수정을 덮어씀 → 기록된 해시와 같은 파일만 교체. 확인을 기다리는 사이에 바뀐 파일이 있으면 쓰기 전에 중단
- 옛 버전으로 되돌려 검사를 약하게 만듦 → 프로젝트 버전이 더 높으면 중단
- 남는 위험: `gatejigi.lock` 을 고쳐 프로젝트 안의 파일을 삭제 대상으로 만들 수 있음. 계획에 `delete` 로 표시되고 확인을 거침

## 결정

- 없는 파일은 만들지 않고 기록만 갱신: 호스트 설정 폴더를 커밋하지 않는 프로젝트에서는 없는 것이 정상
- 고친 CI workflow 의 버전 줄은 변경: 그대로 두면 설정과 CI 가 서로 다른 버전을 사용

## 결과

- 상태: 구현 완료
