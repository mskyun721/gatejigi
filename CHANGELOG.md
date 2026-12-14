# Changelog

## 0.2.0

- `gatejigi verify`, `gatejigi gate`: 작업 트리 해시 기준의 증거와 base 기준 판정
- git hook 연결: 커밋 전 비밀 스캔, push 전 gate. CI 는 verify 후 gate
- 작업 문서 `WORK.md` 해석과 위험 경로 교차 검사
- `gatejigi doctor` 에 비밀 스캐너 점검 추가
- 대상 프로젝트 CI workflow 가 비밀 스캐너를 설치하고 전체 이력을 받아 base 와 비교

## 0.1.0

- 저장소 뼈대: 패키징, 명령 진입점, `gatejigi setup`, `gatejigi doctor`, `gatejigi uninstall`
