# Independent review

- If authorized genuine subagents exist, give each reviewer the same source and rubric, isolate initial conclusions until submission, and retain reviewer IDs, binary verdicts, `boundary_violations`, evidence, blockers, and gate positions.
- Flag verdict disagreements (`PASS` vs `FAIL`), unmatched critical blockers, material severity differences, contract-status disagreements, and gate disagreements. Reconcile against cited evidence and boundaries; never average. Each reviewer acts as an independent critic attempting to falsify readiness.
- With `independent_review: true`, use three reviewers with roles `A`, `B`, and `C`. `validate_assessment.py` requires exactly this coverage:

| Dimension | Primary | Secondary |
| --- | --- | --- |
| `clarity` | A | C |
| `completeness` | A | B |
| `decomposition` | A | C |
| `interface_contracts` | B | A |
| `implementability` | A | B |
| `testability` | B | C |
| `reproducibility` | B | C |
| `reliability` | B | A |
| `observability` | C | B |
| `agent_executability` | C | A |

- For repeated assessments, record model ID/config, rubric version, input hash, repeated verdicts, and material disagreements. With no repeat run, set `repeated_scores: []` and `observed_variance: null`. For stochastic multi-run reliability, report `pass^k` with `pass@k` via `skills/evaluate-with-rubric/scripts/compare_runs.py`.

## Critique-First, Pairwise Bias Control, and Statistical Discipline

- Critique before verdict: Record cited evidence, `evidence_gaps`, and concrete `boundary_violations` before selecting `PASS` or `FAIL`.
- Pairwise `COMPARE` debiasing: Run both `(prior, updated)` and `(updated, prior)` orders and count only concordant verdicts; mark order flips `POSITION_INCONSISTENT` and inspect verbosity bias when lengths diverge sharply.
- Statistical restraint: Single-document deltas are descriptive only. Across multi-case suites, require paired bootstrap 95% CIs and paired tests (`compare_runs.py`) before declaring an improvement.
