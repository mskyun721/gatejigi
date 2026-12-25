---
name: tdd
description: 기능 추가나 버그 수정으로 동작이 바뀌는 코드를 쓰기 전에 사용. 문서, 설정, 생성 코드, 동작이 그대로인 변경에는 사용하지 않음
---

참고해 새로 작성: cursor/plugins pstack tdd (c6a1d76), mattpocock/skills tdd (8497ce4), obra/superpowers test-driven-development (522986d)

- 동작이 바뀌는 코드는 실패하는 테스트를 먼저 쓰고, 의도한 이유로 실패하는지 확인한 뒤 구현한다.
- 기대값은 요구사항에서 가져온다. 값이 갈리는 경계(같음, 하나 많음, 하나 적음)와 실패 뒤에 남는 상태를 포함한다.
- 구현에 맞추려고 테스트를 약하게 바꾸지 않는다.
- 테스트를 먼저 쓰기 어려우면 가장 가까운 실행으로 확인하고 이유를 보고한다.
- 끝나면 `gatejigi verify` 를 실행한다.
