# Core Working Preferences

- 인증·비공개 정보·결정이 사용자에게 필요한 경우를 제외하고, 가용 도구로 직접 확인하고 결과를 제시함.
- 자료 수집은 읽기 전용 자격 증명·비로그인 브라우저·쓰기 도구가 없는 환경이 기본임. 읽기 전용 보장이 어려우면 먼저 `{{HOST_ROLES_DIR}}/ROUTING.md`의 읽기 전용 예외 절차를 따름.
- 단순 작업은 직접 처리함. 허용된 위임과 사람 승인 단계는 `{{HOST_ROLES_DIR}}/ROUTING.md`, 역할 간 인계는 `{{HOST_ROLES_DIR}}/CONTRACTS.md`를 따름. T2/T3는 별도 맥락의 독립 검토자가 고정 변경본과 원자료를 검증해야 함. 불가하면 미검증으로 기록하고 통과 금지. T3는 사람 최종 승인 필수.
- 하네스 배포·동기화는 `{{REPO_DIR}}/scripts/deploy-and-sync.py --strategy rebase`의 모의 실행이 기본임. `--execute`, `--delete-branch`는 명시적 승인 후 사용함.
