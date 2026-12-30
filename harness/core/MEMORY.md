# 4-Tier Memory Policy

| Tier | Store | Retrieval Rule | Governance |
| --- | --- | --- | --- |
| Tier 1 (Session State) | `.work/handoffs/<run_id>/` | Direct file read | Ephemeral per `run_id`; authoritative over chat after compaction |
| Tier 2 (Exact Facts) | Code, git, JSONL, stdlib SQLite | Exact query only (never vector search) | Source of truth (`rg`, git, `SELECT col1, col2 ... WHERE ... LIMIT`) |
| Tier 3 (Semantic Memory) | Plain local Markdown or JSON/SQLite | Targeted key/tag lookup | Require `provenance`, `confidence`, `last_confirmed_at`, `ttl_days`; user inspect/edit/delete |
| Tier 4 (Raw Artifacts) | `.work/handoffs/<run_id>/artifacts/` | Pointer + `sha256` lookup | Offload payloads `>2 KB`; excerpt `<=10 lines`; verify `sha256` before reuse |

- Never use vector similarity or fuzzy recall for file paths, symbols, commit SHAs, config keys, schema versions, or numeric metrics.
- Extract and consolidate Tier 3 memories asynchronously at session end or handoff, never inside active tool loops. Never persist secrets, raw personal data, or personal absolute paths.

## Cross-Session Handoff

- To continue work in another local or cloud session, commit `.ai-harness/handoffs/<slug>.md` on the working branch with the goal, decisions, verified vs `UNVERIFIED` items, and next step.
- Open handoffs by exact path or with `rg --hidden`; plain `rg` skips `.ai-harness/`.
- Delete the handoff before merging to `main`. Without a squash merge it stays in git history.
