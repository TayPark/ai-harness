# Binary Assessment Rubric 2.0.0

Exactly ten dimensions evaluated strictly as binary `PASS` or `FAIL` against explicit boundaries (`pass_boundary`, `fail_boundary`, `edge_cases`). No numeric scores or weighted averages. Evidence must come from source, not conventions.

- `clarity` (`BLOCKING`): Terminology, ambiguity, consistency, and precision.
- `completeness` (`BLOCKING`): Functional/nonfunctional scope, constraints, exclusions, and missing decisions.
- `decomposition` (`BLOCKING`): Responsibilities, cohesion, coupling, and dependency ordering.
- `interface_contracts` (`BLOCKING`): Schemas, validation, errors, invariants, state, and compatibility.
- `implementability` (`BLOCKING`): Feasibility, resources, environment, and actionable implementation.
- `testability` (`BLOCKING`): Objective acceptance, negative/boundary/integration tests, and fixtures.
- `reproducibility` (`BLOCKING`): Pinned environment, configuration, provenance, and variability.
- `reliability` (`ADVISORY` by default): Failures, retry, idempotency, timeout, recovery, and propagation.
- `observability` (`ADVISORY` by default): Structured diagnostics, correlation, provenance, and audit.
- `agent_executability` (`BLOCKING`): Ownership, handoffs, permissions, dependencies, and completion evidence.

Every dimension with `verdict: "FAIL"` must record non-empty `boundary_violations`. Every dimension with `verdict: "PASS"` must have empty `boundary_violations`.

Numbered alignment rule: Specification, plan, implementation, and verification items share matching numeric suffixes (`REQ-01` <-> `PLAN-01` <-> `IMPL-01` <-> `VER-01`, or legacy `R-01` <-> `AC-01` <-> `T-01` <-> `V-01`) so each slice is assessed independently without long-text drift.

Default mandatory gates: `all_blocking_dimensions` (`policy.blocking_dimensions` all `PASS`), `interface_contracts` `PASS`, `testability` `PASS`, `reproducibility` `PASS`, no unresolved critical blocker, and every explicitly required component has specified owner and acceptance criteria. Policy may customize `blocking_dimensions` (must always include `interface_contracts`, `testability`, and `reproducibility`). `scripts/validate_assessment.py` is the authoritative deterministic gate engine. `READY` iff all gates pass and source is usable. `BLOCKED` iff source unusable or unresolved `CRITICAL` external decision. Otherwise `NEEDS_REVISION`. Contradictions requiring unavailable resolution are critical external decisions.
