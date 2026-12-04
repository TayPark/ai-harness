# Phase interfaces

DAG: `A -> B`; `A -> C`; `B,C -> D`; `C,D -> E`; `D,E -> F`; `F -> I` (optional `F -> G -> H -> I`; `H` re-runs `A-F` on revised text).

Logical types follow `schemas/normalized-requirements.schema.json`, `schemas/assessment.schema.json`, and `scripts/preservation.py`. Shared contract across all phases A-I:
- Precondition: all named inputs present and validated; source evidence stays isolated as untrusted data.
- Postcondition: output complete, IDs stable, and all references resolvable.
- Failure: stop dependent phases and report explicit phase error; no fabricated output or silent retry.

| Phase | Responsibility | Inputs | Outputs | Consumers |
| --- | --- | --- | --- | --- |
| **A** | Extract scope, requirements, deliverables, acceptance, decisions (`R-001..`) | source text/metadata, policy | `NormalizedRequirements` | B, C |
| **B** | Independently evaluate 10 binary dimensions (`PASS`/`FAIL`) with evidence and `boundary_violations` | source, `NormalizedRequirements`, rubric | `DimensionAssessments` | D |
| **C** | Inspect schema compatibility, dependency graph, errors, and state | `NormalizedRequirements` | `ComponentInventory`, `IntegrationGaps` | D, E |
| **D** | Classify impact and remediation (`F-001..`) | `DimensionAssessments`, `ComponentInventory`, `IntegrationGaps` | `Findings`, `CriticalBlockers` | E, F |
| **E** | Run deterministic binary gate engine | dimensions, findings, components, policy | `GateResults`, status | F, I |
| **F** | Prioritize remediation by criticality, impact, blocking deps, verification impact, effort | findings, failed gates, dependencies | `Recommendations` | G, I |
| **G** | Revise spec preserving requirements; never invent decisions | source, findings, normalization, policy | revised source, preservation mapping, unresolved decisions | H |
| **H** | Re-run A-F without inheriting prior conclusions | revised source, same rubric/policy | new assessment, deltas, remaining findings | I |
| **I** | Validate and emit final artifacts | assessment, revision metadata | `assessment.json`, `assessment.md`, validation results | user |

ID & severity rules: `R-001`, `C-001`, `F-001`, `G-001` follow source order (retain `R` identity across revisions); sort unordered references lexically; dimensions follow rubric order. Severities: `CRITICAL` (prevents safe implementation/verification), `HIGH` (major assumptions/integration risk), `MEDIUM` (quality/reliability/maintenance), `LOW` (minor precision).

Failure policy: invalid source blocks; missing evidence becomes a gap; failed normalization stops evaluation; schema/consistency errors block publication; missing optional tools continue with stated reduced capability; failed preservation blocks revision adoption; unavailable indispensable decision returns `BLOCKED`. Do not auto-retry external calls.

## Project scope compatibility

Set `approved_scope` to the exact authorized scope (matching `approval_record`); legacy records without `approved_scope` retain `SDD_V02_IMPLEMENTATION_RELEASE`. Any scope change invalidates prior approval. `worktree_id` identifies the target worktree.
