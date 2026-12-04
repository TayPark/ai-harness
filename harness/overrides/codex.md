# Host Override: Codex

- Patch-First Discipline: Prefer `apply_patch` and verify `git diff --name-only` against `write_scope` before integrating worker patches.
- Offloading & Default Skills: Offload bulk logs via `scout`, `context-mode`, or `headroom`; apply `caveman` (conversational prose only), `ponytail`, and `anti-slop` under `{{HOME}}/.codex/skills/` when present.
- Prompt Caching: Keep `shared_prefix_ref` and tool order byte-identical per `cache_cohort`; batch same-model fan-out within TTL.
