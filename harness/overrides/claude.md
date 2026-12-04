# Host Override: Claude Code

- Subagent Granularity: Delegate at most 1 bounded step per subagent with only its input paths, output contract, and verification command.
- Model Tuning: Keep Opus concise and limit `FAIL` verdicts to P0/P1 defects; enforce strict `write_scope` when delegating to Haiku.
- Offloading & Default Skills: Offload bulk logs via `scout`, `context-mode`, or `headroom`; apply `caveman` (conversational prose only), `ponytail`, and `anti-slop` under `{{HOME}}/.claude/skills/` when present.
- Prompt Caching: Keep `shared_prefix_ref` and tool order byte-identical per `cache_cohort`; put task directives at the tail and skip freezing 1-turn tasks.
