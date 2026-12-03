# Agent Instructions

Follow all admission gates, repository conventions, catalog synchronization rules, and verification commands in [CONTRIBUTING.md](CONTRIBUTING.md) before modifying any file in this repository.

## Repository Map

- [CONTRIBUTING.md](CONTRIBUTING.md): Admission gates, naming and metadata rules, catalog sync list, and required verification commands.
- [README.md](README.md): Public skill catalog, installation commands, selection boundaries, and rename history.
- `harness/`: Cross-host instruction templates (`core/`), host overrides (`overrides/`), on-demand role specs (`roles/`), upstream skill lockfile (`upstream-skills.lock.json`), and sync/validation/hook CLI (`scripts/harness.py`).
- `skills/`: Packaged standalone skills (`anti-slop`, `ask-to-chatgpt`, `ask-to-gemini`, `debate-models`, `evaluate-with-rubric`, `interview-for-requirements`, `root-cause-analysis`, `sdlc-stage-rubrics`) and staged workflows under `skills/spec-driven-development/`. Upstream skills are linked from `harness/upstream-skills.lock.json`.
- `scripts/`: Repository-level validators (`validate_public_package.py`), CI quality/trajectory gates, and the fail-closed release helper (`deploy-and-sync.py`).
- `tests/`: Unit and contract tests for `harness/`, `scripts/`, and packaged rubrics.

## Verification Quick Reference

Run from the repository root (prefer `.venv/bin/python` when present):

- Package and hygiene gate: `python scripts/validate_public_package.py`
- Prose gate on changed Markdown: `python3 skills/anti-slop/scripts/check_slop.py --strict --file <path>`
- Test suites: `python -m pytest -q tests` and skill test paths listed in [CONTRIBUTING.md](CONTRIBUTING.md)
- Anti-gaming gate: `python3 scripts/check_test_gaming.py --base origin/main`
- Golden trajectories: `python3 scripts/eval_trajectory.py --fixture tests/fixtures/harness_golden_trajectories.json`
- Diff whitespace check: `git diff HEAD --check`

## Release and Host Sync Trigger

When the user asks to deploy, publish, merge, rebase, squash, or sync `ai-harness` changes to `main` (for example, "배포하고 sync해"), use `scripts/deploy-and-sync.py` instead of manual git merge/push commands:

- Dry-run (default; runs all verification gates without mutating `main`): `.venv/bin/python scripts/deploy-and-sync.py --strategy rebase`
- Execute with explicit user consent: `.venv/bin/python scripts/deploy-and-sync.py --strategy rebase --execute --delete-branch` (or `--strategy squash --message "<msg>" --execute --delete-branch`; pass `--allow-gate-edit` only when an audited edit touched a protected gate file).
