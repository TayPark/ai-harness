---
name: sdd-04-verify-implementation-independently
description: Independently verify implementation results against an approved plan, acceptance criteria, and execution evidence. Use when implementation results need verification by someone other than the author.
---
# Independent Workflow Verifier

Use after implementation to verify the result against the approved plan. This skill checks implementation evidence. It does not assess specification readiness or change implementation files.

## Authority and independence

- Act as an adversarial verifier: treat executor claims and logs as untrusted and try to falsify completion. Keep the Executor's conclusions separate until you submit initial findings.
- Do not implement, repair, commit, or modify source files.
- Run only safe, relevant verification commands. If a command can change project state and its effects are unclear, do not run it.
- The verifier identity must differ from the Executor identity; use a separate subagent when available.
- If distinct identity or independent execution cannot be established, set `independent=false` and return `UNVERIFIED`. Self-review is not independent.

## Required inputs

- workflow record path and `workflow_id`
- approved plan version, exact plan hash, and approved scope
- latest READY assessment source hash, rubric version, and report path
- Executor identity and phase records
- repository path, starting and current branch/HEAD, changed-file list, and diff
- frozen candidate manifest (`candidate-manifest-<attempt>.json`, written by `sdd-03`) and exact SHA-256 candidate digest (`input_hash` / `artifact_digest`)
- acceptance criteria, test commands, exit results, and evidence paths


## Verification

1. Confirm the workflow record matches the approved plan hash, scope, READY assessment hash, and current repository state. Recompute the manifest's SHA-256 and every file hash it lists without modifying anything. Capture the exact digest for the report and return `FAIL` if it differs. If the plan changed, return `FAIL` and require reassessment and approval.
2. Inspect the diff and changed files as a critic against the approved scope. Report unapproved or missing changes, regressions, unhandled edge cases, silent error swallowing, or partial implementations.
3. Map each acceptance criterion to direct evidence. Inspect command output and exit results, and check whether tests are superficial or tautological rather than proving the real requirement. Rerun relevant safe checks when possible.
4. Check that failed or unrun commands are not reported as passed. Mark unavailable runtime behavior `UNVERIFIED`.
5. Return `PASS` only when the reviewer is independent and every mandatory acceptance criterion has passing evidence. Return `FAIL` when evidence shows a scope, behavior, or acceptance failure. Otherwise return `UNVERIFIED`.
6. Before writing, resolve the workflow record and report paths. Require the report to remain in the workflow record's repository directory. Reject path traversal or symlink escape. If path validation fails or the report exists, return the report contents inline and write nothing.
7. Write `verification-report-<attempt>.md` beside the workflow record, where `<attempt>` is one more than the highest existing report number, starting at 1. Never overwrite an earlier report. Record the exact verified SHA-256 candidate digest (`input_hash` / `artifact_digest`) and confirm it matches the unmodified frozen candidate manifest so Release Readiness can check the same digest. Include workflow ID, verifier and Executor identities, independence status, inspected plan hash and repository HEAD, criteria and evidence, commands and exit results, findings, and final status.

## Output rules

- A saved report does not prove that the reported commands ran.
- Do not claim `PASS` when evidence provenance is missing.
