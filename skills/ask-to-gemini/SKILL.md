---
name: ask-to-gemini
description: Submit a user-provided question to Web Gemini (gemini.google.com) through the system default browser using the Neon model at High thinking level and return the full response. Use when querying Web Gemini directly to conserve local CLI/API tokens.
---

# Ask to Gemini (Web, Neon High)

## Activation Guardrails

- Do NOT use when: you need a multi-round debate (`debate-models`), a rubric evaluation (`evaluate-with-rubric`), or a Web ChatGPT query (`ask-to-chatgpt`).
- Required before running: confirm control of the system default browser (see Browser), an authenticated Google/Gemini session, and live `Neon` + `High` controls. Handle a login request as described in Browser. If any other prerequisite is missing, close opened tabs, report the failure, and stop without substituting another model or handling credentials.

## Input

- Send the user question verbatim, preserving line breaks and requested output format.
- Include only files the user specifies; exclude unrelated conversation or account data.

## Browser

Local and cloud sessions both use the user's system default browser, where the user is already signed in.

- Identify the default browser on the user's machine from its OS setting (for example `xdg-settings get default-web-browser` on Linux). In a cloud session the container's own setting is irrelevant; ask the user if it cannot be determined.
- Drive it with the connected browser tool that controls that browser, such as Claude in Chrome (`mcp__claude-in-chrome__*`) when the default is Chrome. If only its `enable__*` tool is listed, call that first. Read the tool's own instructions before the first action.
- Do not switch to another browser, a separate automation profile, or a headless browser in the container without the user's approval; those lack the user's signed-in session.
- If no connected tool can control the default browser, report the browser and the missing tool, then stop.
- If Google login is needed, keep the tab open, ask the user to sign in, and continue after they confirm. Never enter credentials.

## Procedure

1. Confirm the browser tool is connected and list the tabs it can use.
2. Open a new tab at `https://gemini.google.com/` and keep its handle. Do not reuse or modify unrelated tabs. Close only this tab on completion, stall, or failure.
3. Wait for hydration and take a fresh interactive snapshot of the page. Confirm login before continuing.
4. Start a new chat (`새 채팅` / `New chat`) before configuring the model (a new chat resets it). Use Chat mode (`채팅` / `Chat`), not Tasks, unless the user requested Tasks.
5. In the mode/model selector (`모드 선택 도구` / `Neon` / `사고 수준` / `높음`), select `Neon` and `High` (`높음`):
   - Check the thinking level even when `Neon` is already selected.
   - Skip the click if the item is already `aria-checked="true"`; clicking it fails with `Checkbox click did not change checked state`.
   - If either is missing or unselectable, close the tab, report, and stop.
6. Confirm both `Neon` and `High` (`Neon 높음` / `Neon High` or checked menu states) in a fresh snapshot.
7. Prepare prompt and optional user-specified attachments (Quill editor safety):
   - Never call raw `fill()` on Gemini's editor. If persisted draft text exists, focus the editor, select all (`Meta+A` on macOS / `Control+A` elsewhere), press `Backspace`, and verify empty.
   - Attach only user-specified files, wait for upload completion, and verify each filename is ready. If upload fails, close the tab and stop.
   - Insert the exact prompt with a text-insertion action that keeps line breaks and never sends Enter, which would submit early.
8. Verify prompt, attachments, `Neon` + `High`, and enabled Send button (`메시지 보내기` / `Send`) in a fresh snapshot. Record baseline `model-response` count, click Send once, and confirm generation started (`대답 생성 중지` / `Stop generating`).
9. Poll in bounded `<=90s` windows until generation completes and output stabilizes:
   - If the tab resets to the empty `/app` landing page, report a reset. Accept completion only after a new assistant turn appears, the Stop control disappears, and the turn text is non-empty and unchanged across two consecutive polls.
   - If two consecutive `<=90s` poll windows show no progress, capture partial text and UI state, close the tab, and report the stall.
   - Extract strictly from the active assistant turn (`model-response` / `message-content` or copy control), never full-page `document.body.innerText` (which leaks sidebar history). Slice long replies if clipped, then close the tab.
10. Return the full response; state only the observed model and thinking-level label.
