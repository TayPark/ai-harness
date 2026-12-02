# 4-Tier Memory Policy

On-demand memory architecture for cross-session continuity without bloating always-loaded prompts or requiring an external vector database.

## Tier Overview

| Tier | Store | Retrieval Rule | Governance |
| --- | --- | --- | --- |
| Tier 1 (Session State) | `.work/handoffs/<run_id>/` | Direct file read | Ephemeral per `run_id`; never committed to git |
| Tier 2 (Structured Exact Facts) | Code, git, JSONL, stdlib SQLite | Exact query only (never vector search) | Source of truth; versioned or append-only |
| Tier 3 (Semantic Memory) | Local Markdown or JSON/SQLite notes | Targeted key/tag lookup | Provenance, confidence, `last_confirmed_at`, TTL, user inspect/delete |
| Tier 4 (Raw Artifacts) | `.work/handoffs/<run_id>/artifacts/` | Pointer + `sha256` lookup | Offloaded when `>2 KB`; excerpt `<=10 lines` |

## Tier 1 (Session State)

- Store active `TaskRequest`, `ReturnPacket`, `ReviewVerdict`, `EscalationPacket`, `.state.json` strike/budget counters, and approved plan artifacts under `.work/handoffs/<run_id>/`.
- Treat on-disk Tier 1 files as authoritative over chat recall after context compaction or session resume.
- Keep `.work/` out of tracked repository commits and public Markdown links.

## Tier 2 (Structured Exact Facts)

- Read exact facts directly from canonical stores: repository source files (`rg`, bounded line ranges), git metadata (`git status`, `git diff`, `git log`), local JSONL logs (`~/.local/state/ai-harness/benchmarks.jsonl`, `traces.jsonl`), and stdlib SQLite tables (`SELECT col1, col2 ... WHERE ... LIMIT`).
- Never use vector similarity search or fuzzy recall for file paths, symbols, commit SHAs, config keys, schema versions, or numeric metrics.

## Tier 3 (Semantic Memory)

- Store cross-session user preferences, recurring troubleshooting lessons, and architecture decisions in plain, user-readable local files.
- Require four metadata fields on every stored record:
  - `provenance`: source conversation ID, commit SHA, or file path where the fact originated.
  - `confidence`: explicit score (`0.0-1.0`) or tier (`high | medium | low`).
  - `last_confirmed_at`: ISO-8601 timestamp of the latest verification.
  - `ttl_days`: expiration window after which the entry must be re-confirmed or pruned.
- Extract and consolidate Tier 3 memories asynchronously at session end or explicit handoff rather than inside the active tool-call loop.
- Preserve user control: every record must be inspectable, editable, and deletable directly on disk. Never persist secrets, credentials, OAuth tokens, or raw personal data.

## Tier 4 (Raw Artifacts)

- Offload any payload exceeding `2 KB` (diffs, test logs, search dumps, transcripts) to `.work/handoffs/<run_id>/artifacts/<task_id>.<ext>`.
- Pass only the compact reference `{"path", "sha256", "line_count", "excerpt"}` (`excerpt <= 10 lines`) in envelopes and inter-agent messages.
- Verify `sha256` before trusting or re-reading an offloaded artifact across handoffs.
