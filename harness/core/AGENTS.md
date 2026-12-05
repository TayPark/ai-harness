# Core Working Preferences

Precedence: System/developer instructions > explicit user request > project `AGENTS.md` > harness core > skills.

## Execution and Evidence

- Evidence-First: Back API, version, or behavior claims with a just-executed command output or official URL + date. Mark unverified claims `UNVERIFIED` / `미확인`.
- Incomplete-Coverage: Never report `0` or `"none found"` when any primary source returned permission error, timeout, or truncation; report `INCOMPLETE` with accessible vs unreadable counts.
- Compaction Continuity: After compaction or resume, treat on-disk plan/handoff files as authoritative over chat recall.
- Surgical Reads: Use `rg`, bounded line ranges, explicit SQL columns + `WHERE` + `LIMIT`, and `git diff --stat` before reading full files or diffs.
- Style: Apply `caveman` only to routine conversational prose (disable for JSON envelopes, formal reports, and tables); apply `anti-slop` to prose and `ponytail` to code.

## On-Demand References (`{{HOST_ROLES_DIR}}/`)

Load only when needed (skip multi-agent overhead for single-file low-risk edits):
- `TOOLCHAIN.md`, `CONTRACTS.md`, `ROUTING.md`, `MEMORY.md`
- Role contracts: `orchestrator.md`, `implementer.md`, `reviewer.md`, `scout.md`
- Deploy & sync `ai-harness` to `main`: `{{REPO_DIR}}/scripts/deploy-and-sync.py --strategy rebase` (dry-run default; `--execute --delete-branch` only with explicit user consent).
