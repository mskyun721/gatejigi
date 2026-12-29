---
type: feat
risk: high
risk_reason: 외부 레지스트리로 패키지 이름 전송, core(gate 판정과 설정) 변경
base: origin/main
---
## 목표

- 에이전트가 지어낸 패키지 이름이 의존성으로 들어오는 것을 병합 전에 발견

## 범위 / 비범위

- 범위: `packages` 검사(PyPI, npm, Maven), `[dependencies]` 의 `registry_check`·`private`·`registries`, 버전 0.25.0
- 비범위: 알려진 취약점 조회, 버전별 공개 날짜, Gradle 플러그인, 인증이 필요한 레지스트리

## 완료 조건

- 새로 추가한 공개 이름만 전송 — `tests/test_packages.py::test_only_new_public_names_are_sent`
- 없는 이름은 실패 — `tests/test_packages.py::test_a_name_that_does_not_exist_fails`
- 최근 처음 공개된 이름은 사람 확인 — `tests/test_packages.py::test_gate_shows_recent_packages`
- 조회하지 못하면 통과로 보지 않음 — `tests/test_packages.py::test_no_answer_is_not_a_pass`
- 켜지 않으면 네트워크를 쓰지 않음 — `tests/test_packages.py::test_off_by_default`

## 위협 모델

- 사내 패키지 이름이 외부로 나감 → 기본은 꺼짐, `private` 에 맞는 이름은 보내지 않음, base 에 있던 이름은 보내지 않음
- 공격자가 지어내기 쉬운 이름을 미리 등록 → 최초 공개일이 30일 안이면 사람 확인으로 출력
- PR 이 조회 주소를 바꿔 거짓 응답을 받음 → 설정은 base 에서 읽고 https 주소만 허용
- 패키지 이름으로 다른 주소를 조회하게 만듦 → 이름은 정해진 문자만 받고 주소에 넣기 전에 변환
- 레지스트리가 응답하지 않아 검사를 지나침 → `blocked` 로 기록되어 CI 에서 실패
- 남는 위험: 30일보다 오래전에 등록된 악성 패키지는 찾지 못함. 의존성 파일 변경은 계속 사람 확인 항목

## 결정

- 이름의 존재만으로는 부족해 최초 공개일을 함께 확인: 없는 이름은 설치 단계에서도 실패하므로 실제 위험은 미리 등록된 이름
- Maven 은 존재만 확인: 메타데이터에 최초 공개일이 없고, 그룹 이름은 소유 확인을 거쳐 등록됨

## 결과

- 상태: 구현 완료
