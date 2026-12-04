---
name: ask-to-chatgpt
description: Submit a user-provided question to Web ChatGPT (chatgpt.com) through Aside CLI using the highest available reasoning setting and return the full response. Use when querying ChatGPT directly via Aside Web to conserve local CLI/API tokens.
---

# Ask to ChatGPT (Aside Web)

## Activation Guardrails

- Do NOT use when: you need a multi-round cross-model debate (use `debate-models`), a privacy-filtered rubric evaluation with local JSON validation (use `evaluate-with-rubric`), or a Web Gemini query (use `ask-to-gemini`).
- Required before running: confirm Aside CLI and an authenticated `chatgpt.com` session are available. If login is requested or controls are missing, report the blocker and stop without substituting another model or handling credentials.

## Input

- Send the user question verbatim, preserving line breaks and requested output format.
- Include only files or material the user explicitly specifies for this request. Exclude unrelated conversation or account data.

## Procedure

1. Check `aside repl --help`, `aside guide repl`, and `aside skills list`. Read a matching built-in Aside skill if available.
2. Start a persistent `aside repl` session and open a new tab at `https://chatgpt.com/` (`globalThis.chatgptPage = await openTab("https://chatgpt.com/")`). Keep polling calls bounded to `<=90` seconds (Aside REPL enforces a 120-second per-call timeout). Always run `closeTab(globalThis.chatgptPage)` inside `try ... catch` on success, stall, or failure.
3. Take a fresh `snapshot(chatgptPage, { interactive: true })`. Confirm the account is signed in and the tab shows a new chat (start one if needed).
4. Select the highest reasoning model and effort in Chat mode (check the effort menu separately); confirm via fresh snapshot. If unselectable, close the tab, report, and stop before sending.
5. Clear any draft in the composer. Insert the prompt without submitting it using a multiline-safe method (`page.keyboard.insertText(question)`). Attach only user-specified files and verify each upload completes. Confirm the composer contains the intended prompt and Send is enabled.
6. Click Send once using a fresh snapshot. Confirm the submitted message and active generation in the same chat. If acceptance is uncertain, inspect the current chat before any retry; never blindly duplicate a submission.
7. Poll in `<=90s` calls until the final assistant turn is stable; read it fully (scoped slices if clipped, keep Markdown, code, links).
8. Return the full response; state only the model and effort observed in the UI; report fallbacks or incomplete retrieval.
