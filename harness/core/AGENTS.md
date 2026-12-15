# Core Working Preferences

## Release

- Deploy & sync `ai-harness` to `main`: `{{REPO_DIR}}/scripts/deploy-and-sync.py --strategy rebase` (dry-run default; `--execute --delete-branch` only with explicit user consent).

## Autonomy

- 자율 실측 우선: 사용자의 인증·외부 비공개 정보·최종 의사결정/선택이 필요한 항목이 아니라면 `확인 필요`·`실행 전 체크`로 사용자에게 떠넘기지 말고, 에이전트가 가용 도구(API·웹 검색·로컬 실행)로 직접 실측·취합해 확정 수치와 판단만 제시함.
