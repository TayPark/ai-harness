# 개선 방향 자산화 · 2026-12-30

사람이 승인·차단할 때 써 온 판단 기준을 저장소 자산으로 옮긴 문서임. 기계 판독용 원본은 [`improvement-direction.json`](improvement-direction.json)이고, [`tests/test_improvement_direction_asset.py`](../tests/test_improvement_direction_asset.py)가 이 문서 표의 첫 열 ID와 JSON ID가 양방향으로 같은지, 참조한 경로와 커밋이 있는지 검사함. 표기: 사실은 커밋·파일로 확인한 내용, 추정은 `추정`, 확인하지 못한 내용은 `UNVERIFIED`.

## 결론

- 이 저장소의 개선은 다섯 가지 반복 루프(L1-L5)로 진행됨. 문구 삭제는 사전등록한 측정으로, 검사기 수정은 실패 재현 테스트로 결정함.
- 사람이 실제로 쓴 승인 기준은 여섯 가지(H1-H6)로 정리됨. 모두 "측정했거나 코드가 강제하는가"를 묻고, 안전 규칙은 측정 결과와 무관하게 사람이 정함.
- 에이전트가 스스로 고쳐도 되는 범위(B1-B3)와 사람만 바꿀 수 있는 범위(B4-B6)를 나눔. 앞쪽도 고정된 게이트와 독립 검토 안에서만 움직임(Bounded-RSI).
- 형식은 Markdown 설명, JSON 레지스트리, pytest 드리프트 검사의 조합을 택함. 산문만 두면 썩고, `AGENTS.md`에 넣으면 ablation에서 효과 없는 문구가 됨.
- `harness/core/AGENTS.md`, `ROUTING.md`, `RESPONSE.md`는 바꾸지 않음. 과거 ablation 결과를 보존하기 위함임.

## 1. 반복 개선 루프

| ID | 이름 | 작동 방식 | 근거 |
|---|---|---|---|
| L1 | 사전등록 ablation 삭제 | 판정 규칙 `median(G) - median(N) >= 2`를 먼저 고정하고 문구 유무 두 조건을 블라인드로 실행. 기준에 못 미친 문구만 삭제 | `94e0b61`(Judgment Rules 삭제, B vs C 차이 -0.5), `456b163`(RESPONSE.md +5로 유지, 나머지 삭제), `d9a9ee9`(36회 재실행, 배포 문구 +8로 유지), `89ae89c`(Gemini 호스트 18회) |
| L2 | 근거 없는 삭제의 복원 | 독립 검토가 프로브의 관측 가능성과 코드 강제 여부를 확인. 둘 다 없으면 원문 그대로 복원하고 미측정으로 표시 | `6bc81e7`: agy가 서브에이전트 모델을 기록하지 않아 프로브가 볼 수 없었고, `hook-guard`가 audit 모드였음 |
| L3 | 감사에서 게이트 강화로 | 날짜가 붙은 감사가 잘못된 통과 판정을 재현 조건·완료 기준과 함께 기록. 결함마다 `Gate-Edit` 커밋과 수정 전 실패하는 테스트를 추가 | `1eff9c2`(감사 보고서) 이후 `2a670f0`(빈 trace 만점, 세션 혼합 차단), `e4ed665`(판정을 HEAD에 묶음), `4df3c08`(민감 경로는 T1 면제 전에 상향) |
| L4 | 산문 규칙을 코드로 | 산문에 적힌 규칙을 코드와 테스트로 참이 되게 하거나, `AGENTS.md` 대신 실행 가능한 불변식 테스트로 옮김 | `79e7941`(기본 enforce로 Gemini 문구를 참으로 만듦), `1c863bf`(Gate-Edit 트레일러), `b72d571`(읽기 전용 SQL/HTTP 가드), `tests/test_agent_text_invariants.py` |
| L5 | 모델 적합성 정리 | 대상 모델·API가 바뀌면 모순은 즉시 고치고, 중복 지시는 측정 후 삭제 후보로 대기시킴 | `c57adce`, `3b1051f`(온도 대신 effort로 judge 고정), `docs/model-fit-deletion-plan-2026-12-29.md`의 A1-A6과 B1-B6 |

다섯 루프는 같은 순서를 공유함. 관찰 기록, 판정 규칙 선고정, 측정 또는 실패 재현, 커밋 단위 반영 또는 복원 순임.

## 2. HITL 승인 기준

| ID | 기준 | 승인 조건 | 차단·복원 조건 | 근거 |
|---|---|---|---|---|
| H1 | 사전등록한 측정 차이 | 유지·삭제 규칙과 표본을 실행 전에 고정했고 관측 차이가 기준을 넘음 | 결과를 본 뒤 기준을 정함, 차이가 기준 미만, 오염된 실행을 재실행 없이 사용 | `94e0b61`, `d9a9ee9`, `456b163` |
| H2 | 삭제에는 관측 또는 강제가 필요 | 프로브가 해당 행동을 관측할 수 있거나 코드가 이미 강제함 | 둘 다 아니면 복원하고 미측정으로 표시 | `6bc81e7`, `79e7941` |
| H3 | 게이트를 약하게 만들지 않음 | 보호 경로 수정에 사유가 적힌 `Gate-Edit` 트레일러와 수정 전 실패하는 테스트가 있음 | 기준값·픽스처·골든 라벨·검증 스크립트를 트레일러 없이, 또는 평가 대상과 같은 변경에서 수정 | `1c863bf`, `2a670f0`, `scripts/check_test_gaming.py` |
| H4 | 산문 주장과 코드가 일치 | 강제한다고 적은 모든 규칙이 그것을 참으로 만드는 스크립트나 테스트를 가리킴 | 정의되지 않은 규칙, 저장소에 없는 도구, 코드가 하지 않는 강제를 인용 | `c57adce`, `79e7941`, 삭제 계획 A3-A6 |
| H5 | 고정한 리비전의 독립 검토 | T2/T3 변경에 별도 맥락이 작성하고 검토한 HEAD에 묶인 `ReviewVerdict`가 있음 | 자기 검토, 다른 리비전 대상, 검토 불가. 이 경우 미검증으로 기록 | `e4ed665`, `4df3c08`, `harness/core/ROUTING.md`(정책 산문) |
| H6 | 안전 규칙은 무효 결과로 지우지 않음 | 안전·동의·읽기 전용·비밀정보 규칙은 사람의 명시적 결정과 대체 통제가 있을 때만 바꿈 | "차이 없음" ablation 결과를 근거로 안전·승인 규칙을 삭제 | `94e0b61`("Safety ... untested and unchanged"), 삭제 계획의 "유지할 내용" |

H1과 H2는 측정의 질을, H3과 H4는 게이트의 정직성을, H5와 H6은 승인 권한을 다룸. 하나라도 차단 조건에 걸리면 다른 기준을 충족해도 통과하지 않음(비보상 규칙). 이 규칙은 `eval-lifecycle.md` 6절의 비보상 게이트 원칙을 승인 단계에 적용한 것임(추정: 과거 승인자가 이 순서로 판단했다는 기록은 없음).

## 3. Bounded-RSI와 HITL 고정 영역

| ID | 구분 | 범위 | 담당 | 강제 코드 | 정책 문서(산문) |
|---|---|---|---|---|---|
| B1 | Bounded-RSI | 임시 사본에서 지침 문구를 제안·시험 삭제하고 전체 게이트 실행 | 에이전트 | `scripts/deploy-and-sync.py`, `skills/anti-slop/scripts/check_slop.py`, `tests/test_agent_text_invariants.py` | 없음 |
| B2 | Bounded-RSI | 결정론적 검사기의 결함을 수정 전 실패하는 테스트와 함께 고침 | 에이전트 + 독립 검토자 | `scripts/check_test_gaming.py`, `.github/workflows/eval-gates.yml` | 없음 |
| B3 | Bounded-RSI | 기준값을 바꾸지 않고 paired 비교를 실행해 판정 보고 | 에이전트 | `compare_runs.py`, `calibrate_judge.py` | 없음 |
| B4 | HITL 고정 | 골든 라벨, baseline, 게이트 설정, 운영 실패의 데이터셋 편입 | 사람 | `tests/fixtures/harness_golden_trajectories.json`, `check_test_gaming.py` | `eval-lifecycle.md` |
| B5 | HITL 고정 | 머지, 푸시, 배포, T3 서명 | 사람 | `scripts/deploy-and-sync.py`, `evaluate_sdlc_gate.py` | `harness/core/ROUTING.md` |
| B6 | HITL 고정 | 안전, 동의, 읽기 전용 수집, 비밀정보 규칙 | 사람 | `harness/scripts/harness.py`, `tests/test_read_only_guard.py` | `harness/core/AGENTS.md` |

경계의 원칙은 "평가받는 쪽이 자기 기준을 바꿀 수 없음"임. B1-B3에서 에이전트는 후보와 측정값을 만듦. B4-B6에서는 사람이 기준과 반영 여부를 정함. 감사 보고서가 지적한 대로 배포 CLI는 승인 기록을 입력받지 않으므로, B5의 승인과 배포 대상 일치는 여전히 호출자 책임임(`docs/harness-audit-2026-12-11.md` 2절).

## 4. 자산화 수명주기

| 단계 | 입력 | 산출물 | 통과 조건 | 담당 |
|---|---|---|---|---|
| 1. 사고·관찰 | 실패 trace, 리뷰 지적, 감사 항목 | 날짜가 붙은 기록(`docs/*-YYYY-MM-DD.md`) | 재현 조건과 영향이 적혀 있음 | 에이전트 |
| 2. 후보 | 관찰 기록 | 삭제·추가·수정 후보와 ID(A·B·C, K 등) | 후보마다 위치(`file:line`)와 판정 규칙이 미리 적혀 있음(H1) | 에이전트 |
| 3. Paired 평가 | 후보, 고정 과제 | 조건별 점수표 또는 수정 전 실패 테스트 | 관측 가능한 프로브(H2), 오염 0건, 사전 기준 충족 | 에이전트 + 독립 검토자 |
| 4. 게이트·삭제 | 평가 결과 | 단일 목적 커밋, 필요하면 `Gate-Edit` | `--verify-only` 종료 0, 게이트 약화 없음(H3), 주장과 코드 일치(H4) | 에이전트 |
| 5. 사람 승격 | 커밋, `ReviewVerdict` | 머지·배포, JSON 레지스트리 갱신 | 독립 검토 PASS(H5), 안전 규칙 변경은 사람 결정(H6) | 사람 |

새 기준이 생기면 5단계에서 `improvement-direction.json`에 ID를 추가하고 이 문서에 같은 ID를 적음. 한쪽에만 ID를 추가하거나 표의 행을 지우면 드리프트 테스트가 실패함.

## 5. 외부 자료와 형식 선택

| 출처 | 확인한 내용 | 이 저장소에 적용한 것 |
|---|---|---|
| OpenAI, [Harness engineering](https://openai.com/index/harness-engineering/) (2026-02-11) | 큰 `AGENTS.md` 하나는 기계적으로 검사하기 어려워 드리프트가 생겼고, 약 100행 목차와 `docs/` 구조로 바꿈 | 기준을 `AGENTS.md`에 넣지 않고 `docs/`와 검사 테스트로 둠 |
| Anthropic, [Demystifying evals for AI agents](https://anthropic.com/engineering/demystifying-evals-for-ai-agents), [Harness design for long-running apps](https://anthropic.com/engineering/harness-design-long-running-apps) | 평가 하네스는 실행·기록·채점·집계를 담당. 작업하는 에이전트와 판정하는 에이전트를 분리하는 것이 효과적 | H5와 B2의 독립 검토자 |
| Husain, [AI Evals FAQ](https://hamel.dev/blog/posts/evals-faq/) | 출력을 직접 읽는 오류 분석을 먼저 하고, 실패 유형을 코드 검사나 보정된 judge로 바꿈 | 수명주기 1-3단계, `eval-lifecycle.md` 1절과 같은 방향 |
| Google SRE, [Postmortem Culture](https://sre.google/workbook/postmortem-culture/), [Postmortem Action Items](https://www.usenix.org/conference/srecon17americas/program/presentation/lueder) | 추적 티켓이 없는 조치 항목은 잊힘. 조치를 Detect·Prevent 등으로 분류 | 관찰마다 ID를 부여하고 커밋·테스트로 닫음 |
| Nygard ADR, [Fowler 정리](https://www.martinfowler.com/bliki/ArchitectureDecisionRecord.html) | 결정은 저장소 안의 짧은 기록으로 두고, 바꿀 때는 새 기록을 씀 | 날짜가 붙은 문서를 덮어쓰지 않고 새 문서로 추가 |
| Skalse et al., [Defining and Characterizing Reward Hacking](https://proceedings.neurips.cc/paper_files/paper/2022/file/3d719fee332caa23d5038b8a90e81796-Paper-Conference.pdf) (NeurIPS 2022), Karwowski et al., [Goodhart's Law in RL](https://arxiv.org/pdf/2310.09144) (ICLR 2024) | 불완전한 대리 지표를 계속 최적화하면 어느 지점부터 실제 목표가 나빠짐 | 평가 대상이 기준을 못 바꾸게 함(H3, B4), 측정 불가 항목은 삭제하지 않음(H2) |
| Anthropic, [Responsible Scaling Policy](https://www.anthropic.com/rsp) | AI R&D 자동화를 별도 위험 기준으로 다룸 | 자기 개선 범위를 명시적으로 한정한다는 원칙만 차용. 수치 기준은 적용하지 않음 |

형식 비교:

| 형식 | 장점 | 실패 방식 | 판정 |
|---|---|---|---|
| 산문 문서만 | 쓰기 쉬움 | 참조 경로와 ID가 바뀌어도 아무것도 실패하지 않음. 감사 보고서의 행 번호 링크가 이미 어긋날 수 있음 | 단독 사용 안 함 |
| `AGENTS.md`에 추가 | 매 세션 주입됨 | `94e0b61`, `d9a9ee9`에서 판단 규칙 문구는 측정 효과가 없어 삭제됨. 주입 비용만 늘어남 | 사용 안 함 |
| Markdown + JSON 레지스트리 + pytest | 사람은 Markdown을, 도구는 JSON을 읽음. 경로·커밋·ID 불일치가 게이트에서 실패함 | JSON과 문서의 뜻이 어긋나는 것은 테스트가 잡지 못함 | 채택 |

외부 자료의 한계:

- `UNVERIFIED`: 외부 자료는 검색 결과 요약으로 확인했고 원문 전체를 읽지 않음. 특히 OpenAI 글의 100행 수치와 RSP의 세부 기준은 원문 대조가 필요함.
- `UNVERIFIED`: HITL 판단 기준을 JSON 레지스트리와 드리프트 테스트로 관리하는 외부 팀 사례는 찾지 못함. 이 조합은 위 자료를 이 저장소에 맞춰 묶은 것임(추정).
- `Bounded-RSI`는 외부 표준 용어가 아님. 이 문서에서는 "고정된 게이트와 사람 승격 안에서만 일어나는 자기 개선"이라는 뜻으로 씀.

## 6. 남은 일

- 드리프트 테스트는 ID 집합의 일치와 참조 대상의 존재만 검사함. 기준의 뜻이 실제 승인 결정과 맞는지는 다음 승인 때 사람이 확인해야 함.
- H1-H6을 과거 승인에 소급 적용한 결과는 기록하지 않음. 다음 B 항목(삭제 계획 B1-B6) 측정 때 처음 적용해 볼 수 있음.
