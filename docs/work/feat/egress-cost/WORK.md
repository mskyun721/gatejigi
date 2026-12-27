---
type: feat
risk: high
risk_reason: guard 판별 경로(security)와 모델 API 실행 루프(agent), 기본 규칙(templates/defaults) 변경
base: origin/main
---
## 목표

- 파일·데이터를 외부로 보내는 명령을 실행 전에 사용자 확인으로 전환. 설계(`05` 4절)는 확인을 요구하지만 guard 는 `curl --data-binary @파일 https://…` 을 통과시키던 상태
- `gatejigi run` 에 추정 비용 상한 추가. 기존 상한은 모델 요청 횟수뿐

## 범위 / 비범위

- 범위: 외부 전송 기본 규칙 7개, 이 컴퓨터만 가리키는 요청 제외(`outside`), 모델 단가표, `--max-cost-usd`, 실행 기록의 `cost_usd`, 버전 0.15.0
- 비범위: 네트워크 차단, 스크립트 안의 전송 판별, 토큰 수 상한, CLI 호스트의 비용 상한, 기본 비용 상한값

## 완료 조건

- 외부로 보내는 명령은 사용자 확인 — `tests/test_guard_egress.py::test_sending_to_an_outside_service_is_confirmed`
- 이 컴퓨터로 보내는 요청과 내려받기는 통과 — `test_local_requests_and_downloads_pass`
- 로컬처럼 보이는 주소로 외부 주소를 가리지 못함 — `test_a_local_looking_address_does_not_hide_an_outside_one`
- 비밀 파일 전송은 계속 거부 — `test_a_secret_file_is_still_refused`
- 상한에 닿으면 다음 요청 전에 중단하고 기록 — `tests/test_run.py::test_the_cost_limit_stops_before_the_next_request`
- 단가를 모르는 모델은 상한 지정 시 시작 전에 오류 — `test_a_model_without_a_price_runs_but_takes_no_cost_limit`
- 토큰 종류별·긴 입력 단가 적용 — `test_each_kind_of_token_and_a_long_prompt_have_their_own_price`
- 상한 값 검증 — `test_a_cost_limit_must_be_a_positive_number`

## 위협 모델

- 숨은 지시문이 모델을 움직여 소스를 외부로 올림 → 전송 명령은 사용자 확인, 비대화 실행에서는 미실행
- `http://localhost:80@외부주소` 처럼 로컬로 위장 → 주소 전체가 로컬 형식일 때만 제외, 판별이 애매하면 확인
- 프록시·`--url`·`--resolve` 로 목적지 변경 → 그 값도 주소로 읽어 확인
- 반복 호출로 비용 증가 → 요청 전마다 누적 추정 비용 확인
- 남는 위험: 스크립트(`python` 등) 안의 전송, `ssh` 로 넘기는 파이프, 주소에 정보를 실은 GET 요청, 다른 전송 도구는 판별하지 못함. 차단은 호스트의 sandbox·네트워크 허용 목록이 담당

## 결정

- 거부가 아니라 확인: 정상적인 API 호출과 배포 작업에도 쓰는 명령
- 인라인 본문(`-d '{…}'`)도 외부 주소면 확인: 본문에 소스가 섞였는지 판별할 수 없음
- 상한은 요청 전에 확인하므로 마지막 요청 하나만큼 넘을 수 있음
- 상한 기본값 없음. 필요한 값이 작업마다 다르고, 단가를 모르는 모델의 실행을 막지 않기 위함
- 단가는 공식 가격 문서(2026-12-27 확인)에서 옮겨 데이터 파일로 관리. 5분 캐시 단가 기준이며 실제 청구액과 다를 수 있음
- 0.14.0 은 평가 기능(`feat/p3-eval`)이 사용. 이 변경은 그 뒤에 병합

## 결과

- 상태: 구현 완료. 실제 API 호출은 미검증
