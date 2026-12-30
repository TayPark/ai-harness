# 모델 부적합 내용 삭제 계획 · 2026-12-29

대상 모델은 Claude Opus 5.5, Claude Opus 5.6, `gpt-6.2-sol`, `gpt-6.3-astra`. A1-A6은 이 문서와 같은 변경에서 적용함. C1은 이후 별도 변경에서 추천안대로 적용함. B는 아직 적용하지 않음. 행 번호는 A 적용 전 상태를 가리키며 `README.md`는 아래쪽으로 갈수록 1-2행 차이가 날 수 있음.

## 결론

- 바로 고친 것은 6건(A1-A6). 모델 API와 어긋나거나 저장소의 다른 내용과 모순됨.
- 측정 후 지울 것은 6건(B1-B6). 모델이 이미 하는 일을 다시 지시하거나 과하게 제약하는 문구임.
- 사용자가 정할 것은 1건(C1). `caveman` 문체 규칙은 Opus 5.6에서 가독성을 떨어뜨릴 수 있으나 사용자 취향이기도 함.
- 승인 단계, 독립 검증, 읽기 전용, 해시·경로·샌드박스 검사는 모두 유지함.

임시 사본에서 A·B·C의 대부분을 시험 삭제한 결과(범위는 각 표와 아래 설명 참고), pytest 373건 중 2건만 깨짐. 둘 다 삭제 대상 문구나 개수를 고정한 테스트임(A5, C1).

## 판단 근거

| 모델 | 확인한 사실 | 이 저장소에 주는 의미 |
|---|---|---|
| Opus 5.5, 5.6 | 사고를 끌 수 없고 `temperature`를 보내면 400. 조절 수단은 effort | 온도 필수 기록과 비추론 모델용 우회 문구가 맞지 않음 |
| Opus 5.6 | 문법을 줄이라는 문체 지시를 글자 그대로 따름 | `caveman` 규칙의 부작용이 5.5보다 큼 |
| Sol, Astra | GPT-6.2 안내가 `temperature` 제거를 요구. Sol은 effort `none`을 거부 | 온도 문제는 네 모델에 공통으로 해당 |
| Astra | 넓은 서식·코딩 문체 지시는 한 번에 하나씩 빼며 시험하고, 고정 절차와 일괄 읽기 규칙은 줄이라고 권고 | B 항목의 주된 근거 |

출처: [GPT-6.2 안내](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.2-astra), [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol), [GPT-6.3 Astra 안내](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra), [Astra용 스킬·프롬프트 정리](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra). Claude 쪽은 Claude Code에 포함된 `claude-api` 스킬의 `prompt-audit.md`와 `model-migration.md`를 따름.

확인하지 못한 것:

- `UNVERIFIED`: 네 모델에서 문구를 뺐을 때의 품질 변화. 과거 비교 실험의 피험 모델은 Sonnet 5.5 등이었음.
- `UNVERIFIED`: Sol만을 위한 공식 삭제 지침. 찾지 못해 B 항목은 주로 Astra 지침에 근거함.
- GPT-6.3 Astra 문서에는 `temperature` 언급이 없음. 6.2에서 옮길 때 모델 이름 교체가 중심이라는 설명을 근거로 같은 제약이 있다고 추정함.

## A. 적용한 항목

| ID | 위치 | 부적합한 이유 | 조치 | 시험 결과 |
|---|---|---|---|---|
| A1 | `skills/evaluate-with-rubric`: `PROMPT-v2.md:20,40`, `schemas/report-v2.schema.json:78`, `scripts/common.py:631,663`, `scripts/calibrate_judge.py:105-117` | 온도가 필수라서, 온도를 설정할 수 없는 judge도 값을 지어내야 검증을 통과함. 반대로 effort는 동일성 비교에 없어 `low`와 `max`가 같은 judge로 처리됨 | 온도를 필수에서 빼고 선택 필드로 남김(기존 보고서와 온도를 받는 모델용). 예시 값 `0.0` 삭제. 온도와 `reasoning_effort` 중 하나는 반드시 기록하게 하고 effort를 동일성 비교에 추가. `PROMPT-v2.md:20`에도 같은 규칙을 적음 | 새 규칙을 `tests/test_eval_harness.py`에서 검사 |
| A2 | `harness/core/CONTRACTS.md:12,14` | "non-reasoning calls"용 우회 문장. 네 모델은 모두 답하기 전에 추론함 | 둘째 문장과 제목의 `& Single-Shot Reasoning` 삭제. `validate-packet`이 검사하는 키 순서는 유지 | 통과 |
| A3 | `harness/roles/orchestrator.md:8`, `README.md:54-55` | "4-layer prompt order"와 2-Pool/3-Pool 규칙의 정의가 `CONTRACTS.md`와 `ROUTING.md`에 없음 | 역할 문구와 README 4-Layer 항목 삭제. 2-Pool/3-Pool 항목은 검증기가 실제로 검사하는 `cache_cohort` 라벨 설명 한 줄로 교체 | 통과 |
| A4 | `README.md:26-31,38-39,208`, `skills/sdlc-stage-rubrics/agents/openai.yaml:3` | `ROUTING.md`에 없는 "Default Model Pool"을 인용함. 이진 판정 스킬을 "weighted", "0-4 rubrics"로 소개함 | 모델 풀 열과 추천 모델 문구 삭제. 채점 설명은 "binary Pass/Fail"로 정정 | 통과 |
| A5 | `harness/overrides/codex.md:3` | `context-mode`와 `headroom`은 이 저장소가 설치하거나 정의하지 않는 외부 도구임. `apply_patch` 우선 사용은 Codex가 기본으로 아는 방법임 | `apply_patch` 문구와 로그 오프로드 문장 삭제. 로그 분리는 `CONTRACTS.md`의 Data Plane 규칙에 남아 있음. `write_scope` 대조는 유지. `tests/test_harness.py:90`의 표식은 남는 문구로 교체 | 표식을 바꾸기 전 `test_host_sync_symmetry_and_role_separation` 실패, 교체 후 통과 |
| A6 | `harness/core/AGENTS.md:9` | "확정 수치와 판단만 제시"가 `RESPONSE.md:5-6`의 미확인 표시 의무와 충돌 | "만" 제한을 빼고 "결과를 제시"로 변경. 직접 실측하라는 권한은 유지 | 통과 |

`harness/overrides/codex.md:4`의 `memories_v2`와 `memories`는 Codex 안에서 실제 도구 이름을 확인한 뒤 결정함(`UNVERIFIED`).

## B. 측정 후 지울 항목

| ID | 위치 | 부적합한 이유 | 조치 | 남길 것 |
|---|---|---|---|---|
| B1 | `PROMPT-v2.md:13,16,54,62`와 연결 문구(`SKILL.md:50`, `references/eval-lifecycle.md:26`) | 판정 전에 비평을 쓰게 해 추론을 유도하는 장치. 추론 모델에는 효과가 작고 검증기도 순서를 검사하지 않음 | 순서 강제와 "critique-first reasoning" 표현 삭제 | 근거 ID와 짧은 `rationale` |
| B2 | `harness/roles/implementer.md:19-20`, 짝 문구 `reviewer.md:19`의 "paranoia/change-detector test" | 일반적인 이름 짓기·테스트 작성 요령. Astra 안내가 줄이라고 한 유형 | 한 줄씩 빼며 비교. 구현자와 검토자의 짝을 함께 수정 | `implementer.md:15-18`. 입력 경계와 파서 규칙이며 검토자의 P1 판정 기준과 연결됨 |
| B3 | `harness/core/TOOLCHAIN.md:13-16` | Rust, Go, Java, Ruby의 기본 도구를 다시 설명 | 네 행 삭제 | `uv`·`pnpm` 선호, lockfile 규칙 |
| B4 | `skills/debate-models`: `SKILL.md:11,20,55`, `transport-aside-web.md:16,18`, `transport-local-cli.md:11,16,23` | `MUST`와 `never silently`를 반복하고 1,800단어 상한을 고정 | 피어 선언과 무단 교체 금지는 `SKILL.md`에 한 번만 서술. 단어 상한 삭제 | 라운드·투표 규칙, 재시도 한도, 로컬 서브에이전트의 사용자 승인, 실패 시 중단 |
| B5 | `skills/anti-slop/references/banned-patterns.md:19-22` | 단어 전면 금지 목록. 동사 14개 중 13개는 `check_slop.py`가 이미 검출함 | 중복 13개 삭제. 엄격 모드도 `delve` 1회는 허용하므로 전면 금지에서 밀집 검사로 완화되는 변경임 | 검출되지 않는 비유적 `navigate`와 `landscape`, 서법 보존 규칙 |
| B6 | `root-cause-analysis/SKILL.md:26`, `interview-for-requirements/references/discovery-protocol.md:5` | 단계 수나 순서를 고정해 모델이 순서를 정할 여지를 줄임 | "3-5 levels"는 근거가 끝날 때까지로, 질문 순서는 선행 조건이 있을 때만으로 완화 | 추측 연쇄 금지, 질문 수 상한. `sdd-02`의 단계 순서는 입력 검증과 연결돼 있어 제외 |

B1의 `PROMPT-v2.md`, B2(절 전체로 더 넓게), B3, B4의 일부, B5를 시험 삭제했고 새로 깨진 테스트는 없음. B6은 미시험. 테스트 통과는 참조가 깨지지 않았다는 뜻일 뿐, 응답 품질이 유지된다는 증거는 아님.

## C. 사용자가 정할 항목

**C1. `harness/core/RESPONSE.md:3`의 `caveman` 규칙.** 이 스킬은 관사 생략과 문장 조각을 권하고 세션 내내 유지됨. Opus 5.6은 이를 그대로 따라 긴 분석이 읽기 어려워질 수 있음. 반면 `RESPONSE.md` 전체는 과거 실험에서 효과가 확인되어 유지한 파일임(커밋 `456b163`, 네 모델은 미측정).

- 추천: `caveman` 문장만 삭제하고 `-함 / -임 / -됨` 간결체와 결론 우선 규칙은 유지. 스킬은 직접 부를 때만 사용.
- 스킬까지 제거할 경우: `harness/upstream-skills.lock.json`, `README.md:7,101`, `tests/test_harness.py:1587`의 개수 3을 함께 수정. 시험 삭제에서 이 테스트의 실패를 확인함.

## 유지할 내용

- 사람 승인, T2/T3 독립 검토, T3 최종 승인, 두 번 실패 시 중단
- 읽기 전용, 비밀정보, 신뢰할 수 없는 데이터, 해시·경로·샌드박스 규칙
- 패킷 스키마와 `freeze-prefix`·`cache_cohort` 코드. 동작하고 테스트도 있어 모델 적합성 문제가 아님
- 루트 `AGENTS.md`의 검증 명령, Gemini 전용 설정

## 실행 순서

각 단계는 별도 커밋으로 나눠 문제가 생기면 그 커밋만 되돌림.

| 단계 | 내용 | 등급 | 완료 기준 |
|---|---|---|---|
| 1 (적용) | A2-A6 문서·역할·테스트 표식 수정 | T1 | 전체 게이트 통과, 삭제한 문구 검색 결과 0건 |
| 2 (적용) | A1 스키마·검증 코드 수정, 온도 없는 보고서와 effort 불일치 테스트 추가 | T2 | 새 테스트가 수정 전 실패, 수정 후 통과. 독립 검증 PASS |
| 3 (적용) | C1 결정 반영 | T1 | 전체 게이트 통과 |
| 4 | B1-B6을 한 항목씩 비교 후 삭제 | T1 | 아래 측정 기준 충족 |
| 5 | `harness.py sync`로 배포 | 승인 필요 | `doctor --check-runtime` 통과 |

- 2단계는 보호 경로 `skills/evaluate-with-rubric/scripts/`를 바꾸므로 커밋에 `Gate-Edit: <reason>`이 필요함. `PROMPT-v2.md`가 바뀌어 저장소 밖에 보관한 기존 calibration은 무효가 됨. B1에서도 프롬프트가 다시 바뀌므로 재실행은 B1 결정 뒤에 한 번만 함. 저장소 안에는 calibration 결과가 없음.
- B 항목 측정: 항목마다 대표 과제 5개를 네 모델에서 삭제 전후로 실행. 필수 조건 위반이 늘지 않고 판정이 나빠지지 않으면 삭제, 아니면 복원. 5개는 회귀를 거르는 최소 표본이며 우열을 증명하는 크기는 아님.

## Codex 서브에이전트 배정

메인 세션의 토큰을 줄이기 위해 읽기와 실행을 Codex에 맡김. 메인 세션은 지시·판정·통합만 담당함.

| 작업 | 담당 | 메인 세션이 받는 것 |
|---|---|---|
| 1-4단계의 문구 삭제와 테스트 수정 | Sol, `medium` | 변경 파일, 명령, 종료 코드 |
| 2단계 테스트 작성·디버깅 | Sol, `medium` | 실패 원인과 통과 로그 |
| 삭제 전후 비교 실행 | 네 모델 | 항목별 판정표 |
| 2단계 독립 검증 | Astra `high`와 `verifier`를 병렬로 | PASS/FAIL과 `path:line` |

- Codex 쪽 효과는 5단계 배포로 `harness/core` 규칙이 Codex 홈에 설치된 뒤에 생김.

## 별도로 다룰 문서 불일치

모델 적합성과 무관하므로 이번 삭제에 넣지 않음.

- `sdd-02/references/workflow-contracts.md:12,22`는 `R-001`을 쓰지만 게이트 스키마와 `sdd-01`은 `R-01` 형식을 씀.
