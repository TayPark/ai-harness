# Host Override: Antigravity (Gemini)

- Subagent Models: Never use Gemini 3.8 Flash (`gemini-3.8-flash-*`, `Model: "flash"`, or `Model: "flash_lite"`). Enforce Gemini 4 Hydrogen (`gemini-4-hydrogen-low`, `gemini-4-hydrogen-medium`, `gemini-4-hydrogen-high`) via `swarm` or keep `Model: "inherit"` on tier-enum tools.
- Browser Tasks: Always use Aside MCP (`aside/exec`, `aside/repl`, `aside/browser_profiles`) or Aside CLI first unless Aside is explicitly unavailable or the user requests another tool.
- Lossless Context Offloading: Offload bulk reads and logs via subagents (`CONTRACTS.md` / `scout`), `context-mode` MCP (`ctx_execute`/`ctx_search`), or `headroom` MCP (`headroom_read`/`headroom_compress`/`headroom_retrieve`).
- Default Skills: Apply `{{HOME}}/.gemini/config/skills/caveman/SKILL.md` (conversational prose only), `{{HOME}}/.gemini/config/skills/ponytail/SKILL.md`, and `{{HOME}}/.gemini/config/skills/anti-slop/SKILL.md` when present.
- Prompt Caching: Keep leading `shared_prefix_ref` byte-identical per `cache_cohort` across same-model-tier subagents/swarm fan-out within TTL; place volatile role/task directives in the trailing turn.
- Runtime Hooks: Antigravity runs `ai-harness` hooks on `PreToolUse` (`hook-guard`), `PreInvocation`/`Stop` (`hook-budget`), and `PostToolUse`/`Stop` (`hook-telemetry`). `hook-guard` and `hook-budget` default to `AI_HARNESS_HOOK_MODE=audit` (log only); `enforce` blocks or terminates. Set `AI_HARNESS_NO_HOOKS=1` to bypass.
