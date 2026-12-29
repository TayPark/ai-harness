# Core Working Preferences

## Release

- Deploy & sync `ai-harness` to `main`: `{{REPO_DIR}}/scripts/deploy-and-sync.py --strategy rebase` (dry-run default; `--execute --delete-branch` only with explicit user consent).

## Autonomy

- 자율 실측 우선: 사용자의 인증·외부 비공개 정보·최종 의사결정/선택이 필요한 항목이 아니라면 `확인 필요`·`실행 전 체크`로 사용자에게 떠넘기지 말고, 에이전트가 가용 도구(API·웹 검색·로컬 실행)로 직접 실측·취합해 결과를 제시함.

## 작업 배정과 승인

- 단순 작업은 직접 처리함. 위임은 사용자·호스트가 허용한 도구와 권한 안에서만 수행함. 작업 분담·승인은 `{{HOST_ROLES_DIR}}/ROUTING.md`, 역할 간 인계는 `{{HOST_ROLES_DIR}}/CONTRACTS.md`를 필요할 때 조회함.
- 기존 사람 승인 단계를 유지함. T2/T3는 고정한 변경본과 원자료를 별도 맥락의 독립 검토자가 검증해야 함. 불가하면 미검증으로 기록하고 통과 금지. T3는 사람의 최종 승인 필수.

## Read-Only Collection & Override

- 탐색·자료 수집 기본 원칙: DB·사내 API·로컬 파일·웹 조회는 읽기 전용 계정·토큰, 비로그인 브라우저 프로필, 쓰기 도구가 제거된 환경에서 실행하는 것을 기본으로 삼음.
- 예외 경계 처리: 로그인 필수 페이지나 `POST` 조회 API처럼 기술적으로 쓰기 차단이 어려운 대상은 클릭·입력·제출을 막거나 사람 확인(`force_ask`) 후 실행함.
- 프로젝트·상황별 예외(Override): 읽기 전용 계정이 아직 발급되지 않아 기존 전체 권한 계정으로 조회해야 하는 등 불가피한 경우에는 프로젝트 설정(`.ai-harness/read-only-policy.json`) 또는 환경변수(`AI_HARNESS_RO_OVERRIDE`)에 사유·허용 범위·만료일을 적어 예외를 적용함. 예외 적용 중에도 `DELETE`/`UPDATE`/`DROP` 같은 파괴적 쓰기 명령 차단은 유지함.

## Memory & Handoff

- 프로젝트 영구 기억은 레포의 `.ai-harness/memory/INDEX.md`를 우선 조회하고, 세션 내 대용량 오프로딩과 Git 기반 세션 간 핸드오프(`.ai-harness/handoffs/<slug>.md`)는 `{{HOST_ROLES_DIR}}/MEMORY.md`를 따름.
- 로컬·클라우드 세션 모두 `$HOME` 상태에 의존하지 않고 Git 레포와 핸드오프 문서·프롬프트만으로 동작해야 함.
