---
name: sdlc-stage-rubrics
description: Evaluate and gate software engineering deliverables across the 4 SDLC stages (Requirement, Implementation, Verification, Operation) using binary Pass/Fail rubrics with explicit boundaries, risk-tiered blocking sets, non-compensatory hard-fail gates, and numbered slice alignment. Use when gating a deliverable at any SDLC stage.
---

# SDLC Stage Rubrics

Evaluate and gate software engineering deliverables across the four Software Development Life Cycle (SDLC) stages using risk-adjusted, evidence-bound, binary `PASS`/`FAIL` rubrics (Requirement `R1`-`R7`, Implementation `I1`-`I7`, Verification `V1`-`V7`, Operation `O1`-`O7`).

Read the full normative specification in [references/sdlc-rubrics-v2.md](references/sdlc-rubrics-v2.md), the conditional domain profiles ([references/ai-evals-profile.md](references/ai-evals-profile.md), [references/data-pipeline-profile.md](references/data-pipeline-profile.md), and [references/systems-integration-profile.md](references/systems-integration-profile.md)), and the machine-readable binary rubric definition in [rubrics/sdlc-stages.json](rubrics/sdlc-stages.json).

## Decision Rules

Statuses, tier blocking sets, alignment slices, and verdict precedence are implemented in `scripts/evaluate_sdlc_gate.py`; tier definitions are in [references/sdlc-rubrics-v2.md](references/sdlc-rubrics-v2.md). Numeric scores and weighted averages are prohibited.

## Stage Overview

| Stage | Core Question | Critical Dimensions (`†`, Blocking at T1/T2/T3) | T2 Advisory Tail | Conditional Optional (`CO`) |
| --- | --- | --- | --- | --- |
| **Requirement** | Specified, feasible, safe, testable? | `R2`, `R3`, `R5` | `R7` | — |
| **Implementation** | Built correctly & reproducibly? | `I1`, `I3`, `I4`, `I5` | `I7` | `I6` (stateless pure libraries) |
| **Verification** | Works against frozen RC & independent oracles? | `V1`, `V2`, `V4`, `V5`, `V6` | None (all `V1`-`V7` blocking) | — |
| **Operation** | Reliable, observable, secure in prod? | `O1`, `O2`, `O3`, `O4`(if stateful), `O5` | `O7` | `O4` (stateless read-only) |

## Normative Gate Evaluator (`scripts/evaluate_sdlc_gate.py`)

Use [scripts/evaluate_sdlc_gate.py](scripts/evaluate_sdlc_gate.py) (Python 3.10+, standard library only) to compute and verify the authoritative T1/T2/T3 stage verdict.

```sh
# Evaluate a native binary SDLC report JSON
python3 skills/sdlc-stage-rubrics/scripts/evaluate_sdlc_gate.py \
  --report /path/to/sdlc-report.json \
  --strict-pass

# Apply normative T2 Verification gating on top of an evaluate-with-rubric report JSON
python3 skills/sdlc-stage-rubrics/scripts/evaluate_sdlc_gate.py \
  --report /path/to/rubric-report.json \
  --stage verification \
  --risk-tier T2 \
  --strict-pass
```

The second form (overlay) is for T1 and T2 only; T3 needs a native report. An Operation report that does not state `observation_window_complete` stays `PENDING_OBSERVATION`.

| Option | Use |
| --- | --- |
| `--observation-complete` / `--observation-incomplete` | State whether the Operation observation window elapsed |
| `--stale` | The target changed after the evaluation |
| `--human-signoff` | A person approved this exact target (required for T3) |
| `--stateless-exemption` | Permit `NOT_APPLICABLE` for the conditional dimensions |

Shape of a native report (list every dimension and critical condition of the stage; this excerpt shows one of each):

```json
{
  "schema_version": "3.0",
  "stage": "verification",
  "risk_tier": "T2",
  "stale": false,
  "observation_window_complete": true,
  "human_signoff": false,
  "evidence_records": [{"evidence_id": "E0001"}],
  "dimensions": [{"id": "V1", "status": "PASS", "evidence_ids": ["E0001"], "rationale": "..."}],
  "critical_conditions": [{"id": "<condition id>", "status": "CLEAR", "evidence_ids": ["E0001"], "rationale": "..."}],
  "exceptions": []
}
```

## Usage with Companion Skills

- Local Packet & Validator Workflow (`evaluate-with-rubric`): Pass `rubrics/sdlc-stages.json` as `--rubric` to `create_packet.py` and `validate_report.py` with `--target-type` set to `requirement`, `implementation`, `verification`, or `operation` to enforce snapshot integrity, redaction, evidence IDs, and base binary boundaries. Then run `scripts/evaluate_sdlc_gate.py` with `--stage` and `--risk-tier` to enforce T1/T2/T3 tier-blocking sets, `STALE`, `PENDING_OBSERVATION`, and T3 human sign-off. A `PASS` from `validate_report.py` alone is not a valid T2/T3 SDLC gate pass.
- Spec-Driven Development (`sdd-01` through `sdd-06`):
  - `sdd-01-plan-repository-implementation` / `sdd-02-assess-implementation-spec` -> Requirement (`R1`-`R7`)
  - `sdd-03-execute-implementation-plan` -> Implementation (`I1`-`I7`)
  - `sdd-04-verify-implementation-independently` -> Verification (`V1`-`V7`)
  - `sdd-05-assess-release-readiness` -> Verification (`V7`) & pre-publication Operational Readiness
  - `sdd-06-operate-and-handover` -> Operation (`O1`-`O7`), 5 Whys incident closure, and team/client handover
