# Host Override: Codex

- Patch-First & Context Offloading: `apply_patch`를 우선 사용하고 워커 패치 통합 전 `git diff --name-only`로 `write_scope`를 대조함. 검색·필터링을 먼저 쓰고 대용량 로그는 `context-mode` 또는 `headroom`으로 오프로드함.
- Memory Lookup: 주입된 과거 참조가 없으면 허용 범위에서 `memories_v2`·`memories`를 읽기 전용으로 조회하고 원본 파일과 대조함(조회 중 기억 수정·삭제 금지).
