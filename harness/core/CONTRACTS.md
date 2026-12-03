# Inter-Agent Communication Protocol and Contracts

## Transport Protocol (2-Layer File-Backed + IPC Pointer)

Cross-host multi-agent runs (Antigravity, Claude Code, Codex) use a **2-layer file-backed JSON protocol** rather than raw Unix/TCP sockets, so handoffs survive context compaction, work across heterogeneous sandboxes, and remain auditable for Human-in-the-Loop (HITL) review.

1. **Control Plane (Atomic JSON Envelope `<=4 KB`)**:
   - Format: Single UTF-8 JSON object with `"schema_version": "1.0"`, written atomically (`mktemp` + `os.replace`) to `.work/handoffs/<run_id>/<task_id>.<type>.json`.
   - Inline return: Wrap the exact JSON object in a typed fence (` ```json:ReturnPacket `, ` ```json:ReviewVerdict `, ` ```json:EscalationPacket `) with no surrounding prose that breaks extraction.
   - Host-native IPC (optional): When a host provides native messaging (Antigravity `send_message` / `swarm`, Claude Agent Teams, Orca), transmit only the compact pointer `{"task_id", "type", "status", "artifact_path", "sha256"}` while keeping the atomic JSON file as the immutable record.
2. **Data Plane (Offloaded Artifacts for `>2 KB` Payloads)**:
   - Never inline large diffs, test logs, or search dumps into JSON or chat.
   - Write large output to `.work/handoffs/<run_id>/artifacts/<task_id>.<ext>` and reference it via `{"path", "sha256", "line_count", "excerpt"}` where `excerpt` is at most 10 lines.

## Standard JSON Envelopes

Order envelope keys **answer-first, detail-last** for sequential readers (streaming parsers, orchestrator routers, and truncated contexts):

1. **Identity**: `schema_version`, `task_id`
2. **Decision / Status**: `status`, `verdict`, `failure_type`, `stop_reason`, `decision_needed`, `objective`, `summary`
3. **Details / Evidence**: `changed_files`, `evidence`, `critical_findings`, `root_cause_hypothesis`, `error_trace_excerpt`
4. **Data Plane Pointers & Telemetry**: `artifacts`, `shared_prefix_ref`, `cache_cohort`, `cache_key`, `cache_metrics`

Emitting decision fields first assumes verification or hidden reasoning completes before final JSON serialization (multi-turn tool loops or reasoning models). For single-shot non-reasoning calls, complete analysis in a separate step before serializing the envelope so the model does not commit to a verdict before inspecting evidence.

### `TaskRequest` (Orchestrator -> Worker)

```json
{
  "schema_version": "1.0",
  "task_id": "T-01",
  "role": "implementer | reviewer | scout",
  "risk_tier": "T1 | T2 | T3",
  "slice_id": "01",
  "stage_refs": ["REQ-01", "PLAN-01"],
  "base_sha": "git-commit-sha",
  "consent_ref": "user-request-or-approved-plan-id",
  "objective": "Single bounded objective",
  "acceptance_criteria": ["pass_boundary condition for REQ-01"],
  "write_scope": ["path/to/allowed_file.py"],
  "inputs": [],
  "constraints": [],
  "required_reading": [],
  "verification_commands": [],
  "budget": {"max_iterations": 12, "max_duration_s": 600, "max_tokens": 200000, "max_cost_usd": 2.0},
  "cache_cohort": "ro | rw | verify | none",
  "cache_key": "<run_id>-<cohort>",
  "shared_prefix_ref": {"path": ".work/handoffs/<run_id>/prefix.<cohort>.xml", "sha256": "<64-hex>"}
}
```

`budget` is optional. When present, `max_iterations`, `max_duration_s`, and `max_tokens` must be positive integers and `max_cost_usd` must be a positive number.

### `ReturnPacket` (Implementer / Scout -> Orchestrator)

```json
{
  "schema_version": "1.0",
  "task_id": "T-01",
  "role": "implementer",
  "slice_id": "01",
  "stage_refs": ["REQ-01", "PLAN-01", "IMPL-01"],
  "model_used": "model-identifier",
  "status": "complete | incomplete | blocked",
  "stop_reason": "completed | max_iterations | max_duration | max_tokens | max_cost | two_strike_halt | scope_violation | consent_required | env_blocked",
  "target_revision": "wip-commit-sha-or-git-write-tree-hash",
  "summary": "Concise factual summary",
  "changed_files": [],
  "evidence": ["command -> observed output"],
  "rollback_note": "Rollback or forward-recovery verification for stateful changes",
  "assumptions": [],
  "limitations": [],
  "open_questions": [],
  "artifacts": [],
  "cache_cohort": "ro | rw | verify | none",
  "cache_metrics": {"input_tokens": 0, "cached_read_tokens": 0, "cache_write_tokens": 0}
}
```

Optional fields: `run_id` (used by `validate-packet` to auto-locate `.work/handoffs/<run_id>/.state.json`) and `session_id` (implementer session identifier for `V5` independence checks).

### `ReviewVerdict` (Reviewer -> Orchestrator)

```json
{
  "schema_version": "1.0",
  "task_id": "T-01",
  "slice_id": "01",
  "target_revision": "frozen-commit-or-tree-hash",
  "reviewer_model": "model-identifier",
  "independent_verifier": true,
  "verdict": "PASS | FAIL | INCONCLUSIVE | BLOCKED",
  "alignment_slices": [
    {"slice_id": "01", "stage_refs": ["REQ-01", "PLAN-01", "IMPL-01", "VER-01"], "status": "PASS", "rationale": "Slice 01 aligned"}
  ],
  "critical_findings": [],
  "non_blocking_notes": [],
  "checks_run": [],
  "cache_cohort": "ro | rw | verify | none",
  "cache_metrics": {"input_tokens": 0, "cached_read_tokens": 0, "cache_write_tokens": 0}
}
```

Optional fields: `run_id` and `reviewer_session_id` (reviewer session identifier; when `--implementer-packet` is passed to `validate-packet`, `reviewer_session_id` must differ from `ReturnPacket.session_id`, and is required for `verdict: "PASS"` when `reviewer_model` equals `ReturnPacket.model_used`).

### `OperationClosurePacket` (Operator / Orchestrator -> Stage 4 Gate)

```json
{
  "schema_version": "1.0",
  "task_id": "T-01",
  "op_slice_id": "01",
  "status": "PASS | FAIL | PENDING_OBSERVATION",
  "stage_refs": ["REQ-01", "PLAN-01", "IMPL-01", "VER-01", "OP-01"],
  "observation_window_complete": true,
  "slo_met": true,
  "cost_within_ceiling": true,
  "incident_ids": [],
  "postmortem_closed": true
}
```

### SDD-to-Harness `stage_refs` 1:1 ID Crosswalk

Map SDD planning IDs 1:1 to harness `stage_refs` (while `harness.py validate-packet` strictly enforces `(REQ|PLAN|IMPL|VER|OP|SEC)-NN`):

- `R-NN` / `AC-NN` (SDD requirement & binary acceptance criteria) -> `REQ-NN`
- `T-NN` (SDD plan task & implementation slice) -> `PLAN-NN` / `IMPL-NN`
- `V-NN` (SDD verification check) -> `VER-NN`
- Post-deploy observation / handover slice -> `OP-NN`; security gate slice -> `SEC-NN`

### `EscalationPacket` (Worker -> Orchestrator)

```json
{
  "schema_version": "1.0",
  "task_id": "T-01",
  "failure_type": "logic_fail | scope_violation | interface_mismatch | consent_required | env_blocked",
  "stop_reason": "completed | max_iterations | max_duration | max_tokens | max_cost | two_strike_halt | scope_violation | consent_required | env_blocked",
  "decision_needed": "Concrete decision required from Orchestrator or HITL",
  "attempts_made": 2,
  "uncommitted_state": "preserved | stashed | reverted",
  "root_cause_hypothesis": "Observed root cause",
  "error_trace_excerpt": "Max 10 lines"
}
```

## 2-Strike Circuit Breaker

- Logic / Test Failure (`logic_fail`): Counts toward strikes.
  - Strike 1: Allow at most 1 corrective retry strictly inside `write_scope` with a root-cause change in strategy.
  - Strike 2: Stop immediately, record `uncommitted_state` (`preserved` or `stashed`), and emit `EscalationPacket`. Never reset the counter by spawning a replacement worker.
- External / Consent Blocker (`env_blocked`, `consent_required`): Does not consume a strike. Stop immediately and return `status: "blocked"` or `EscalationPacket` for HITL resolution.
- Scope / Interface Violation (`scope_violation`, `interface_mismatch`): Halt immediately and escalate; do not auto-retry.

## Prompt Cache Prefix Contract

Multi-agent runs share KV prefixes only when tokens match byte-for-byte from token index `0`. Assemble worker prompts in 4 ordered layers:

1. **Layer 1 (Cohort Tool Schema)**: Fixed, deterministically sorted tool definitions per `cache_cohort`.
2. **Layer 2 (Common Immutable System)**: Shared rules and output schemas without timestamps, retry counters, or agent IDs.
3. **Layer 3 (Append-Only `shared_prefix_ref`)**: Frozen `<documents>` snapshot of repository maps and approved specifications. Append approved artifacts only; re-freeze as a new version rather than mutating in place.
4. **Layer 4 (Late-Bound Role and Task, after Cache Breakpoint)**: `<role_instructions>` block, stage objective, and volatile diffs or logs.

- **Single-Turn Exclusion**: Set `cache_cohort: "none"` for single-turn calls so cache-write premiums do not exceed uncached cost.
- **Telemetry Integrity**: Omit `cache_metrics` unless populated from observed host or API usage. Never estimate or fabricate token counts. Normalize `cache_metrics.input_tokens` to **total prompt input tokens (`uncached + cached_read + cache_write`)**. On Anthropic Messages API, sum `usage.input_tokens + usage.cache_read_input_tokens + usage.cache_creation_input_tokens`.

### Direct API / Custom Runner Mapping

Reference only when a custom runner invokes provider APIs directly (CLI hosts manage these fields internally):

| Provider | Prefix Breakpoint / Affinity | Observed Telemetry Normalization |
| --- | --- | --- |
| **Anthropic** | `cache_control: {"type": "ephemeral"}` at Layer 3 end | `input_tokens = uncached + cache_read_input_tokens + cache_creation_input_tokens` |
| **OpenAI** | Deterministic `prompt_cache_key` (`<run_id>-<cohort>`) | `input_tokens = usage.prompt_tokens`, `cached_read_tokens = cached_tokens` |
| **Gemini** | Explicit `cachedContent` per cohort or implicit prefix | `input_tokens = prompt_token_count`, `cached_read_tokens = cached_content_token_count` |

## Mechanical Validation and Runtime Hook Enforcement

- Freeze deterministic Layer 3 snapshots with `python3 harness/scripts/harness.py freeze-prefix --output <path> --input <f1> [<f2> ...]`.
- Validate every emitted JSON envelope, tier key ordering (Identity -> Decision/Status -> Details/Evidence -> Data Plane Pointers & Telemetry), optional `budget` bounds, optional `stop_reason` enum, `OperationClosurePacket` Stage 4 closure rules, and artifact hash with `python3 harness/scripts/harness.py validate-packet <file>`. Pass `--implementer-packet <return.json>` when validating a `ReviewVerdict` to cross-check `target_revision` and block same-session/same-model self-certification (`V5`).
- Verify worker `write_scope` compliance before review or integration with `python3 harness/scripts/harness.py check-scope <task_request.json> --repo <dir>`.
- Track stateful strikes and budget consumption in `.work/handoffs/<run_id>/.state.json` via `python3 harness/scripts/harness.py update-state` (written by the orchestrator). `validate-packet <file> [--state-file <path>]` reads `--state-file`, or that default path under the current directory when the packet `run_id` has a state file, and fails with `stop_reason=two_strike_halt` (`consecutive_failures >= 2`) or the matching budget `stop_reason` (iterations, duration, tokens, cost against `TaskRequest.budget`).
- Enforce runtime boundaries on Antigravity via `harness.py` hook subcommands:
  - `hook-guard` (`PreToolUse`): evaluates secret-path access and banned `gemini-3.8-flash`, `flash`, and `flash_lite` model values (`deny`) plus destructive filesystem/git, DB DDL/DML, and infra mutations (`force_ask`). Oversized or malformed stdin fails closed (`force_ask` with an audit trace). `hook-guard` and `hook-budget` share one `AI_HARNESS_HOOK_MODE` parser: default `audit`, invalid values fall back to `audit` with a stderr warning. In `audit` the guard logs redacted would-be `deny`/`force_ask` events to `~/.local/state/ai-harness/traces.jsonl` and returns `allow`, and the budget hook only logs); set `AI_HARNESS_HOOK_MODE=enforce` to activate blocking and termination, or `AI_HARNESS_NO_HOOKS=1` to bypass.
  - `hook-budget` (`PreInvocation` / `Stop`): returns `{"terminationBehavior": "terminate"}` when `invocationNum > max_iterations`, and on `Stop` records `executionNum` and `terminationReason` per conversation (latest 500, `flock`-guarded) in `~/.local/state/ai-harness/budget-state.json`, which is separate from the per-run `.state.json`.
  - `hook-telemetry` (`PostToolUse` / `Stop`): appends redacted tool-call and termination records to `~/.local/state/ai-harness/traces.jsonl`.
