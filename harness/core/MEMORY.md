# 4-Tier Memory & Git Handoff Policy

| Tier | Store | Retrieval Rule | Governance |
| --- | --- | --- | --- |
| Tier 1 (Session State) | `.work/handoffs/<run_id>/` | Direct file read | Ephemeral per `run_id`; authoritative over chat after compaction |
| Tier 2 (Exact Facts) | Code, git, JSONL, stdlib SQLite | Exact query only (never vector search) | Source of truth (`rg`, `git`, `SELECT col1, col2 ... WHERE ... LIMIT`) |
| Tier 3 (Project Memory) | `.ai-harness/memory/INDEX.md` (`<=2 KB`) + `.ai-harness/memory/<topic>.md` | Index first, then targeted key/tag read | Git-tracked for local, cloud, and team parity; require frontmatter `provenance`, `refs`, `confidence`, `last_confirmed_at`, `ttl_days`; user inspect/edit/delete |
| Tier 4 (Raw Artifacts) | `.work/handoffs/<run_id>/artifacts/` | Pointer + `sha256` lookup | Offload payloads `>2 KB`; excerpt `<=10 lines`; verify `sha256` before reuse |

## Local & Cloud Portability Rules

- Do not depend on `$HOME` state for project correctness; cloud sessions must run cleanly from the checked-out Git repo and handoff doc/prompt alone.
- Treat host-native memories (Claude/Codex built-in memory) as secondary read-only fallbacks; durable project facts belong in `.ai-harness/memory/`.
- Never use vector similarity or fuzzy recall for file paths, symbols, commit SHAs, config keys, schema versions, or numeric metrics.
- Extract and consolidate Tier 3 memories asynchronously at session end or handoff, never inside active tool loops.
- Never commit secrets, raw personal data, or local absolute paths (host-specific home or workspace directories) to `.ai-harness/memory/` or `.ai-harness/handoffs/`.

## Git-Synced Cross-Session Handoff

- Store active cross-session handoffs on the working branch at `.ai-harness/handoffs/<slug>.md` so local and cloud sessions sync via `git pull` and `git push`.
- Include these compact sections in each handoff doc:
  1. Goal and current scope
  2. Locked decisions (with rationale)
  3. Branch name and base commit SHA
  4. Verified (`PASS`) vs. `UNVERIFIED` items
  5. Open blockers or risks and next single step
  6. Self-contained copy-pasteable Handoff Prompt (`<=25 lines`)
- **Pre-merge Hygiene**: Before merging to `main`, promote durable learnings (`0-3` items) into `.ai-harness/memory/` (or an ADR) and delete ephemeral `.ai-harness/handoffs/<slug>.md` files.
