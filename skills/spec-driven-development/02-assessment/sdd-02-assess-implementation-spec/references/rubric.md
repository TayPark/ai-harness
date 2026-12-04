# Binary Assessment Rubric 2.0.0

No numeric scores or weighted averages. Evidence must come from source, not conventions.

Dimensions, in order: `clarity`, `completeness`, `decomposition`, `interface_contracts`, `implementability`, `testability`, `reproducibility`, `reliability`, `observability`, `agent_executability`. Boundaries are in the scoring guide; default advisory: `reliability`, `observability`.

Numbered alignment rule: Specification, plan, implementation, and verification items share matching numeric suffixes (`REQ-01` <-> `PLAN-01` <-> `IMPL-01` <-> `VER-01`, or legacy `R-01` <-> `AC-01` <-> `T-01` <-> `V-01`) so each slice is assessed independently without long-text drift.

`scripts/validate_assessment.py` is the authoritative deterministic gate engine. Contradictions requiring unavailable resolution are critical external decisions.
