# Verification map

Run `python -m pytest -q` from the skill directory (or `--collect-only` to list all test modules).

- `test_validator.py`: schema validity, required fields, malformed JSON, CLI exit codes, calibration reports, and deterministic replay.
- `test_scoring.py`: binary dimension verdicts (`PASS`/`FAIL`), `boundary_violations`, `summary_counts`, and mandatory policy dimensions.
- `test_acceptance_gates.py`: mandatory gates, forged `READY` rejection, `BLOCKED` sources, and prompt-injection fixtures.
- `test_traceability.py`: missing/dangling/duplicate IDs, false quotes, absent source handling, hashes, and reviewer/capability claims.
- `test_requirement_preservation.py`: requirement preservation classifications across refinement rounds.
- `test_approval_record.py`, `test_requirement_map_schema.py`, `test_workflow_contracts.py`: approval binding, R->AC->T->V matrix parsing, and workflow/gate state contracts.

Limits: fixtures are authored examples; deterministic validation checks structural/contract validity and isolation, not universal LLM extraction accuracy or empirical prompt-injection immunity.
