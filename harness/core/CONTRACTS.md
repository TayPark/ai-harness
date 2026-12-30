# Inter-Agent Communication Protocol and Contracts

Canonical schemas, key-tier ordering, artifact SHA-256 verification, `write_scope` enforcement, 2-strike/budget state checks, and runtime hooks live in `{{REPO_DIR}}/harness/scripts/harness.py` (`PACKET_SPECS`, `PACKET_KEY_TIERS`, `validate-packet`, `check-scope`, `update-state`, `hook-guard`, `hook-budget`, `hook-telemetry`).

Antigravity registers sync, guard, and budget hooks. Claude registers sync and guard. Codex registers sync. Set `AI_HARNESS_TELEMETRY=1` during sync to register telemetry on Antigravity and Claude.

## 2-Layer File-Backed Transport

1. **Control Plane (`<=4 KB`)**: Write single UTF-8 JSON (`"schema_version": "1.0"`) atomically to `.work/handoffs/<run_id>/<task_id>.<type>.json`; wrap inline returns in typed fences (` ```json:ReturnPacket `, ` ```json:ReviewVerdict `, ` ```json:EscalationPacket `). Over host-native IPC (`send_message` / `swarm`), send only the compact pointer `{"task_id", "type", "status", "artifact_path", "sha256"}`.
2. **Data Plane (`>2 KB`)**: Offload diffs, logs, and dumps to `.work/handoffs/<run_id>/artifacts/<task_id>.<ext>` and cite `{"path", "sha256", "line_count", "excerpt"}` (`excerpt <= 10 lines`).

Keep `.work/` out of Git (add it to `.git/info/exclude` when the project does not ignore it) and run `check-scope` with `--target-revision`, so handoff files never count as changed files.

## Required Fields

`validate-packet` rejects a packet that lacks any of these fields:

| Packet | Required fields |
| --- | --- |
| `TaskRequest` | `schema_version`, `task_id`, `role`, `base_sha`, `consent_ref`, `objective`, `write_scope`, `verification_commands` |
| `ReturnPacket` | `schema_version`, `task_id`, `role`, `model_used`, `status`, `target_revision`, `summary`, `changed_files`, `evidence` |
| `ReviewVerdict` | `schema_version`, `task_id`, `target_revision`, `reviewer_model`, `verdict`, `critical_findings`, `non_blocking_notes`, `checks_run`; T2/T3 also need `independent_verifier: true` |
| `EscalationPacket` | `schema_version`, `task_id`, `failure_type`, `decision_needed`, `attempts_made`, `uncommitted_state`, `root_cause_hypothesis`, `error_trace_excerpt` |
| `OperationClosurePacket` | `schema_version`, `task_id`, `op_slice_id`, `stage_refs`, `observation_window_complete`, `slo_met`, `cost_within_ceiling`, `incident_ids`, `status` |

The Orchestrator sets `run_id` in every packet so that `validate-packet` can find the run state.

## Key Ordering

Order envelope keys answer-first (Tier 1 Identity -> Tier 2 Decision/Status -> Tier 3 Details/Evidence -> Tier 4 Data Plane Pointers & Telemetry; validated by `validate-packet`).

## SDD-to-Harness `stage_refs` Crosswalk

Map SDD planning IDs 1:1 to harness `stage_refs` (`(REQ|PLAN|IMPL|VER|OP|SEC)-NN`):
- `R-NN` -> `REQ-NN`; put the matching `AC-NN` entries in `acceptance_criteria`
- `T-NN` -> `PLAN-NN` / `IMPL-NN`
- `V-NN` -> `VER-NN`
- Post-deploy observation / handover -> `OP-NN`; security gate -> `SEC-NN`

## 2-Strike Circuit Breaker

- `logic_fail`: Strike 1 allows at most 1 root-cause retry inside `write_scope`; Strike 2 halts immediately, preserves/stashes uncommitted state, and emits `EscalationPacket` (never reset strikes by spawning a replacement worker). The Orchestrator records each strike with `harness.py update-state --run-id <run_id> --strike` and resets it only after a verified pass.
- `env_blocked` / `consent_required`: Does not consume a strike; halt immediately for HITL resolution.
- `scope_violation` / `interface_mismatch`: Halt immediately and escalate without retry.
