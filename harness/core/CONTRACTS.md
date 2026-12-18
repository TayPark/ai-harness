# Inter-Agent Communication Protocol and Contracts

Canonical schemas, key-tier ordering, artifact SHA-256 verification, `write_scope` enforcement, 2-strike/budget state checks, and runtime hooks live in `harness/scripts/harness.py` (`PACKET_SPECS`, `PACKET_KEY_TIERS`, `validate-packet`, `check-scope`, `update-state`, `hook-guard`, `hook-budget`, `hook-telemetry`).

Antigravity registers sync, guard, and budget hooks. Claude registers sync and guard. Codex registers sync. Set `AI_HARNESS_TELEMETRY=1` during sync to register telemetry on Antigravity and Claude.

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
