# ai-harness 감사 · 2026-12-11

> 2026-12-30 확인: 이 문서는 아래 기준 커밋 당시의 기록이며, 그 커밋은 현재 저장소 이력에 없음. 1절 표의 결함 중 빈 trace 만점, 세션 혼합, 동시 strike 갱신 손실은 이후 수정됨. `STATISTICAL_REGRESSION`은 `compare_runs.py --mode gate`에서 종료 코드 1을 반환함(기본 분석 모드는 0). 벤치마크 기본값 기록은 남아 있음.

기준 커밋 `cbb95ece8803cd1e3a56202f55efddf21ef19b65`. 패킷 검증과 계획 승인 검사는 실행 가능한 코드로 확인됨. 가장 시급한 결함은 실행하지 않은 평가가 만점을 받고, 서로 다른 대화가 하나의 성공한 작업으로 집계될 수 있다는 점임. 이 두 오류를 고치기 전에는 실행 기록을 모델 선택이나 팀 성능의 근거로 쓰기 어려움.

## 1. [평가] 관측된 결함과 수정 완료 기준

우선순위는 잘못된 통과 판정을 만들 수 있는지, 후속 의사결정에서 결과를 어떻게 사용하는지로 정함. 임시 입력은 운영 계정과 분리해 실행함.

| 우선순위 | 관찰 지표 | 발생 조건과 영향 | 수정 완료 기준 |
|---|---|---|---|
| 높음 | 빈 trace가 `passed=true`, `score=1.0`, `checks_total=0` | `required_tools`에 목록 대신 문자열 `review`를 주면 검사 자체를 건너뜀. 위반 개수만 보고 통과 판정함. [평가기](../scripts/eval_trajectory.py#L372) | 입력 형식 오류와 유효 검사 0건을 구분해 둘 다 성공 판정에서 제외 |
| 높음 | 세션 A의 `plan`과 세션 B의 `review`가 순서 검사 통과 | 텔레메트리는 공용 파일에 대화 ID를 기록하지만 판독기는 파일 전체를 하나의 호출열로 읽음. 어느 세션도 두 단계를 완료하지 않은 합성 입력에서 재현함. [기록](../harness/scripts/harness.py#L1593) · [판독](../scripts/eval_trajectory.py#L582) | 평가 대상을 실행 ID로 선택하거나 혼합 입력 거부. 독립 실행 간 순서 혼합은 실패하고 같은 실행의 정상 흐름은 통과 |
| 높음 · 자동 판정에 연결할 때 | `STATISTICAL_REGRESSION`의 CLI 종료 코드가 0 | 12개 독립 항목에서 baseline 전원 성공, candidate 전원 실패로 실행. 기본 옵션에서 JSON 판정은 정확하지만 종료 코드만 보는 CI는 진행함. [반환 조건](../skills/evaluate-with-rubric/scripts/compare_runs.py#L465) | 분석용 실행과 배포용 판정의 계약을 명시하고 배포용 호출에서 회귀를 차단하는 통합 테스트 추가 |
| 중간 | 관측 없이 `verdict_agreed=true`, `hitl_turns=0`, `latency_s=0.0` 기록 | 임시 홈에서 유효한 scout 요청에 `validate-packet --log-benchmark`만 지정해 재현. 라우팅 정책은 미관측 지표 생략을 요구함. 역할별 평균과 합의율이 왜곡될 수 있음. [기본값](../harness/scripts/harness.py#L2567) · [라우팅 정책](../harness/core/ROUTING.md#L14) | 미관측과 명시적 0·false를 구분해 저장. 기존 기록의 측정 여부를 복원할 수 없는 경우 별도 표시 |
| 중간 · 병렬 실행 시 | 동시 strike 갱신 손실 가능 | 동일 run에서 두 호출이 기존 횟수를 각각 읽고 1을 더한 뒤 파일을 교체함. 파일 교체는 원자적이나 읽기부터 쓰기까지 잠금이 없음. 소스 확인, 동시 실패 빈도 미측정. [갱신 함수](../harness/scripts/harness.py#L1373) · [호출부](../harness/scripts/harness.py#L2735) | 같은 run의 병렬 strike 두 건이 누적되고 후속 작업에서 중단 조건 발동 |

## 2. [역량별 판정] 검증기가 보장하는 범위

| 영역 | 저장소에서 확인한 기능 | 판정과 남은 증거 |
|---|---|---|
| Harness | 호스트별 설정 생성·백업·복구, 패킷·참조 해시 검증, Git 변경 범위 검사, 실행 예산·로그 처리. [CLI](../harness/scripts/harness.py#L2515) | 오프라인 검사 통과. 호스트마다 설치하는 hook이 다름. 같은 작업을 세 호스트에서 수행했을 때의 통제 수준은 미확인 |
| Meta harness | 하네스 변경을 평가하는 계층으로 정의함. CI가 패키지 무결성, 테스트 약화, 골든 궤적, 검증기 테스트를 실행함. [CI](../.github/workflows/eval-gates.yml) | 고정 입력에서 검사기의 회귀를 감지함. 변경 전후의 에이전트 성과를 직접 비교하는 실행은 기본 게이트에 없음 |
| Agent self-improving | 사고 사례를 사람이 판정·비식별화한 뒤 골든 데이터에 편입하고 후보를 비교하는 절차. 메모리에 출처·기한을 요구함. [평가 절차](../skills/evaluate-with-rubric/references/eval-lifecycle.md) · [메모리](../harness/core/MEMORY.md) | 사람이 운영하는 개선 절차와 비교 도구가 있음. 실패 수집부터 정책 변경·승격·회복까지 연결한 자동 실행기는 추적 파일에서 찾지 못함 |
| HITL | SDD 승인 검증기가 현재 계획 해시·쓰기 범위·승인 증거를 대조함. SDLC 평가기는 T3에서 사람 서명이 빠지면 판정을 보류함. [승인 검증](../skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/scripts/validate_assessment.py#L122) · [T3 판정](../skills/sdlc-stage-rubrics/scripts/evaluate_sdlc_gate.py#L586) | 배포 CLI는 실행 플래그로 작업을 시작하며 승인 기록·후보 해시·독립 검토 결과를 입력받지 않음. 승인과 배포 대상의 일치 여부는 호출자 책임임. [배포 진입점](../scripts/deploy-and-sync.py#L185) |
| Subagents | 역할별 TaskRequest, ReturnPacket, ReviewVerdict, EscalationPacket. 구현자 패킷을 함께 제공하면 검토자의 독립성과 대상 리비전을 교차 확인함. [패킷 검사](../harness/scripts/harness.py#L2189) | 단일 인계의 계약은 검사 가능. 기본 패킷 검사 성공만으로 독립 검토가 수행됐다는 근거는 부족함 |
| Cross-model orchestration | ChatGPT·Gemini 질의 절차와 두 모델 토론 프로토콜. 피어·전송 방식 선언, 개별 투표, 불참 시 부분 중단을 규정함. [토론 절차](../skills/debate-models/SKILL.md) | 문서화된 조율 절차. 실제 두 모델의 응답, 피어 중단·복귀와 최종 합의 처리는 이번 감사에서 미실행 |
| Swarm | 공유 보드가 필요한 작업을 호스트의 swarm으로 보내고 메시지에는 패킷 포인터를 싣도록 지정함. [라우팅](../harness/core/ROUTING.md#L25) · [전송 계약](../harness/core/CONTRACTS.md#L5) | 보드와 전달은 호스트에 의존. 중복 인계, 유실 후 재전달, 중단된 피어의 작업 회수를 확인하는 실행 증거가 필요함 |
| Teams | 오케스트레이터가 쓰기 범위를 분리하고 공용 파일 편집을 직렬화함. 구현·검토·운영 역할과 완료 조건이 정의됨. [역할 규칙](../harness/roles/orchestrator.md) | 개별 요청의 Git 범위를 검사함. 동시 작업 전체의 범위 예약과 충돌 복구 성공 여부는 미확인 |
| Rubrics & assessments | 계획 평가, 위험도별 SDLC 게이트, AI 평가 프로필, 별도 judge 보정 및 paired comparison 구현. [SDLC 판정](../skills/sdlc-stage-rubrics/scripts/evaluate_sdlc_gate.py#L334) · [보정](../skills/evaluate-with-rubric/scripts/calibrate_judge.py#L120) | 결정 규칙과 예제 결과는 테스트 가능. 현재 사용 모델에 대한 정확도·신뢰도를 인증하려면 해당 모델·프롬프트·데이터 버전에 묶인 보정 결과가 필요함 |

## 3. [검증] 고정 테스트 결과와 현장 증거

| 확인 항목 | 결과 | 해석 |
|---|---|---|
| 공식 명령 `.venv/bin/python scripts/deploy-and-sync.py --verify-only` | 종료 0. pytest 273건, unittest 30건 통과 | 기준 커밋에서 저장소의 오프라인 게이트 통과 |
| 골든 궤적 | 기대 판정 24/24 일치. 기대 성공 12, 기대 실패 12 | 고정된 호출열에 대한 분류 결과. 에이전트가 실제 과제를 완료한 비율은 별도 측정 대상 |
| 기존 로컬 실험 | Git에서 제외된 `.work/ablation6/`에 사전등록, 편차 기록, 점수표가 있음. 점수표에 Gemini 응답 양식 조건별 중앙값 10과 4 기록 | 특정 응답 양식의 과거 실험. 원 실행·점수는 재검증하지 않았고 팀 성능 판정에 사용하지 않음 |

수정 순서는 궤적 입력 검증과 실행 분리, 벤치마크 누락값 보존, 배포 호출부의 승인·회귀 판정 연결 순을 권장함. 이후 같은 소규모 과제를 단일 에이전트와 팀에 각각 주고, 검토자 이탈 및 작업 재인계 조건에서도 승인된 결과물이 완성되는지 확인하면 두 방식의 성과를 비교할 수 있음.
