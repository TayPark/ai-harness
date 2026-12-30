---
name: anti-slop
description: Anti-slop writing standard, supplied-document cleanup workflow, and deterministic bilingual (English & Korean) checker. Use when drafting or self-reviewing prose, or when removing observable AI slop from a user-supplied document while preserving facts, voice, and required format.
---

# Anti-Slop Prose Standard and Cleanup (English & Korean)

Read [references/banned-patterns.md](references/banned-patterns.md) for bilingual pattern tables and replacement recipes.

## Activation Guardrails

- Do NOT use when: you need factual rewriting, technical code review, or rubric scoring of code/architecture (use `evaluate-with-rubric` or `sdd-*`).
- Declare `draft` or `postprocess` before starting; in postprocess edit only observable slop.

## Core Guardrails (Both Modes)

1. Preserve facts and technical payloads. Never change numbers, dates, units, names, code, commands, paths, URLs, legal/medical/policy terms, citations, or attributed quotes.
2. Preserve modality (서법 보존). Never turn epistemic hedges (`may`, `could`, `~할 수 있다`, `~로 보인다`) into flat assertions (`is`, `~이다`), nor normative claims (`should`, `~해야 한다`) into factual claims (`~한다`). Collapse only stacked hedges (`~할 수 있을 것으로 보인다` -> `~로 보인다`), and vary endings only when 4+ identical hedges cluster in one paragraph.
3. Protect voice, register, and required format. Match the target genre and speech level. In Korean, keep colloquial endings (`~인데요`, `~거든요`, `~한 겁니다`) when appropriate and never elevate `-했-` to `-하였-`. Follow existing document-type instructions over style preferences.

## Pattern Rules (Deterministic vs. Contextual)

- Deterministic tells: S1 tells are fixed on one sighting; S2 tells count only when they cluster. `python3 scripts/check_slop.py --strict` detects part of them, so after a `PASS` still compare the text with [references/banned-patterns.md](references/banned-patterns.md) by eye.
- Contextual tells (judgment required): Replace inanimate Korean subjects (`이 결과는 ~을 보여준다` -> `이 결과를 보면 ~이다`), drop unneeded pronouns (`그`, `그녀`, `그것`, `이는`), break forced 3-adjective triads and symmetrical antitheses (`기술은 도구이고, 사람은 주체다`), vary sentence rhythm, and avoid decorative `X: Y` colon-subtitle headings.

## Mode 1: Draft Self-Review

1. Fix S1 tells on sight; fix paragraphs with 2+ tells or 3+ buzzwords.
2. Run `python3 scripts/check_slop.py --strict` on the result and confirm zero unintended meaning drift.

## Mode 2: Supplied-Document Cleanup (`postprocess`)

Edit only text that exhibits observable slop. Do not infer AI authorship, change sound content, add evidence, restructure sections, or apply unrelated style preferences.

### Process

1. Identify the document's purpose, audience, supplied format rules, and explicit voice or preservation constraints. For unfamiliar formats, ask the user for the rules. Send the text to an external model only when the user asks for it.
2. Use the generic review below, or only the matching format rubric for a resume, portfolio, or cover letter.
3. Run `python3 scripts/check_slop.py --strict --file <path>` (or pipe the text through stdin when there is no file, as with a chat-only cover letter) as a candidate detector, not for blind edits. Mark observable slop and explain each concrete issue in context; do not label prose as slop merely because it sounds formal or polished.
4. Compare the edited text with the original. If an edit altered protected content, restore it and report the defect separately. Rerun the checker, and stop when no observable slop remains or after two passes; report what is left.
5. For a named format, iterate until every `BLOCKING` pattern in its binary rubric passes. For other document types, report each pattern in the generic review as `present` or `not observed`.

### Generic Prose Review

Check only these five observable slop patterns as `present` or `not observed` (no default numeric threshold):

- Boilerplate: stock introductions, transitions, conclusions, or praise that could fit many documents.
- Empty abstraction: inflated or generic wording that adds no meaning to the existing sentence.
- Evidence-free generic claim: broad claim already in the text that uses vague benefit language to sound persuasive.
- Repetition: repeated claims, points, transitions, or summaries.
- Formulaic phrasing: stilted, symmetrical, or unnatural wording that obscures the author's point.

### Format-Specific Binary Modules

Each rubric defines its own `SEC-nn` slicing and verdict boundaries. Deterministic checker metrics measure regex/rule precision and recall only and do not certify contextual rubric quality. Passing all `BLOCKING` patterns certifies slop removal only and does not certify factual quality, JD fit, or hiring outcomes.

- Resume: [references/resume-rubric.md](references/resume-rubric.md)
- Portfolio: [references/portfolio-rubric.md](references/portfolio-rubric.md)
- Cover letter (chat-only, never save to file): [references/cover-letter-rubric.md](references/cover-letter-rubric.md)
