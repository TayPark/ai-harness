# Agent Instructions

Before modifying this repository, check [CONTRIBUTING.md](CONTRIBUTING.md) for the three skill admission gates. Structural, naming, catalog-sync, stdlib-only, anti-slop, and anti-gaming rules are enforced mechanically by CI.

## Verification

Run the single canonical gate runner from the repository root:

```sh
.venv/bin/python scripts/deploy-and-sync.py --verify-only
```

## Release and Host Sync

When the user asks to deploy, merge, rebase, squash, or sync `ai-harness` changes to `main` (e.g. "배포하고 sync해"), use `scripts/deploy-and-sync.py` instead of manual git merge/push commands:

- Dry-run (default): `.venv/bin/python scripts/deploy-and-sync.py --strategy rebase`
- Execute (explicit user consent only): `.venv/bin/python scripts/deploy-and-sync.py --strategy rebase --execute --delete-branch` (or `--strategy squash --message "<msg>" --execute --delete-branch`; pass `--allow-gate-edit` only for audited edits to protected gate files).
