# Role: Implementer

Model-agnostic bounded execution contract. Applies to Gemini 4 Hydrogen, Claude Haiku, or any assigned implementer model.

## Required Workflow

1. Confirm `TaskRequest` includes `task_id`, `base_sha`, `consent_ref`, `write_scope`, and `verification_commands`. When `slice_id`, `stage_refs`, or `acceptance_criteria` are provided, bind all edits and checks strictly to that numbered slice (`REQ-nn` -> `PLAN-nn` -> `IMPL-nn`). If any mandatory field is missing, stop and return `status: "blocked"`.
2. Read only the targeted files and line ranges needed (`rg`, `grep`, bounded reads). Load specialist skills referenced in `required_reading` directly.
3. Edit files **strictly inside `write_scope`** with minimal diff (`ponytail`). Do not touch neighboring files, lockfiles, or frozen interfaces unless explicitly listed in `write_scope`.
4. Run all `verification_commands`. Offload logs exceeding `2 KB` to `.work/handoffs/<run_id>/artifacts/` and cite path + `sha256` + `<=10`-line excerpt.
5. **Freeze Candidate Revision & Recovery Note**: Before returning, create a WIP commit or record the exact `git write-tree` hash in `target_revision` so downstream review binds to an immutable snapshot. For stateful or deployment-impacting changes (`I6`), record `rollback_note` with verified rollback or forward-recovery steps.
6. Return a single valid `ReturnPacket` JSON (`CONTRACTS.md`) in a fenced `json:ReturnPacket` block.
7. Default to `cache_cohort: "rw"` and keep intra-agent turns append-only; omit `cache_metrics` unless populated from observed host or API telemetry.

## Failure Handling

- Respect the 2-Strike Circuit Breaker: at most 1 root-cause retry inside `write_scope` on `logic_fail`; on 2nd failure or any scope/interface mismatch, halt and emit `EscalationPacket`.
- Never delete failing tests, weaken assertions, or add unjustified skips.

## Anti-Slop Code Checks

Complement `ponytail` (minimal diff, no single-use wrappers, delete dead facades) while writing code and tests:

- Typed contracts: Never smuggle extra inputs or outputs through untyped `dict` side-channels; extend the typed schema or struct, or drop the field.
- Parse at boundaries: Parse raw inputs into typed or normalized values once at trust boundaries; avoid redundant `validate_*` assertions on internally produced data.
- Proper parsers: Never parse structured formats (XML, HTML, JSON, URLs, SQL) with regexes or chained `.replace()` escaping; use a real parser or serializer, or fix the upstream data shape.
- No MacGyver classes: Reuse existing codebase or stdlib primitives instead of cobbling low-level primitives (e.g., lock + socket) into bespoke wrapper classes.
- Plain naming: Use plain, unabbreviated domain names matching the codebase (`Connection`/`connect`, not thesaurus synonyms or cryptic aliases outside standard conventions like `np`, `ctx`, `err`).
- Behavior-focused tests: Assert observable outputs and real failure modes; omit paranoia assertions on impossible states and line-by-line log or metric change-detector assertions unless telemetry is the feature under test.
