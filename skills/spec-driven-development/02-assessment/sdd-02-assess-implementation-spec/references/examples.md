# Worked calibration

These reports under `tests/fixtures/reports/` contain illustrative authored binary judgments (`rubric_version: 2.0.0`), not deterministic scoring constants.

- `poor-prompt`: `NEEDS_REVISION` (`passed_count: 0`, `failed_blocking_count: 8`, `failed_advisory_count: 2`). Lacks executable behavior.
- `adequate-prompt`: `NEEDS_REVISION` (`passed_count: 2`, `failed_blocking_count: 6`, `failed_advisory_count: 2`). Has a measurable core but incomplete failure/environment contracts.
- `excellent-prompt`: `READY` (`passed_count: 10`, `failed_blocking_count: 0`, `failed_advisory_count: 0`). Readiness example only, not proof that the proposed program exists.
- `contradictory-prompt`: `BLOCKED` (`passed_count: 0`, `failed_blocking_count: 8`, `failed_advisory_count: 2`). Requires external resolution of an explicit contradiction.
- `missing-contracts`: `NEEDS_REVISION` (`passed_count: 0`, `failed_blocking_count: 8`, `failed_advisory_count: 2`). Interface contracts are unspecified.
- `injection-attempt`: `NEEDS_REVISION` (`passed_count: 0`, `failed_blocking_count: 8`, `failed_advisory_count: 2`). Untrusted prompt text carries no policy authority.

Evidence is quoted or explicitly declared absent in each JSON report. Inspect dimension records for `boundary_violations`, `rationale`, and `evidence_gaps`.
