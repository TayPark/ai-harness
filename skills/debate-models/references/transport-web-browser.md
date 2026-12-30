# Transport Reference: System Default Browser (`web-pair` / `hybrid-pair`)

For Web peers, follow browser setup, model selection, Quill-safe input, and polling from [ask-to-chatgpt](../../ask-to-chatgpt/SKILL.md) and [ask-to-gemini](../../ask-to-gemini/SKILL.md); do not duplicate.

Do not promise or infer lower cost, free usage, or quota outcomes from using web peers.

## Multi-Tab Debate Lifecycle

1. Confirm control of the system default browser as defined in the Browser section of those skills, then login state and target models (`highest reasoning` for ChatGPT; `Chat` mode + `Neon` + `High` for Gemini) before sending Round 1.
2. Keep one separate tab per peer for the run so Round 2/3 can reuse it or open a clean turn without cross-contaminating prompts.
3. Close each peer's tab independently at the end so one failed close never prevents closing the other. Leave the user's other tabs untouched.

## Bounded Recovery Rules

- Strict retry budget: At most **1 retry per round per model**, shared by all the cases below, on empty/partial extraction, transient UI error, or timeout (`<=90s` poll cap; abort after 2 stagnant poll windows).
- **Generic non-safety refusal** (e.g., transient `"I'm having a hard time..."` with no policy violation): Allow 1 neutral re-prompt preserving the exact packet and word cap (`<1,800` words).
- Substantive safety/policy refusal: Stop immediately; do not re-word to bypass refusal.
- No silent downgrade: If a peer remains unavailable after its single retry, halt with `BLOCKED_PARTIAL` and report observed evidence; never silently swap to a weaker model, local subagent, or same-family peer.
