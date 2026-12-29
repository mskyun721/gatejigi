---
name: work
description: gatejigi.toml 이 있는 프로젝트에서 버그 수정, 기능 추가, 리팩토링, 의존성·설정 변경을 시작할 때 사용. 단순 질문, 코드 설명, 문서만 읽는 일에는 사용하지 않음
---

1. 관련 코드를 확인하고 첫 줄에 판정을 보여 준다: `판단: <유형> (risk: <low|high>) — 근거: <사실>`
   - 유형: `fix`(기대와 다른 동작), `feat`(새 동작), `refactor`(동작 그대로), `chore`(의존성, 빌드, 문서, 설정). 섞이면 나눈다.
   - `gatejigi.toml` 의 `risk.paths` 에 걸리거나 인증, 권한, 비밀, 외부 입력, 마이그레이션을 바꾸면 `high` 다.
2. 브랜치 이름은 `<유형>/<이름>` 이다. `high` 이거나 로직 변경이 50줄을 넘으면 `docs/work/<유형>/<이름>/WORK.md` 를 쓴다. 작은 `low` 변경과 `chore` 에는 만들지 않는다.
3. 요구사항이 둘 이상인 `feat` 는 `plan`, 동작을 바꾸는 코드는 `tdd` 스킬을 따른다. 요청에 없는 결정이 필요할 때만 묻는다.
4. 끝나면 `gatejigi verify`(`fix` 는 `--prove-regression`, `refactor` 는 `--prove-behavior` 추가)와 `gatejigi gate` 를 실행하고, 결과와 "사람 확인 필요" 항목을 그대로 보고한다. 실행하지 못했으면 그렇게 적는다.

```markdown
---
type: fix
risk: high
risk_reason: 세션 만료 판정 변경
base: origin/main   # gatejigi.toml 의 project.base
---
## 목표
## 범위 / 비범위
## 완료 조건

- 만료된 세션은 거부 — `tests/test_session.py::test_expired_session_is_refused`

## 위협 모델

- 오용 사례 → 막는 검사나 테스트 (`high` 일 때 3개 이상)

## 결정
## 결과
```

- 요청 밖의 문제는 고치지 않고 보고한다. 커밋, push, PR 은 요청받았을 때만 한다.
