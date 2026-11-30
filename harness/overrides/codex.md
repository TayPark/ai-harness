# Host Override: Codex

- Patch-First Discipline: Prefer `apply_patch` for edits and verify `git diff --name-only` against `write_scope` before applying or integrating worker patches.
- Lossless Context Offloading: Offload bulk reads and logs via subagents (`CONTRACTS.md` / `scout`), `context-mode` MCP (`ctx_execute`/`ctx_search`), or `headroom` MCP (`headroom_read`/`headroom_compress`/`headroom_retrieve`).
- Default Skills: Apply `{{HOME}}/.codex/skills/caveman/SKILL.md` (conversational prose only), `{{HOME}}/.codex/skills/ponytail/SKILL.md`, and `{{HOME}}/.codex/skills/anti-slop/SKILL.md` when present.
- Prompt Caching: Keep leading `shared_prefix_ref` and tool order byte-identical per `cache_cohort`; place role/task directives at the tail and batch same-model fan-out within TTL.
