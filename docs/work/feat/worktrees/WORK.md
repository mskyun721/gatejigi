---
type: feat
risk: high
risk_reason: worktree 와 브랜치 삭제, core(실행 이력) 변경
base: origin/main
---
## 목표

- PR 병합이 끝난 worktree 와 로컬 브랜치를 확인된 사실만으로 정리

## 범위 / 비범위

- 범위: `gatejigi worktrees [list|prune-merged]`, 삭제 전 실행 이력 이관
- 비범위: 원격 브랜치 삭제, 세션 시작 시 자동 실행, GitHub 외 저장소

## 완료 조건

- 병합된 것만 삭제 — `tests/test_worktrees.py::test_a_merged_worktree_and_its_branch_are_removed`, `test_a_branch_that_is_not_merged_stays`
- 병합 뒤 커밋이 있으면 유지 — `tests/test_worktrees.py::test_commits_after_the_merge_keep_the_worktree`
- 조회 실패 시 아무것도 지우지 않음 — `tests/test_worktrees.py::test_one_failed_lookup_keeps_everything`

## 위협 모델

- 이름만 같은 다른 PR 을 병합된 것으로 오인 → PR 의 끝 커밋과 브랜치 끝 커밋이 같을 때만 삭제
- 커밋하지 않은 작업이나 유일한 비밀 파일을 잃음 → 변경·미추적·무시된 비밀 파일이 있으면 유지, git 의 강제 옵션 미사용
- 판정과 삭제 사이에 브랜치가 바뀜 → 삭제 직전 끝 커밋 재확인, 이전 값이 같을 때만 브랜치 삭제
- 남는 위험: 비밀 파일 이름에 해당하지 않는 무시된 파일은 함께 삭제됨

## 결정

- 인자 없이 실행하면 판정만 출력: 삭제는 `prune-merged` 를 적었을 때만

## 결과

- 상태: 구현 완료
- 실제 저장소 확인: worktree 8개 중 PR 이 병합된 3개만 대상으로 판정
- 남은 것: 세션 시작 시 자동 실행 설정
