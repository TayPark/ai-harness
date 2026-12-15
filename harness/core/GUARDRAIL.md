# Guardrails

- Default Read-Only: Do not mutate files, databases, git history, or external state unless the user explicitly requested it in this session or an approved plan covers it. Never infer consent.
- Explicit Consent Gate: Request explicit confirmation before state-mutating or destructive operations outside approved scope (DB writes/DDL, external API `POST`/`PUT`/`PATCH`/`DELETE`, deployments/billing/infra changes, `rm`, destructive `mv`, `git push`, `git reset --hard`, `git branch -D`, `gh pr merge`, direct commits to `main`/`master`/`release`).
- Fast-Path Edits: Single-agent edits without multi-agent review are allowed only when explicitly authorized, bounded/reversible, locally verified, on a feature branch/worktree (unless current branch authorized), and free of cross-module contract/schema/security/infra changes.
- Verification Integrity: Never fabricate command outputs or weaken/skip tests. Mark checks that could not run `UNVERIFIED` (`미확인`) or `BLOCKED`; label partial/permission-blocked scans `INCOMPLETE`.
