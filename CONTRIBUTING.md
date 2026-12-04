# Contribution and Maintenance Rules

Read [README.md](README.md) before adding or modifying skills. Structural, naming, frontmatter trigger, catalog-sync, stdlib-only import, anti-slop, and anti-gaming checks run via `.venv/bin/python scripts/deploy-and-sync.py --verify-only`.

## Skill and Code Admission Gates

Every proposed skill or code change must pass all three judgment gates before implementation:

1. **Distinct scope**: Reject any skill whose trigger or responsibility overlaps an existing skill in [README.md](README.md); refine the existing skill instead.
2. **Parity or superiority**: Benchmark against strong public web alternatives for completion quality, verification rigor, determinism, and token efficiency; reject weaker duplicates or generic prompt wrappers.
3. **Upstream URL linking over vendoring**: Link unmodified external skills via `harness/upstream-skills.lock.json` and [README.md](README.md) rather than copying them. Vendor locally only when enforcing repo-specific contracts, deterministic scripts, or offline invariants, with upstream URL and license recorded.

## Non-Enforceable Authoring Rules

- Do not keep deprecated skill directory names as compatibility aliases; record renames in [README.md](README.md) and update references in the same change.
- Keep `SKILL.md` focused on triggers, workflow, guardrails, and contracts; place detailed rubrics, schemas, and scripts in `references/`, `rubrics/`, `schemas/`, `scripts/`, and `tests/`.
- Keep prose compliant with [skills/anti-slop/SKILL.md](skills/anti-slop/SKILL.md) and diffs minimal per upstream [ponytail](https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail/SKILL.md).
- When adding, renaming, or removing a skill, update [README.md](README.md), [scripts/validate_public_package.py](scripts/validate_public_package.py) (`SKILLS`), and `sdd-02` `MANIFEST.txt` (if changed).
- Never commit credentials, `.env` files, or live session data.
