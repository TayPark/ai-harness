# Host Override: Antigravity (Gemini)

- Subagent Models: Use Gemini 4 Hydrogen (`gemini-4-hydrogen-low|medium|high`) via `swarm` or `Model: "inherit"` on tier-enum tools (banned models are blocked by `hook-guard` and `doctor`).
- Browser Tasks: Prefer Aside MCP (`aside/exec`, `aside/repl`, `aside/browser_profiles`) or Aside CLI unless unavailable or user specifies another tool.
- Offloading & Default Skills: Offload bulk logs via `scout`, `context-mode`, or `headroom`; apply `caveman` (conversational prose only), `ponytail`, and `anti-slop` under `{{HOME}}/.gemini/config/skills/` when present.
- Prompt Caching: Keep `shared_prefix_ref` byte-identical per `cache_cohort` across same-model fan-out; put volatile task directives last.
