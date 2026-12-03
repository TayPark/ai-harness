# Portfolio AI-slop binary rubric

Evaluate only observable slop patterns in the supplied portfolio text and captions by numbered case/section (`SEC-01`, `SEC-02`, ...). Do not evaluate completeness, technical quality, factual accuracy, ownership sufficiency, project fit, or absence or quality of verification. Flag factual or format defects separately without changing them. All patterns below are `BLOCKING` binary gates (`PASS` / `FAIL`).

| Pattern | Severity | `pass_boundary` | `fail_boundary` | `edge_cases` |
| --- | --- | --- | --- | --- |
| Generic problem framing | `BLOCKING` | Problem statements name concrete constraints without empty boilerplate ("needed a scalable solution"). | 1 or more problem statements use generic boilerplate adding no concrete detail. | Brief domain label followed immediately by concrete bottleneck -> `PASS`. |
| Ownership boilerplate | `BLOCKING` | Zero statements use vague filler ("played a key role", "was deeply involved"). | 1 or more vague ownership fillers appear. | Concrete verb naming the exact component built -> `PASS`. |
| Formulaic decision language | `BLOCKING` | Reasoning states concrete trade-offs without empty phrases ("after considering various options"). | 1 or more formulaic decision fillers appear without concrete meaning. | Short factual summary of two named alternatives -> `PASS`. |
| Inflated implementation language | `BLOCKING` | Implementation descriptions avoid unsupported superlatives ("seamlessly integrated", "robust", "highly scalable"). | 1 or more unsupported superlatives or stock hype terms appear. | Technical term used with measured evidence (e.g., "p99 < 50ms") -> `PASS`. |
| Generic verification or status claims | `BLOCKING` | Verification statements cite concrete status without stock certainty ("comprehensive testing proved reliability"). | 1 or more inflated certainty phrases make an unverified proposal sound proven. | Concise overview table stating a concrete status explained later in the case -> `PASS`. |

Record the exact section/caption ID (`SEC-nn`), text location, and visible slop span **before** assigning `PASS` or `FAIL` (critique-before-verdict). Run `scripts/check_slop.py --strict` first. A missing problem detail, ownership detail, decision, implementation detail, verification, or result is not slop and does not cause `FAIL`. A diagram alone does not establish facts; flag any evidence concern separately.

## Research basis

The broader approach evaluates observable text features rather than inferring authorship from prose style. See [Findings of ACL 2025, paper 1303](https://aclanthology.org/2025.findings-acl.1303/) and [EMNLP 2026, paper 1725](https://aclanthology.org/2026.emnlp-main.1725/).
