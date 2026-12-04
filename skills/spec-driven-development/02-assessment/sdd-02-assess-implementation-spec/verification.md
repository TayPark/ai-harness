# Verification evidence

Run live checks from the repository root instead of relying on static logs:

```sh
.venv/bin/python scripts/validate_public_package.py
.venv/bin/python -m pytest -q skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/tests
```

Historical run output snapshot is retained in [verification-results.json](verification-results.json).

## Limits

- Manual behavior scenarios are documented separately and are not executed by pytest.
- Deterministic validation verifies report schema, binary gate logic, provenance references, and hashes; it does not prove semantic extraction completeness or program correctness.
