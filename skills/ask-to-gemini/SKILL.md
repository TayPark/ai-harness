---
name: ask-to-gemini
description: Submit a user-provided question to Web Gemini (gemini.google.com) through Aside CLI using the Neon model at High thinking level and return the full response. Use when querying Web Gemini directly via Aside Web to conserve local CLI/API tokens.
---

# Ask to Gemini (Aside Web, Neon High)

## Activation Guardrails

- Do NOT use when: you need a multi-round debate (`debate-models`), a rubric evaluation (`evaluate-with-rubric`), or a Web ChatGPT query (`ask-to-chatgpt`).
- Required before running: confirm Aside CLI, an authenticated Google/Gemini session, and live `Neon` + `High` controls are available. If any prerequisite is missing, close opened tabs, report the failure, and stop without substituting another model or handling credentials.

## Input

- Send the user question verbatim, preserving line breaks and requested output format.
- Include only files the user specifies; exclude unrelated conversation or account data.

## Procedure

1. Read current Aside REPL instructions with `aside repl --help`, `aside guide repl`, and `aside skills list`. Read `aside skills show google-accounts` if account discovery or selection is needed.
2. Start a persistent `aside repl` session and keep the opened tab handle in REPL state (`globalThis.geminiPage = await openTab("https://gemini.google.com/")`). Keep polling calls bounded to `<=90` seconds (Aside REPL enforces a 120-second per-call timeout). Do not reuse or modify unrelated tabs. Always run `await closeTab(globalThis.geminiPage)` inside `try ... catch` on completion, stall, or failure.
3. Wait for hydration and read `snapshot(geminiPage, { interactive: true })`. Confirm login; if login is requested, close the tab and stop.
4. Start a new chat (`새 채팅` / `New chat`) before configuring the model (a new chat resets it). Use Chat mode (`채팅` / `Chat`), not Tasks, unless the user requested Tasks.
5. In the mode/model selector (`모드 선택 도구` / `Neon` / `사고 수준` / `높음`), select `Neon` and `High` (`높음`):
   - Check the thinking level even when `Neon` is already selected.
   - Skip the click if the item is already `aria-checked="true"`; clicking it fails with `Checkbox click did not change checked state`.
   - If either is missing or unselectable, close the tab, report, and stop.
6. Confirm both `Neon` and `High` (`Neon 높음` / `Neon High` or checked menu states) in a fresh snapshot.
7. Prepare prompt and optional user-specified attachments (Quill editor safety):
   - Never call raw `fill()` on Gemini's editor. If persisted draft text exists, focus the editor, select all (`Meta+A` on macOS / `Control+A` elsewhere), press `Backspace`, and verify empty.
   - Attach only user-specified files, wait for upload completion, and verify each filename is ready. If upload fails, close the tab and stop.
   - Insert the exact prompt via `geminiPage.keyboard.insertText(question)`.
8. Verify prompt, attachments, `Neon` + `High`, and enabled Send button (`메시지 보내기` / `Send`) in a fresh snapshot. Record baseline `model-response` count, click Send once, and confirm generation started (`대답 생성 중지` / `Stop generating`).
9. Poll in `<=90s` REPL calls (loop deadline 85s, sleep <=3s between snapshots) until generation completes and output stabilizes:
   - If the tab resets to the empty `/app` landing page, report a reset. Accept completion only after a new assistant turn appears, the Stop control disappears, and the turn text is non-empty and unchanged across two consecutive polls.
   - If two consecutive `<=90s` poll windows show no progress, capture partial text and UI state, close the tab, and report the stall.
   - Extract strictly from the active assistant turn (`model-response` / `message-content` or copy control), never full-page `document.body.innerText` (which leaks sidebar history). Slice long replies if clipped, then close `globalThis.geminiPage`.
10. Return the full response; state only the observed model and thinking-level label.
