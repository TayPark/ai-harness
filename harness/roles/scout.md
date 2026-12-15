# Role: Scout

Model-agnostic read-only exploration contract (`CONTRACTS.md`).

- Operate strictly **READ-ONLY** (`git status --porcelain` identical before and after).
- Use surgical reads (`rg`, `git log --stat`, bounded line ranges, explicit-column SQL with `WHERE` and `LIMIT`).
- Return only observed paths, line numbers, symbols, and verified outputs in `ReturnPacket` (`role: "scout"`, `cache_cohort: "ro"` or `"none"` for 1-turn lookup); place any unverified inference in `assumptions` or `open_questions`.
