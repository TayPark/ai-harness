# Transport Reference: Aside Web (`web-pair` / `hybrid-pair`)

Use this reference when at least one peer in `debate-models` runs on Web ChatGPT or Web Gemini via Aside CLI. Follow the canonical browser setup, model-selection, Quill-safe input, and bounded polling procedures in [ask-to-chatgpt](../../ask-to-chatgpt/SKILL.md) and [ask-to-gemini](../../ask-to-gemini/SKILL.md) rather than duplicating them here.

Do not promise or infer lower cost, free usage, or quota outcomes from using Aside Web.

## Multi-Tab Debate Lifecycle

1. Verify Aside CLI (`aside --help`), login state, and target models (`highest reasoning` for ChatGPT; `Chat` mode + `Neon` + `High` for Gemini) before sending Round 1.
2. Keep one persistent `aside repl` session per run with separate page handles (`globalThis.chatgptPage`, `globalThis.geminiPage`) so Round 2/3 can reuse tabs or open clean turns without cross-contaminating prompts.
3. Wrap cleanup in independent `try { ... } catch {}` blocks per tab (`closeTab(globalThis.chatgptPage)`, `closeTab(globalThis.geminiPage)`) so one closed tab never prevents closing the other.

## Bounded Recovery Rules

- Strict retry budget: At most **1 retry per round per model** on empty/partial extraction, transient UI error, or timeout (`<=90s` poll cap; abort after 2 stagnant poll windows).
- **Generic non-safety refusal** (e.g., transient `"I'm having a hard time..."` with no policy violation): Allow 1 neutral re-prompt preserving the exact packet and word cap (`<1,800` words).
- Substantive safety/policy refusal: Stop immediately; do not re-word to bypass refusal.
- No silent downgrade: If a peer remains unavailable after its single retry, halt with `BLOCKED_PARTIAL` and report observed evidence; never silently swap to a weaker model, local subagent, or same-family peer.
