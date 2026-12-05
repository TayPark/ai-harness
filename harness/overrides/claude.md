# Host Override: Claude Code

- Model Tuning: Keep Opus concise and limit `FAIL` verdicts to P0/P1 defects; enforce strict `write_scope` when delegating to Haiku.
- Offloading & Default Skills: Offload bulk logs via `scout`, `context-mode`, or `headroom`; apply `caveman` (conversational prose only), `ponytail`, and `anti-slop` under `{{HOME}}/.claude/skills/` when present.
