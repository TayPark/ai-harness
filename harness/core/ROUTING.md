# HITL-First Routing and Benchmark Policy

## Human-in-the-Loop (HITL) SDLC Decision Gates

Multi-agent execution centers on 4 explicit binary (`PASS`/`FAIL`) SDLC gates aligned by numbered slices (`REQ-nn` <-> `PLAN-nn` <-> `IMPL-nn` <-> `VER-nn` <-> `OP-nn`) and risk tier (`T1 Low`, `T2 Standard`, `T3 High`):

1. **Stage 1: Requirement & Plan Consent Gate (`R1`-`R7`)**: Human approves risk tier, numbered requirements (`REQ-nn` <-> `PLAN-nn`) with binary acceptance criteria, `write_scope` boundaries, and any state-mutating or destructive operations.
2. **Stage 2: Implementation Checkpoint Gate (`I1`-`I7`)**: Orchestrator runs `harness.py check-scope` (`git diff --name-only <base_sha>`) against `write_scope`, confirms targeted tests and stateful rollback/recovery checks (`I6`) pass, and freezes `target_revision`.
3. **Stage 3: Independent Verification & Release Preflight Gate (`V1`-`V7`)**: A separate Reviewer/Verifier (mandatory independence for `T2`/`T3`) inspects the frozen revision read-only, checks numbered `alignment_slices` (`REQ-nn` <-> `PLAN-nn` <-> `IMPL-nn` <-> `VER-nn`), verifies rollback/alert preflight (`V7`), and returns `ReviewVerdict`. Human explicitly approves remote pushes, merges, deployments, or external mutations (`human_signoff: true` mandatory for `T3`).
4. **Stage 4: Operation Observation & Handover Gate (`O1`-`O7`)**: For deployed changes, verify post-deploy observation window (`OP-nn` SLI/SLO, capacity/cost headroom, rollback/incident readiness) and close corrective actions/handover before marking production complete.

## Empirical Model-to-Role Selection

Treat model-to-role assignments as provisional defaults and adjust them using measured HITL performance rather than speculation.

| Role | Provisional Default Pool | Selection Metric |
| --- | --- | --- |
| Orchestrator | Gemini Neon / Claude Opus / Codex | Plan clarity, low HITL rework turns, strict gate adherence |
| Implementer | Gemini 4 Hydrogen / Claude Haiku | `write_scope` compliance, first-pass test rate, minimal diff |
| Reviewer | Claude Opus / Gemini Neon / Codex | P0/P1 defect catch rate, low false-positive `FAIL` noise |
| Scout | Gemini 4 Hydrogen / Claude Haiku | Surgical read efficiency, zero fabricated paths |

- **Model Floor**: Never downgrade subagents to Gemini 3.8 Flash.

## Architecture Selection Tree

Choose the lowest-coordination execution pattern that solves the task:

| Condition | Pattern | When to Use |
| --- | --- | --- |
| Single-file or bounded low-risk edit | Single-agent direct | Task completes in one context without independent verification or parallel reads. |
| Ordered multi-stage dependencies | Sequential subagents | Stage N output defines the contract or `write_scope` for stage N+1 (for example Plan -> Implement -> Review). |
| Independent reads or disjoint file slices | Parallel subagents | Read-only scouts or disjoint file edits run concurrently and merge into one coordinator. |
| Cross-role peer handoffs on a shared board | `swarm` | Named roles coordinate peer-to-peer with exclusive `write_scope` boundaries and live handoffs. |
| Deterministic fan-out or scripted stage pipeline | `run_workflow` graph | Orchestration logic is programmatic (many homogeneous shards, repeatable pipelines, or deterministic aggregation). |

- **When to skip graphs**: Skip `run_workflow` and multi-agent graphs when a single agent or 2-3 direct subagent calls finish the task. Graphs add state, schema, and debugging overhead that pays off only when programmatic branching, sharding, or aggregation is required.

## Cache-Cohort Partitioning and Routing Policy

- Default 2-Pool Split: Group read-only exploration/planning (`ro`: Planner, Architect, Scout) separately from mutating execution (`rw`: Implementers) to prevent tool bloat and attention dilution.
- Optional 3-Pool Split: Isolate `verify` (`>=4` multi-turn Verifier or Reviewer needing test-run isolation without file-write tools) into a third cohort. Keep short `<4`-turn reviews in `ro`.
- Same-Model Boundary: KV caches never share across distinct model IDs. Prefix sharing inside `ro` or `rw` applies to **same-model fan-out waves** (for example, parallel `scout` workers on Hydrogen/Haiku, or multi-turn Planner and Assessor on Opus/Neon).
- Single-Turn Exclusion: Assign `cache_cohort: "none"` for 1-turn single-shot calls (avoids `1.25x` cache-write overhead when reuse is zero). Skip `freeze-prefix` for small or single-worker tasks under `1,024` tokens.
- TTL-Aware Scheduling: Freeze `shared_prefix_ref` *after* HITL Plan Gate approval and dispatch same-cohort fan-out waves together within provider TTL.

## Local Benchmark Log Schema

Record empirical multi-agent observations outside the repository at `~/.local/state/ai-harness/benchmarks.jsonl` (one JSON object per line):

```json
{
  "ts": "2026-11-27T14:30:00+09:00",
  "run_id": "run-20261127-01",
  "trace_id": "conv-abc123",
  "role": "orchestrator | implementer | reviewer | scout",
  "model": "model-identifier",
  "host": "antigravity | claude | codex",
  "task_type": "plan | implement | review | explore",
  "prompt_sha256": "<64-hex>",
  "tool_schema_sha256": "<64-hex>",
  "stop_reason": "completed | max_iterations | max_duration | max_tokens | max_cost | two_strike_halt | scope_violation | consent_required | env_blocked",
  "hitl_turns": 1,
  "schema_valid": true,
  "scope_violations": 0,
  "defects_caught": 2,
  "verdict_agreed": true,
  "latency_s": 18.4,
  "cache_cohort": "ro | rw | verify | none",
  "input_tokens": 45000,
  "output_tokens": 1800,
  "cached_read_tokens": 40500,
  "cache_write_tokens": 4500,
  "cache_hit_rate": 0.9,
  "cost_usd": 0.084
}
```

Use `python3 harness/scripts/harness.py validate-packet <file> --log-benchmark --home ~` to validate packets and append benchmark records automatically rather than relying on manual self-reporting. Omit optional trace, token, or cost fields when unobserved instead of fabricating values. Redacted tool-call traces are appended separately to `~/.local/state/ai-harness/traces.jsonl` by `hook-telemetry`.
