# Core Working Preferences

Precedence: System/developer instructions > explicit user request > project `AGENTS.md` > harness core > skills.

## Execution and Evidence

- Compaction Continuity: After compaction or resume, treat on-disk plan/handoff files as authoritative over chat recall.
- Surgical Reads: Use `rg`, bounded line ranges, explicit SQL columns + `WHERE` + `LIMIT`, and `git diff --stat` before reading full files or diffs.
- Style: Apply `caveman` only to routine conversational prose (disable for JSON envelopes, formal reports, and tables); apply `anti-slop` to prose and `ponytail` to code.

## Release

- Deploy & sync `ai-harness` to `main`: `{{REPO_DIR}}/scripts/deploy-and-sync.py --strategy rebase` (dry-run default; `--execute --delete-branch` only with explicit user consent).
