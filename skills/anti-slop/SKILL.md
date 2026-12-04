---
name: anti-slop
description: Anti-slop writing standard, supplied-document cleanup workflow, and deterministic bilingual (English & Korean) checker. Use when drafting or self-reviewing prose, or when removing observable AI slop from a user-supplied document while preserving facts, voice, and required format.
---

# Anti-Slop Prose Standard and Cleanup (English & Korean)

Produce concise, high-signal prose in English and Korean when drafting, and remove only observable AI slop when editing a user-supplied document.

Read [references/banned-patterns.md](references/banned-patterns.md) for bilingual pattern tables and replacement recipes. Verify drafts and check candidates with `python3 scripts/check_slop.py --strict`.

## Activation Guardrails

- Use when: drafting English or Korean prose (`draft` mode) or removing observable AI slop from a user-supplied document (`postprocess` mode).
- Do NOT use when: you need factual rewriting, technical code review, or rubric scoring of code/architecture (use `evaluate-with-rubric` or `sdd-*`).
- Required before running: declare `draft` vs `postprocess` mode explicitly. In `postprocess` mode, edit only observable slop and never save a cover letter to disk.

## Mode Selection

| Mode | Use when | Primary goal |
| --- | --- | --- |
| `draft` | Writing or self-reviewing your own response, doc, or article | Prevent S1/S2 tells before delivery and pass `check_slop.py --strict`. |
| `postprocess` | Cleaning a user-supplied document (or resume, portfolio, cover letter) | Remove observable slop with minimal edits while preserving voice, facts, and format. |

## Core Guardrails (Both Modes)

1. Preserve facts and technical payloads. Never change numbers, dates, units, proper nouns, model or product names, code blocks, inline code, CLI commands, file paths, URLs, legal/medical/policy terms, citations, or speaker-attributed direct quotes (`"..." said X`, `"..."라고 밝혔다`).
2. Preserve modality (서법 보존). Never turn epistemic hedges (`may`, `could`, `~할 수 있다`, `~로 보인다`) into flat assertions (`is`, `~이다`), nor normative claims (`should`, `~해야 한다`) into factual claims (`~한다`). Collapse only stacked hedges (`~할 수 있을 것으로 보인다` -> `~로 보인다`), and vary endings only when 4+ identical hedges cluster in one paragraph.
3. Protect voice, register, and required format. Match the target genre and speech level. In Korean, keep colloquial endings (`~인데요`, `~거든요`, `~한 겁니다`) when appropriate and never elevate `-했-` to `-하였-`. Follow existing document-type instructions over style preferences.
4. Keep factual, technical, legal, citation, and format defects separate from slop edits. Flag them without inventing or silently altering facts.
5. Never write or save a supplied or chat-drafted cover letter to a file; review cover letters in chat only.

## Pattern Rules (Deterministic vs. Contextual)

- Deterministic S1/S2 tells: Enforced mechanically by `python3 scripts/check_slop.py --strict` (chat openers/closers, negative parallelisms, dramatic one-liners, buzzword clusters, Korean double/by-passives, calques, compound particles, cleft sentences, ending monotony, connective commas, em-dash/bold-bullet/emoji overuse). See [references/banned-patterns.md](references/banned-patterns.md) for rewrite recipes.
- Contextual tells (judgment required): Replace inanimate Korean subjects (`이 결과는 ~을 보여준다` -> `이 결과를 보면 ~이다`), drop unneeded pronouns (`그`, `그녀`, `그것`, `이는`), break forced 3-adjective triads and symmetrical antitheses (`기술은 도구이고, 사람은 주체다`), vary sentence rhythm, and avoid decorative `X: Y` colon-subtitle headings.

## Mode 1: Draft Self-Review

1. Scan your draft for S1 tells, clustered S2 tells (2+ tells or 3+ buzzwords in one paragraph), and protected guardrail spans.
2. Replace flagged phrases with direct, concrete language without deleting facts or altering modality.
3. Run `python3 scripts/check_slop.py --strict` on the result (outside code blocks and quotes) and confirm zero unintended meaning drift.

## Mode 2: Supplied-Document Cleanup (`postprocess`)

Edit only text that exhibits observable slop. Do not infer AI authorship, change sound content, add evidence, restructure sections, or apply unrelated style preferences.

### Process

1. Identify the document's purpose, audience, supplied format rules, and explicit voice or preservation constraints. For an unfamiliar format where format knowledge could materially change the edit, query an external model via `ask-to-chatgpt` or `ask-to-gemini` and distinguish sourced findings from editorial choices.
2. Choose the generic review below, or load only the matching format rubric if the document is a resume, portfolio, or cover letter.
3. Run `python3 scripts/check_slop.py --strict --file <path>` as a candidate detector (do not apply automated blind edits). Mark observable slop and explain each concrete issue in context; do not label prose as slop merely because it sounds formal or polished.
4. Make the smallest edits that remove the marked slop while preserving adjacent content and formatting.
5. Re-read the full document to verify facts, meaning, voice, structure, format, and technical or legal terms remain intact. If an edit altered protected content, restore it and report any defect separately.
6. For a named format, evaluate only the observable slop patterns in its binary rubric (`PASS`/`FAIL`) by numbered section (`SEC-01`, `SEC-02`, ...) and iterate until every `BLOCKING` pattern passes (`PASS`). Do not fail items for missing content, factual defects, fit, or format. For other document types, give a concise binary review (`PASS`/`FAIL` per pattern).

### Generic Prose Review

Check only these five observable slop patterns as `present` or `not observed` (no default numeric threshold):

- Boilerplate: stock introductions, transitions, conclusions, or praise that could fit many documents.
- Empty abstraction: inflated or generic wording that adds no meaning to the existing sentence.
- Evidence-free generic claim: broad claim already in the text that uses vague benefit language to sound persuasive.
- Repetition: repeated claims, points, transitions, or summaries.
- Formulaic phrasing: stilted, symmetrical, or unnatural wording that obscures the author's point.

### Format-Specific Binary Modules

Evaluate each document by numbered section slice (`SEC-01`, `SEC-02`, ...) to prevent long-text drift. For each pattern, list exact section IDs, text locations, and observable slop spans **before** assigning `PASS` or `FAIL` against the pattern's `pass_boundary`, `fail_boundary`, and `edge_cases`. Run `scripts/check_slop.py --strict` first as the deterministic pre-check; deterministic checker metrics measure regex/rule precision and recall only and do not certify contextual rubric quality. Passing all `BLOCKING` patterns certifies slop removal only and does not certify factual quality, JD fit, or hiring outcomes. Do not combine verdicts across documents.

- Resume: [references/resume-rubric.md](references/resume-rubric.md)
- Portfolio: [references/portfolio-rubric.md](references/portfolio-rubric.md)
- Cover letter (chat-only, never save to file): [references/cover-letter-rubric.md](references/cover-letter-rubric.md)
