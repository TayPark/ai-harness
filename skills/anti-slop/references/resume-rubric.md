# Resume AI-slop binary rubric

Evaluate only observable slop patterns in the supplied resume text by numbered section (`SEC-01`, `SEC-02`, ...). Do not evaluate factual accuracy, evidence sufficiency, contribution completeness, technical quality, JD fit, or missing content. Flag defects in those areas separately without changing them. All patterns below are `BLOCKING` binary gates (`PASS` / `FAIL`).

| Pattern | Severity | `pass_boundary` | `fail_boundary` | `edge_cases` |
| --- | --- | --- | --- | --- |
| Vague broad-impact claims | `BLOCKING` | Zero bullets contain vague praise or broad impact claims detached from concrete actions. | 1 or more bullets add empty broad-impact praise ("drove massive value", "transformed team"). | Concrete metric + concrete action in same bullet -> `PASS`. |
| Contribution boilerplate | `BLOCKING` | Zero bullets open with or rely on filler ("played a key role", "was responsible for") without concrete action. | 1 or more filler contribution phrases appear. | Explicit ownership verb ("owned", "led migration of X") -> `PASS`. |
| Empty specificity or metric language | `BLOCKING` | Zero sentences use empty intensifiers or decorative numbers without context. | 1 or more empty intensifiers ("significantly", "dramatically") or decorative metrics appear. | Actual user-supplied metric even if unverified -> `PASS` (flag accuracy separately). |
| Keyword stuffing | `BLOCKING` | Zero repetitive keyword strings or generic skill filler clusters appear. | 1 or more unnatural keyword lists repeated across bullets or skills block. | Concise categorized technical stack list -> `PASS`. |
| Repetition and density | `BLOCKING` | Zero peer bullets or adjacent summary blocks repeat the same claim without added context. | 2 or more bullets repeat the same claim with no new detail. | Concise summary previewing results substantiated later in experience -> `PASS`. |
| Formulaic phrasing and inflated self-praise | `BLOCKING` | Zero stock constructions, grand claims, or unnatural self-praise appear. | 1 or more stock AI constructions or inflated self-praise spans appear. | Plain factual award or promotion title -> `PASS`. |

Record the exact section ID (`SEC-nn`), text location, and visible slop span **before** assigning `PASS` or `FAIL` (critique-before-verdict). Run `scripts/check_slop.py --strict` first. A missing metric, action, result, skill, or qualification is not slop and does not cause `FAIL`.

## Research basis

The broader approach evaluates observable text features rather than inferring authorship from prose style. See [Findings of ACL 2025, paper 1303](https://aclanthology.org/2025.findings-acl.1303/) and [EMNLP 2026, paper 1725](https://aclanthology.org/2026.emnlp-main.1725/).

[Yale Office of Career Strategy's resume-bullet guidance](https://ocs.yale.edu/resources/writing-impactful-resume-bullets/) informs the general resume context. Its broader content quality criteria are not evaluated as slop here.
