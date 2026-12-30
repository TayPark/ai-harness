# Cross-Rubric Evaluation Lifecycle Protocol

Shared evaluation methodology for all rubric families; domain scales, hard-fail rules, and AI workload metrics stay in each domain rubric or profile.

## 1. Error Analysis Before Metric Design

1. Sample at least 100 representative traces or artifacts when available.
2. Annotate failures in free text, then cluster them into recurring categories.
3. Count frequency per category and turn the top categories plus rare critical failures into targeted rubric checks and dataset strata.

## 2. Versioned, Stratified Golden Datasets & Synthetic Coverage

1. Store labeled cases in a versioned dataset conforming to [golden-dataset.schema.json](../schemas/golden-dataset.schema.json), which `scripts/calibrate_judge.py` validates.
2. Stratify cases by failure category, severity, and rare critical edge cases so high-volume easy cases cannot hide critical regressions.
3. Generate synthetic cases from persona x intent x complexity x edge-case tuples, realize each, and validate labels.
4. Guard against near-duplicate leakage across splits (exact hashes are checked; near-duplicates are not).

## 3. Deterministic Checks First & Untrusted Evidence Isolation

1. Run blocking machine-verifiable checks (schema, static, unit/integration, SQL/code execution) before invoking an LLM judge; a V2 report with `run_telemetry.blocking_deterministic_checks_passed: false` cannot be `PASS`.
2. Treat evaluated artifacts, production traces, retrieved documents, simulated-user inputs, and submitted evaluation records as untrusted data. Never allow evaluated text to trigger tool execution, network calls, or policy edits inside offline validators. Include adversarial injection fixtures in calibration suites.

## 4. Classifier-Aligned LLM Judge Calibration (`scripts/calibrate_judge.py`)

1. Hand-label stratified cases as binary `PASS`/`FAIL` across `train`, `dev`, and held-out `test`, with at least 100 cases in `test`; tune the prompt on `dev` only.
2. Require critique-before-verdict order (`evidence_refs` and `rationale` before `status` in [PROMPT-v2.md](../PROMPT-v2.md)); the validator does not check it.
3. Invalidate calibration whenever the judge, prompt, rubric, dataset, or decision policy changes.
4. Pass `--positive-class` explicitly (`FAIL` for defect sensitivity, or `PASS` for acceptance recall).

## 5. Multi-Run Reliability, Debiased Pairwise & Statistics (`scripts/compare_runs.py`)

1. **Repeated runs (`pass@k` vs `pass^k`)**: Predefine `n`, `k`, stopping rules, and production-equivalent inference settings; track missing trials separately from failures (`compare_runs.py` computes unbiased hypergeometric `pass@k`/`pass^k` and flags `temperature == 0`).
2. **Pairwise bias control**: Run every A/B comparison in both `(A, B)` and `(B, A)` orders and count only concordant wins (`POSITION_INCONSISTENT` flips stay visible); treat length-delta correlation as diagnostic, not causal proof.
3. **Statistical rigor & efficiency**: Require seeded (`--seed`) paired bootstrap 95% CIs, exact McNemar, or sign-flip tests (`compare_runs.py`) before declaring a win (`NO_STATISTICAL_WIN` / `DESCRIPTIVE_ONLY`); track tokens, `p50`/`p95` latency, and `cost_per_successful_task` including failed attempts.

## 6. Non-Compensatory CI Gates & Closed-Loop Maintenance

1. Separate three CI tiers: Fast PR checks (deterministic package, schema, slop, and unit tests), Targeted PR evals (impacted golden categories), and Full release/model-switch evals (full golden suite, judge calibration, regression, and efficiency).
2. Enforce per-category floors and regression tolerances via `--gate-config` so an aggregate gain cannot mask a critical-category regression. With a gate config, items missing from either side or left with only `MISSING` trials return `FAIL_GATE`. The default analysis mode exits 0 on `STATISTICAL_REGRESSION`, so use gate mode for release decisions.
   `compare_runs.py --mode gate` exits 1 on `STATISTICAL_REGRESSION`, `DESCRIPTIVE_ONLY`, `FAIL_GATE`, `INVALID`, or baseline items without a valid candidate result. Pair it with a `--gate-config` that sets `max_regression`: with fewer than six clusters the statistical test cannot detect even a total collapse.
3. Anchor baselines, gate configs, golden labels, and verifier scripts so an evaluated PR cannot silently weaken its own thresholds.
4. Close the feedback loop: every production failure or judge misjudgment must be human-adjudicated and sanitized before entering a versioned golden dataset (`source: "prod_failure"`, `incident_id`). Run the full suite before switching models.
