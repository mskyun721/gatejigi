# gatejigi — Agent Guide

이 저장소 자체를 개발할 때 모든 CLI 호스트가 읽는 공통 규칙. 대상 프로젝트에 설치되는 지침은 `skills/` 와 `templates/` 에 있고 이 파일과 별개.

## 범위

- 개발 흐름(기획, 검증, gate, 보안, 리뷰, DB 검토)을 다루는 CLI 와 스킬
- 넣지 않는 것: 문서 작성·게시, 다이어그램, MCP 서버, 메모리 계층. 범위가 애매한 기능은 넣기 전에 확인

## 읽는 순서

- 이 파일 → 필요한 파일 본문
- 설계·조사·계획 문서와 색인(`docs/design/`, `docs/research/`, `docs/superpowers/`, `docs/INDEX.md`)은 저장소에 올리지 않는 로컬 문서. 작업 폴더에 있으면 색인부터 읽음
- 대상 파일이 이미 정해진 1~2개 수정이면 색인과 설계 문서를 읽지 않고 그 파일만 읽음
- 설계(로컬에 있을 때): `docs/design/00-overview.md` 부터. 단계와 순서는 `docs/design/07-extensions-migration.md` 3절
- 저장소 규칙: `tests/test_repo_rules.py`. 검사 명령: `gatejigi.toml` 의 `[checks.*]`

## 작업 방식

- 코드 변경은 테스트를 먼저 작성
- 브랜치 이름 `<type>/<name>` 이 `docs/work/<type>/<name>/WORK.md` 를 가리킴. `<type>` 은 `fix`, `feat`, `refactor`, `chore`
- main 에 직접 push 하지 않음. 작업 브랜치에서 `uv run gatejigi verify` 와 `uv run gatejigi gate` 통과 후 PR
- 커밋, push, PR 생성은 사용자가 요청할 때만
- 사용법이 바뀌면 `README.md` 와 `CHANGELOG.md` 갱신. README 에는 현재 사용법만 기록
- 문서는 개조식으로 작성하고 항목은 명사형으로 끝냄. 코드·명령·인용문은 예외
- 공개 저장소. 근무처를 식별할 수 있는 이름·주소·메일, 비밀값을 추적 파일과 커밋 메시지에 쓰지 않음
- `.env`, 키 파일을 읽거나 출력하지 않음
