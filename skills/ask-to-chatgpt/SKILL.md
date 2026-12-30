---
name: ask-to-chatgpt
description: Submit a user-provided question to Web ChatGPT (chatgpt.com) through the system default browser using the highest available reasoning setting and return the full response. Use when querying Web ChatGPT directly to conserve local CLI/API tokens.
---

# Ask to ChatGPT (Web)

## Activation Guardrails

- Do NOT use when: you need a multi-round cross-model debate (use `debate-models`), a privacy-filtered rubric evaluation with local JSON validation (use `evaluate-with-rubric`), or a Web Gemini query (use `ask-to-gemini`).
- Required before running: confirm control of the system default browser (see Browser) and an authenticated `chatgpt.com` session. Handle a login request as described in Browser. If controls are missing, report the blocker and stop without substituting another model or handling credentials.

## Input

- Send the user question verbatim, preserving line breaks and requested output format.
- Include only files or material the user explicitly specifies for this request. Exclude unrelated conversation or account data.

## Browser

Local and cloud sessions both use the user's system default browser, where the user is already signed in.

- Identify the default browser on the user's machine from its OS setting (for example `xdg-settings get default-web-browser` on Linux). In a cloud session the container's own setting is irrelevant; ask the user if it cannot be determined.
- Drive it with the connected browser tool that controls that browser, such as Claude in Chrome (`mcp__claude-in-chrome__*`) when the default is Chrome. If only its `enable__*` tool is listed, call that first. Read the tool's own instructions before the first action.
- Do not switch to another browser, a separate automation profile, or a headless browser in the container without the user's approval; those lack the user's signed-in session.
- If no connected tool can control the default browser, report the browser and the missing tool, then stop.
- If ChatGPT login is needed, keep the tab open, ask the user to sign in, and continue after they confirm. Never enter credentials.

## Procedure

1. Confirm the browser tool is connected and list the tabs it can use.
2. Open a new tab at `https://chatgpt.com/` and keep its handle. Do not reuse or modify unrelated tabs. Close only this tab on success, stall, or failure.
3. Take a fresh interactive snapshot of the page. Confirm the account is signed in and the tab shows a new chat (start one if needed).
4. Select the highest reasoning model and effort in Chat mode (check the effort menu separately); confirm via fresh snapshot. If unselectable, close the tab, report, and stop before sending.
5. Clear any draft in the composer. Insert the prompt without submitting it with a text-insertion action that keeps line breaks and never sends Enter. Attach only user-specified files and verify each upload completes. Confirm the composer contains the intended prompt and Send is enabled.
6. Click Send once using a fresh snapshot. Confirm the submitted message and active generation in the same chat. If acceptance is uncertain, inspect the current chat before any retry; never blindly duplicate a submission.
7. Poll in bounded `<=90s` windows until the final assistant turn is stable; read it fully (scoped slices if clipped, keep Markdown, code, links). If two consecutive polls show no progress, treat it as a stall: capture the partial text, close the tab, and report it as incomplete.
8. Return the full response; state only the model and effort observed in the UI; report fallbacks or incomplete retrieval, then close the tab.
