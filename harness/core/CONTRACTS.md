# Inter-Agent Communication Protocol and Contracts

Canonical schemas, key-tier ordering, artifact SHA-256 verification, `write_scope` enforcement, 2-strike/budget state checks, and runtime hooks live in `harness/scripts/harness.py` (`PACKET_SPECS`, `PACKET_KEY_TIERS`, `validate-packet`, `check-scope`, `freeze-prefix`, `update-state`, `hook-guard`, `hook-budget`, `hook-telemetry`).

## 2-Layer File-Backed Transport

1. **Control Plane (`<=4 KB`)**: Write single UTF-8 JSON (`"schema_version": "1.0"`) atomically to `.work/handoffs/<run_id>/<task_id>.<type>.json`; wrap inline returns in typed fences (` ```json:ReturnPacket `, ` ```json:ReviewVerdict `, ` ```json:EscalationPacket `). Over host-native IPC (`send_message` / `swarm`), send only the compact pointer `{"task_id", "type", "status", "artifact_path", "sha256"}`.
2. **Data Plane (`>2 KB`)**: Offload diffs, logs, and dumps to `.work/handoffs/<run_id>/artifacts/<task_id>.<ext>` and cite `{"path", "sha256", "line_count", "excerpt"}` (`excerpt <= 10 lines`).

## Key Ordering & Single-Shot Reasoning

Order envelope keys answer-first (Tier 1 Identity -> Tier 2 Decision/Status -> Tier 3 Details/Evidence -> Tier 4 Data Plane Pointers & Telemetry; validated by `validate-packet`). For single-shot non-reasoning calls, finish analysis before serializing the envelope so the model does not commit to a verdict before inspecting evidence.

## SDD-to-Harness `stage_refs` Crosswalk

Map SDD planning IDs 1:1 to harness `stage_refs` (`(REQ|PLAN|IMPL|VER|OP|SEC)-NN`):
- `R-NN` / `AC-NN` -> `REQ-NN`
- `T-NN` -> `PLAN-NN` / `IMPL-NN`
- `V-NN` -> `VER-NN`
- Post-deploy observation / handover -> `OP-NN`; security gate -> `SEC-NN`

## 2-Strike Circuit Breaker

- `logic_fail`: Strike 1 allows at most 1 root-cause retry inside `write_scope`; Strike 2 halts immediately, preserves/stashes uncommitted state, and emits `EscalationPacket` (never reset strikes by spawning a replacement worker).
- `env_blocked` / `consent_required`: Does not consume a strike; halt immediately for HITL resolution.
- `scope_violation` / `interface_mismatch`: Halt immediately and escalate without retry.

## Prompt Cache Prefix Contract

Share KV prefixes across same-model fan-out by keeping Layers 1-3 byte-identical from token 0:
1. **Layer 1**: Fixed cohort tool definitions.
2. **Layer 2**: Common immutable system instructions (no timestamps, retry counts, or agent IDs).
3. **Layer 3**: Frozen append-only `shared_prefix_ref` via `harness.py freeze-prefix` (re-freeze as new version instead of mutating in place).
4. **Layer 4**: Late-bound role instructions, task objective, and volatile diffs/logs after the cache breakpoint.

Set `cache_cohort: "none"` for 1-turn calls. Never fabricate `cache_metrics`; normalize `input_tokens` to total prompt input (`uncached + cached_read + cache_write`). Direct API mapping (custom runners only):
- Anthropic: `cache_control: {"type": "ephemeral"}` at Layer 3 end; `input_tokens = uncached + cache_read_input_tokens + cache_creation_input_tokens`.
- OpenAI: deterministic `prompt_cache_key` (`<run_id>-<cohort>`); `input_tokens = usage.prompt_tokens`, `cached_read_tokens = cached_tokens`.
- Gemini: explicit `cachedContent` or implicit prefix; `input_tokens = prompt_token_count`, `cached_read_tokens = cached_content_token_count`.

## CLI Enforcement Quick Reference

- `harness.py freeze-prefix --output <path> --input <f1> [...]`
- `harness.py validate-packet <file> [--implementer-packet <return.json>] [--state-file <path>]`
- `harness.py check-scope <task_request.json> --repo <dir>`
- `harness.py update-state --run-id <id> [--strike|--reset-strikes]`
