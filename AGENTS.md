# gatejigi — Agent Guide

이 저장소 자체를 개발할 때 모든 CLI 호스트가 읽는 공통 규칙. 대상 프로젝트에 설치되는 지침은 `skills/` 와 `templates/` 에 있고 이 파일과 별개.

## 범위

- 개발 흐름(기획, 검증, gate, 보안, 리뷰, DB 검토)을 다루는 CLI 와 스킬
- 넣지 않는 것: 문서 작성·게시, 다이어그램, MCP 서버, 메모리 계층. 범위가 애매한 기능은 넣기 전에 확인
- 읽는 순서: 이 파일 → `docs/INDEX.md`(문서 색인과 결정 기록) → 필요한 문서 본문
- 대상 파일이 이미 정해진 1~2개 수정이면 색인과 설계 문서를 읽지 않고 그 파일만 읽음
- 설계: `docs/design/00-overview.md` 부터. 단계와 순서는 `docs/design/07-extensions-migration.md` 3절

## 저장소 규칙

`tests/test_repo_rules.py` 가 검사하는 규칙. 어기면 테스트 실패.

- 추적 파일에 사용자 홈 절대 경로 금지
- 호스트 이름이 든 코드는 `src/gatejigi/hosts/` 안에만
- `src/gatejigi` 와 `skills/` 는 스택 중립. 특정 언어·빌드 도구 이름 금지. 스택별 내용은 `templates/profiles/` 의 데이터로
- 외부 스캐너 이름은 소스에 쓰지 않고 `templates/` 의 데이터로
- 스킬 문서에 특정 호스트 전용 용어 금지
- 플러그인 버전(`.claude-plugin/plugin.json`)과 패키지 버전 일치
- README 의 명령 표와 호스트 표는 CLI·호스트 등록부와 일치
- GitHub Actions 는 전체 SHA 로 고정, workflow 는 권한 선언
- `core` 는 바깥 패키지를 import 하지 않음. 런타임 의존성 없음

## 테스트

```bash
uv sync --all-extras
uv run pytest
uv run ruff check .
uv run ruff format --check .
sh scripts/smoke_install.sh
```

- 코드 변경은 테스트를 먼저 작성
- 검사 명령의 정본은 `gatejigi.toml` 의 `[checks.*]`

## 작업 방식

- 브랜치 이름 `<type>/<name>` 이 `docs/work/<type>/<name>/WORK.md` 를 가리킴. `<type>` 은 `fix`, `feat`, `refactor`, `chore`
- main 에 직접 push 하지 않음. 작업 브랜치에서 `uv run gatejigi verify` 와 `uv run gatejigi gate` 통과 후 PR
- 커밋, push, PR 생성은 사용자가 요청할 때만
- 사용법이 바뀌면 `README.md` 와 `CHANGELOG.md` 갱신. README 에는 현재 사용법만 기록
- 문서는 개조식으로 작성하고 항목은 명사형으로 끝냄. 코드·명령·인용문은 예외
- 공개 저장소. 근무처를 식별할 수 있는 이름·주소·메일, 비밀값을 추적 파일과 커밋 메시지에 쓰지 않음
- `.env`, 키 파일을 읽거나 출력하지 않음

## 저장소 지도

| 경로 | 내용 |
|---|---|
| `src/gatejigi/cli.py` | 명령 진입점 |
| `src/gatejigi/core/` | 작업 문서, 증거, gate 판정 |
| `src/gatejigi/checks/` | 검사 실행 |
| `src/gatejigi/security/` | guard 규칙, 스킬 점검, `skills.lock` |
| `src/gatejigi/agent/` | 모델 API 실행(`gatejigi run`)의 루프와 도구 |
| `src/gatejigi/hosts/` | 호스트별 코드. 호스트 이름은 여기에만 |
| `src/gatejigi/setup/` | 설치, 점검, 제거 |
| `skills/` | 대상 프로젝트에 설치되는 스킬 |
| `hooks/` | 호스트 hook 선언 |
| `templates/` | 프로필, 검사 템플릿, CI 예시 |
| `docs/design/` | 설계 문서 00~12 |
| `docs/research/` | 외부 도구 검토 |
| `docs/work/` | 작업별 `WORK.md` |
| `tests/` | 테스트. `test_repo_rules.py` 가 위 저장소 규칙 검사 |
