# Agent Instructions

Run the canonical gate before finishing. It enforces structure, naming, README catalog and `SKILLS` sync, MANIFEST sync, stdlib-only imports, links, anti-slop prose, and anti-gaming rules:

```sh
.venv/bin/python scripts/deploy-and-sync.py --verify-only
```

## Judgment Rules

These rules have no mechanical check:

- Admit a new skill only if its trigger does not overlap a skill in the README catalog and it beats strong public alternatives on completion quality, verification rigor, and token cost. Otherwise extend the existing skill.
- Link unmodified external skills through `harness/upstream-skills.lock.json`. Vendor a copy only to enforce repo-specific contracts or scripts, and record its upstream URL and license.
- Never commit credentials, `.env` files, or live session data.
- Keep `SKILL.md` to triggers, workflow, guardrails, and contracts. Put rubrics, schemas, and scripts in sibling folders.

## Release and Host Sync

To deploy, merge, rebase, squash, or sync `ai-harness` to `main` (e.g. "배포하고 sync해"), use `scripts/deploy-and-sync.py`, never manual merge or push. It runs as a dry-run by default. Add `--execute --delete-branch` only with explicit user consent, and `--allow-gate-edit` only for audited edits to protected gate files.
