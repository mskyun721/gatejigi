# Changelog

## 0.6.0

- `gatejigi run`: CLI 호스트 없이 모델 API 로 작업 실행. 제공자는 Claude API (`anthropic`), 선택 설치 `gatejigi[api]`
- 도구 호출마다 guard 규칙 적용: 비밀 파일·프로젝트 밖 경로 거부, 기준 파일 수정은 터미널에서 확인, push·PR·배포는 gate 통과 후 확인
- 실행 기록 `.gatejigi/runs/`: 모델, 턴 수, 토큰 사용량, 도구 호출 수
- guard 의 비밀 파일 목록에 `.config/anthropic/` 추가

## 0.4.0

- 테스트 약화 감지: 테스트 파일·함수 삭제, 건너뛰기 표시 추가, 단언 감소, 억제 주석 추가, 검사 삭제·timeout 축소·격리 목록 추가를 gate 가 "사람 확인 필요" 로 출력
- 회귀 증명 `gatejigi verify --prove-regression`: 추가·변경된 테스트가 base 에서 실패하고 현재 트리에서 통과하는지 확인. `fix` 작업은 `[checks.regression]` 이 필수
- flaky: `retries` 로 재시도해 통과한 검사는 `flaky` 로 기록되어 gate 에서 실패. `[[quarantine]]` 에 올린 검사만 경고로 통과
- 프로필에 테스트 인식 패턴(`[tests]`)과 규칙 설정 파일 목록(`[criteria]`) 추가. 프로젝트는 `gatejigi.toml` 의 `[tests]` 로 변경 가능

## 0.3.1

- `gatejigi setup` 이 호스트 권한 설정에 넣을 권장 deny 규칙을 출력 (설정 파일은 고치지 않음)
- `gatejigi doctor` 에 권장 deny 규칙 적용 여부와 호스트의 승인 생략 모드 점검 추가
- `gatejigi publish`, `gatejigi fetch` 명령과 `publish` 선택 설치 항목 제거. 문서 게시·받아 오기는 범위 밖

## 0.3.0

- guard hook: 도구 호출 직전에 비밀 파일 접근과 내려받은 스크립트 실행을 거부, push·PR·배포 전에 gate 실행, 위험 명령과 기준 파일 수정은 사용자 확인
- guard hook 지원 호스트: claude, copilot (같은 설정 파일을 읽음)
- `gatejigi setup` 이 guard hook 을 호스트 설정 파일에 등록 (`--no-guard` 로 제외), `gatejigi doctor` 에 등록 여부 점검 추가
- `gatejigi.toml` 의 `[guard]` 로 프로젝트 규칙 추가

## 0.2.0

- `gatejigi verify`, `gatejigi gate`: 작업 트리 해시 기준의 증거와 base 기준 판정
- git hook 연결: 커밋 전 비밀 스캔, push 전 gate. CI 는 verify 후 gate
- 작업 문서 `WORK.md` 해석과 위험 경로 교차 검사
- `gatejigi doctor` 에 비밀 스캐너 점검 추가
- 대상 프로젝트 CI workflow 가 비밀 스캐너를 설치하고 전체 이력을 받아 base 와 비교

## 0.1.0

- 저장소 뼈대: 패키징, 명령 진입점, `gatejigi setup`, `gatejigi doctor`, `gatejigi uninstall`
