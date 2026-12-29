# Host Override: Codex

- Worker Patch Scope: 워커 패치 통합 전 `git diff --name-only`로 `write_scope`를 대조함.
- Memory Lookup: 주입된 과거 참조가 없으면 허용 범위에서 `memories_v2`·`memories`를 읽기 전용으로 조회하고 원본 파일과 대조함(조회 중 기억 수정·삭제 금지).
