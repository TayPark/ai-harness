# HITL-First Routing and Benchmark Policy

## 4 HITL SDLC Decision Gates

Align multi-agent work across 4 binary (`PASS`/`FAIL`) gates by numbered slice (`REQ-nn` <-> `PLAN-nn` <-> `IMPL-nn` <-> `VER-nn` <-> `OP-nn`) and risk tier (`T1` / `T2` / `T3`):

- `T1` (low): internal or dev-only, easily reversible, no security, PII, billing, or production impact.
- `T2` (standard): user-facing or shared change that a standard rollback reverses.
- `T3` (high): irreversible migration, auth or security boundary, regulated data, payments, high-blast-radius infrastructure, or autonomous external actions.

The `sdlc-stage-rubrics` skill holds the full tier rules and the stage IDs below.

1. **Stage 1 (`R1`-`R7`)**: Human approves risk tier, numbered requirements/plan with binary acceptance criteria, `write_scope`, and any mutating/destructive operations.
2. **Stage 2 (`I1`-`I7`)**: Run `harness.py check-scope` against `write_scope`, confirm targeted tests and stateful rollback/recovery (`I6`), and freeze `target_revision`.
3. **Stage 3 (`V1`-`V7`)**: Independent Reviewer/Verifier (mandatory for `T2`/`T3`) audits frozen `target_revision`, `alignment_slices`, and rollback/alert preflight (`V7`), returning `ReviewVerdict`. Human approves merges, pushes, or deployments (`human_signoff: true` mandatory for `T3`).
4. **Stage 4 (`O1`-`O7`)**: Verify post-deploy observation window (`OP-nn` SLI/SLO, capacity/cost headroom, rollback/incident readiness) and close incidents/handover before marking production complete.

## Role & Delegation Policy

Use `doctor --check-runtime` to inspect each host's hook configuration. Check a trace from each host before claiming that the same hooks ran across hosts.

Start with the current model; delegate only when the host supports it and the task benefits. Delegation and topology choices belong to the Orchestrator only (Implementers and Reviewers must not re-route or re-plan received `TaskRequest`s).

- Honor explicit model choices and host restrictions; report unavailable required models instead of silently substituting.
- Parallelize only when both `write_scope` and semantic/interface dependencies are independent; serialize shared edits and run post-merge integration verification.
- For `T2`/`T3`, pass the frozen `target_revision` and original evidence (not just the Implementer summary) to an independent Reviewer in a separate context; leave verification blocked if unavailable.
- Compare measured outcomes in `{{HOME}}/.local/state/ai-harness/benchmarks.jsonl` when available (rework, test results, review errors); omit unmeasured metrics.

## Architecture Selection Tree

| Condition | Pattern |
| --- | --- |
| Single-file or bounded `T1` edit | Single-agent direct |
| Read-only codebase/log exploration | Isolated `scout` (read-only) |
| Ordered multi-stage `T2`/`T3` work (Plan -> Implement -> Independent Verify) | Sequential role handoff (`TaskRequest` -> `ReturnPacket` -> `ReviewVerdict`) |
| Independent reads or disjoint, dependency-free file slices | Parallel subagents |
| Cross-role peer handoffs on a shared board | `swarm` |
| Programmatic branching, sharding, or deterministic aggregation | `run_workflow` graph |

## Tool-Scope Isolation

- Isolate read-only exploration and review agents from write-capable execution agents.
