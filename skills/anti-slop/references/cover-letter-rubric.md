# Cover-letter AI-slop binary rubric

Evaluate only observable slop patterns in supplied or chat-drafted letter text by numbered paragraph (`SEC-01`, `SEC-02`, ...). Do not evaluate fit, motivation quality, factual completeness, company research, or missing company facts. Flag factual or format defects separately without changing them. All patterns below are `BLOCKING` binary gates (`PASS` / `FAIL`).

| Pattern | Severity | `pass_boundary` | `fail_boundary` | `edge_cases` |
| --- | --- | --- | --- | --- |
| Company-name substitution | `BLOCKING` | Company-specific sentences contain concrete detail that cannot be swapped with another company name. | 1 or more paragraphs use generic praise where only the company name is swappable. | User supplied no company facts and letter avoids fake praise -> `PASS`. |
| Stock flattery or motivation | `BLOCKING` | Zero interchangeable admiration, innovation, culture, or passion clichés appear. | 1 or more stock flattery/motivation phrases appear. | Specific factual reason tied to a supplied product or paper -> `PASS`. |
| Keyword paraphrase | `BLOCKING` | Zero sentences mechanically echo job-description keywords as unsupported self-claims. | 1 or more sentences copy JD buzzword strings as empty candidate claims. | Exact technical tool name required by role tied to concrete project -> `PASS`. |
| Resume copy and repetition | `BLOCKING` | Zero sentences copy resume bullets verbatim or repeat prior claims without added context. | 1 or more verbatim resume bullet copies or redundant restatements appear. | Brief reference to a resume project that adds decision context -> `PASS`. |
| Inflated or repetitive claims | `BLOCKING` | Zero unsupported grand language, intensifiers, or repeated enthusiasm statements appear. | 1 or more grand claims or repeated enthusiasm closers appear. | Plain polite closing sentence -> `PASS`. |

Record the exact paragraph ID (`SEC-nn`), text location, and visible slop span **before** assigning `PASS` or `FAIL` (critique-before-verdict). Run `scripts/check_slop.py --strict` first. If company or role facts were not supplied, do not invent them and do not fail the slop gate for their absence.

Keep all letter text in chat. Never create, edit, or save a cover-letter file.

## Research basis

[University of Michigan Career Center's cover-letter resources](https://careercenter.umich.edu/content/cover-letter-resources/) informs the general context of role-specific letters. Its broader content-quality criteria are not evaluated as slop here.

The broader approach evaluates observable text features rather than inferring authorship from prose style. See [Findings of ACL 2025, paper 1303](https://aclanthology.org/2025.findings-acl.1303/) and [EMNLP 2026, paper 1725](https://aclanthology.org/2026.emnlp-main.1725/).
