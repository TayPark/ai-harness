# Host Override: Antigravity (Gemini)

- Subagent Models: 위임이 허용되고 `swarm`이 모델 ID를 받을 때는 Gemini 4 Hydrogen만 사용함 (`gemini-4-hydrogen-low`, `gemini-4-hydrogen-medium`, `gemini-4-hydrogen-high`). 등급 열거형 도구에서는 허용된 경우에만 `Model: "inherit"`를 사용함(금지 모델 `gemini-3.8-flash` 계열·`flash`·`flash_lite`는 `hook-guard`가 차단하고, 설정 파일 검사는 `doctor --check-runtime`에서만 수행함).
- Tool & Model Checks: 하위 작업을 요청하기 전에 실제 도구 스키마와 모델 인자 형식을 확인함. 선택적 위임 도구가 없으면 직접 처리하고, 필수 모델이나 독립 검증이 불가하면 임의 대체 없이 중단하고 사유를 보고함.
