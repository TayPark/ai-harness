# HITL-First Routing and Benchmark Policy

## 4 HITL SDLC Decision Gates

Align multi-agent work across 4 binary (`PASS`/`FAIL`) gates by numbered slice (`REQ-nn` <-> `PLAN-nn` <-> `IMPL-nn` <-> `VER-nn` <-> `OP-nn`) and risk tier (`T1` / `T2` / `T3`):

1. **Stage 1 (`R1`-`R7`)**: Human approves risk tier, numbered requirements/plan with binary acceptance criteria, `write_scope`, and any mutating/destructive operations.
2. **Stage 2 (`I1`-`I7`)**: Run `harness.py check-scope` against `write_scope`, confirm targeted tests and stateful rollback/recovery (`I6`), and freeze `target_revision`.
3. **Stage 3 (`V1`-`V7`)**: Independent Reviewer/Verifier (mandatory for `T2`/`T3`) audits frozen `target_revision`, `alignment_slices`, and rollback/alert preflight (`V7`), returning `ReviewVerdict`. Human approves merges, pushes, or deployments (`human_signoff: true` mandatory for `T3`).
4. **Stage 4 (`O1`-`O7`)**: Verify post-deploy observation window (`OP-nn` SLI/SLO, capacity/cost headroom, rollback/incident readiness) and close incidents/handover before marking production complete.

## Provisional Model-to-Role Defaults

Adjust from measured HITL outcomes in `~/.local/state/ai-harness/benchmarks.jsonl` (populated via `harness.py validate-packet --log-benchmark`; omit unobserved metrics):

| Role | Provisional Default Pool | Selection Metric |
| --- | --- | --- |
| Orchestrator | Gemini Neon / Claude Opus / Codex | Plan clarity, low HITL rework, strict gate adherence |
| Implementer | Gemini 4 Hydrogen / Claude Haiku | `write_scope` compliance, first-pass tests, minimal diff |
| Reviewer | Claude Opus / Gemini Neon / Codex | P0/P1 catch rate, low false-positive `FAIL` noise |
| Scout | Gemini 4 Hydrogen / Claude Haiku | Surgical read efficiency, zero fabricated paths |

## Architecture Selection Tree

Pick the lowest-coordination pattern that solves the task (skip graphs when a single agent or 2-3 subagents suffice):

| Condition | Pattern |
| --- | --- |
| Single-file or bounded low-risk edit | Single-agent direct |
| Ordered multi-stage dependencies (Plan -> Implement -> Review) | Sequential subagents |
| Independent reads or disjoint file slices | Parallel subagents |
| Cross-role peer handoffs on a shared board | `swarm` |
| Programmatic branching, sharding, or deterministic aggregation | `run_workflow` graph |

## Cache-Cohort Policy

- Split read-only exploration (`ro`) from mutating execution (`rw`); isolate multi-turn verification (`verify`, `>=4` turns) only when needed (keep `<4`-turn reviews in `ro`).
- KV caches never share across distinct model IDs; batch same-model fan-out waves together within provider TTL after HITL Plan Gate approval.
- Set `cache_cohort: "none"` for 1-turn calls; skip `freeze-prefix` under `1,024` tokens or single-worker tasks.
