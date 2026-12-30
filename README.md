# TayPark AI Harness

A single-source-of-truth (SSOT) multi-agent harness and skill library for **Antigravity (Gemini)**, **Claude Code**, and **Codex**. It separates software delivery into specialized agent tiers with 4 explicit Human-in-the-Loop (HITL) decision gates, disjoint write scopes, and prompt-cache cohorts.

![TayPark AI Harness Architecture](docs/assets/harness-overview.jpg)

[`harness/`](harness/) holds the cross-host core rules, role contracts, host overrides, and sync/validation CLI ([`harness/scripts/harness.py`](harness/scripts/harness.py)). [`skills/`](skills/) holds every packaged skill (16 packaged locally + 3 lockfile-tracked upstream = 19 synced skills). Repository-wide checks live in [`scripts/`](scripts/) and [`tests/`](tests/).

## Architecture Overview

Inspired by specialized multi-team agent hierarchies (such as TradingAgents's separation of Analysts, adversarial Researchers, Traders, Risk Managers, and Portfolio Managers), `ai-harness` places an overarching **Orchestrator Control Plane** (`REQUIRE & PLAN -> DISPATCH & IMPLEMENT -> VERIFY & RELEASE -> OPERATE & CLOSE`) across the 4-stage SDLC lifecycle and enforces **HITL Decision Gates 1-4** from [`ROUTING.md`](harness/core/ROUTING.md) and [`orchestrator.md`](harness/roles/orchestrator.md):

1. **Stage 1: REQUIRE & PLAN (`Cache Cohort: ro`)**: Read-only `Scout` workers, requirements/RCA skills, `Planner` (`sdd-01`), `Assessor` (`sdd-02`), and `debate-models` inspect repository facts, lock numbered requirements (`REQ-nn` <-> `PLAN-nn`) with binary acceptance criteria, and validate plan readiness. **HITL Gate 1 (Requirement & Plan Consent, `R1`-`R7`)** approves risk tier, scope, `write_scope` boundaries, and mutating operations before freezing `shared_prefix_ref` via `harness.py freeze-prefix`.
2. **Stage 2: DISPATCH & IMPLEMENT (`Cache Cohort: rw`)**: Parallel `Implementer` workers (`implementer.md` / `sdd-03` Executor) edit strictly inside disjoint `write_scope` slices (`WriteScope_A ∩ WriteScope_B = ∅`) under a 2-Strike Circuit Breaker, verify stateful rollback/recovery (`I6`), and freeze immutable `target_revision` hashes. **HITL Gate 2 (Implementation Checkpoint, `I1`-`I7`)** verifies `git diff` against `write_scope` via `harness.py check-scope` and confirms targeted tests pass.
3. **Stage 3: VERIFY & RELEASE (`Cache Cohort: verify (>=4 turns) or ro`)**: **HITL Gate 3 (Independent Verification & Release Preflight, `V1`-`V7`)** assigns a separate read-only `Reviewer` (`reviewer.md`) or `Verifier` (`sdd-04`) to inspect the frozen revision and `alignment_slices`, followed by `Release Assessor` (`sdd-05`) checking SLO, security, rollback, and alert preflight (`V7`), with explicit human approval required for remote pushes, merges, deployments, or external mutations (`human_signoff: true` mandatory for `T3`).
4. **Stage 4: OPERATE & CLOSE (`OP-nn`)**: **HITL Gate 4 (Operation Observation & Handover, `O1`-`O7`)** verifies the post-deploy observation window (SLI/SLO, capacity/cost headroom, rollback/incident readiness) and completes incident closure and team/client handover through `sdd-06` before marking production complete.

Independent of the runtime `Orchestrator`, the **SSOT Foundation CLI** (`harness.py sync` / `doctor` / `SessionStart` hook) compiles `harness/core/` + `harness/overrides/<host>.md` in a parallel 1-to-3 fan-out to Antigravity, Claude Code, and Codex.

## Agent Roles Comparison

`ai-harness` keeps two composable layers decoupled: **Core Harness Runtime Roles** (`harness/roles/*.md`, communicating via `CONTRACTS.md` JSON envelopes in `.work/handoffs/`) and **SDLC & Specialist Skills** (`skills/`, storing formal workflow/gate records under `.sdd-local/runs/` or skill output directories).

### Layer 1: Core Harness Runtime Roles (`harness/roles/*.md`)

| Role | Contract | Write Access | Cache Cohort | Output Envelope & Veto Gate |
| --- | --- | --- | --- | --- |
| **Orchestrator** | [`orchestrator.md`](harness/roles/orchestrator.md) | Coordinates across Tiers I-IV (never edits active worker files) | Orchestrates cohorts | Emits `TaskRequest`, freezes `shared_prefix_ref`, enforces HITL Gates 1-4 & `check-scope` |
| **Scout** | [`scout.md`](harness/roles/scout.md) | Strictly Read-Only (`git status` invariant) | `ro` (`none` for 1-turn) | `ReturnPacket` (`role: "scout"`) with observed paths, line ranges, and surgical excerpts |
| **Implementer** | [`implementer.md`](harness/roles/implementer.md) | Strictly inside `write_scope` | `rw` | Minimal-diff code, frozen `target_revision`, `ReturnPacket`, or `EscalationPacket` (2-Strike) |
| **Reviewer** | [`reviewer.md`](harness/roles/reviewer.md) | Strictly Read-Only (`git status` invariant) | `verify` (`>=4` turns) or `ro` | `ReviewVerdict` (`PASS` / `FAIL` / `INCONCLUSIVE` / `BLOCKED`); `FAIL` on P0/P1 only |

### Layer 2: Composable SDLC & Specialist Skills (`skills/`)

| Tier | Specialist Role | Skill(s) | Product Repo vs. Report Writes | Cache Cohort / Model Guidance | Primary Output & Gate |
| --- | --- | --- | --- | --- | --- |
| **I. Discovery & Spec** | **Requirements & RCA Analyst** | [`interview-for-requirements`](skills/interview-for-requirements/SKILL.md), [`root-cause-analysis`](skills/root-cause-analysis/SKILL.md) | Read-only on product repo (brief/RCA artifacts only) | `ro` (skill-defined model) | Frozen `COMPLETE_BRIEF` (5-label provenance) or evidence-bound 5 Whys chain |
| **II. Deliberation** | **Planner** | [`sdd-01`](skills/spec-driven-development/01-plan/sdd-01-plan-repository-implementation/SKILL.md) | Read-only on product repo | `ro` | Repository-grounded plan with requirement-to-verification traceability |
| **II. Deliberation** | **Spec & Plan Assessor** | [`sdd-02`](skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/SKILL.md) | Read-only on product repo (writes assessment reports under output dir) | `ro` | `SPECIFICATION_ASSESSMENT` & `PLAN_ASSESSMENT` (`READY` / `NEEDS_REVISION` / `BLOCKED`) |
| **II. Deliberation** | **ACH Debate Peers** | [`debate-models`](skills/debate-models/SKILL.md) | Read-only | `none` / independent contexts (cross-family Web or CLI peers) | 2-node falsification verdict (`COMMITTED` / `CONTESTED` / `REJECTED`) |
| **III. Execution** | **SDD Executor** | [`sdd-03`](skills/spec-driven-development/03-execution-and-verification/sdd-03-execute-implementation-plan/SKILL.md) | Inside approved scope (updates workflow record & checkpoints) | `rw` (maps to `Implementer`) | Verified phase execution, sandbox probes, checkpoints, and evidence traces |
| **IV. Review & Risk** | **Independent Verifier** | [`sdd-04`](skills/spec-driven-development/04-independent-verification/sdd-04-verify-implementation-independently/SKILL.md) | Read-only on product repo (writes `verification-report.md` beside workflow record) | `verify` (`>=4` turns) or `ro` (separate subagent from Executor) | Acceptance-criteria verification verdict (`PASS` / `FAIL` / `UNVERIFIED`) |
| **IV. Review & Risk** | **Release Assessor** | [`sdd-05`](skills/spec-driven-development/05-release-readiness/sdd-05-assess-release-readiness/SKILL.md), [`sdlc-stage-rubrics`](skills/sdlc-stage-rubrics/SKILL.md) | Read-only on product repo & remotes (writes `RELEASE_READINESS` JSON gate report) | `verify` or `ro` (skill-defined model) | Pre-publication gate blocking merge/push/publish until SLO, security, rollback, and operations pass |
| **V. Delivery & Ops** | **Ops & Handover Lead** | [`sdd-06`](skills/spec-driven-development/06-operation-and-handover/sdd-06-operate-and-handover/SKILL.md) | Post-deployment artifacts (`operation-and-handover-record.md`); `O7` fixes via authorized follow-up | Skill-defined (post-deployment) | Observation-window sign-off (`O1`-`O7`), incident closure, and team/client handover |

### How Roles Differ in Practice

- Orchestrator vs. Implementer (`sdd-03` Executor): Orchestrator governs task decomposition, interface locking, `shared_prefix_ref` freezing, and mechanical scope checks across Tiers I-IV, but never edits worker-owned files concurrently. Implementers never expand scope; on a second logic failure or any interface mismatch, the 2-Strike Circuit Breaker halts execution and emits `EscalationPacket`.
- Scout vs. Reviewer vs. Independent Verifier (`sdd-04`): Scout gathers surgical facts read-only before planning (`ro` cohort, fast/low-cost models). Core `Reviewer` audits a frozen `target_revision` read-only with a P0/P1/P2 rubric and emits `ReviewVerdict` (`verify` for `>=4` turns or `ro`), whereas `sdd-04` verifies full SDD workflow acceptance criteria and writes `verification-report.md` (`PASS` / `FAIL` / `UNVERIFIED`).
- Planner (`sdd-01`) vs. Assessor (`sdd-02`) vs. ACH Debate (`debate-models`): Planner drafts implementation steps; Assessor gates both the specification and plan with SHA-256 hash binding; `debate-models` runs cross-family adversarial falsification when an architectural trade-off is contested.

### Prompt-Cache Cohorts and Communication Protocol

- Cache cohorts: packets may carry an optional `cache_cohort` label (`ro` read-only, `rw` mutating, `verify` multi-turn verification, `none` single-turn), which `harness.py validate-packet` checks.
- 2-Layer File-Backed Transport: Control packets stay `<=4 KB` in `.work/handoffs/<run_id>/`; logs or diffs `>2 KB` offload to `.work/handoffs/<run_id>/artifacts/` with SHA-256 verification and `<=10`-line excerpts.

> Note: `Architecture Overview` above illustrates how the core harness roles and composable SDLC skills fit together. For the formal 10-step Track B SDD sequence, see [Recommended workflow](#recommended-workflow) below (where `sdd-03` is referred to as `Executor`).

## Included skills

### Writing and editing

| Skill | Use it when |
| --- | --- |
| [`anti-slop`](skills/anti-slop/SKILL.md) | You are drafting English or Korean prose (`draft` mode) or cleaning observable AI slop from a user-supplied document (`postprocess` mode) with deterministic `check_slop.py --strict` and format rubrics. |

### External models and evaluation

| Skill | Use it when |
| --- | --- |
| [`ask-to-chatgpt`](skills/ask-to-chatgpt/SKILL.md) | You want to query Web ChatGPT (highest reasoning) via your system default browser to conserve local CLI/API tokens. |
| [`ask-to-gemini`](skills/ask-to-gemini/SKILL.md) | You want to query Web Gemini (`Neon High`) via your system default browser to conserve local CLI/API tokens. |
| [`debate-models`](skills/debate-models/SKILL.md) | You need a falsification-driven 2-model debate (ACH, up to 3 rounds) with explicitly declared peers and transport (`web-pair` via the system default browser to save local tokens, or `local-pair` via `codex` + `gemini` CLI when tokens are ample). |
| [`evaluate-with-rubric`](skills/evaluate-with-rubric/SKILL.md) | You need a privacy-filtered evidence packet, an independent read-only critic (web model or local CLI), and local deterministic JSON validation. |

### Requirements, implementation, and release

| Skill | Use it when |
| --- | --- |
| [`enhance-prompt`](skills/enhance-prompt/SKILL.md) | You want a rough engineering request rewritten into a repository-grounded prompt matched to its SDLC stage. |
| [`interview-for-requirements`](skills/interview-for-requirements/SKILL.md) | You need to clarify software requirements before planning. |
| [`root-cause-analysis`](skills/root-cause-analysis/SKILL.md) | You need evidence-bound 5 Whys causal analysis across Analyze, Design, Implement, Verify, or Operate stages to separate symptoms from systemic root causes. |
| [`sdlc-stage-rubrics`](skills/sdlc-stage-rubrics/SKILL.md) | You need risk-tiered binary PASS/FAIL rubrics, non-compensatory hard-fail gates, and domain profiles (AI, Data Pipeline, Systems Integration) across Requirement, Implementation, Verification, and Operation. |
| [`sdd-00-orchestrate-implementation`](skills/spec-driven-development/00-orchestration/sdd-00-orchestrate-implementation/SKILL.md) | You need to coordinate substantial work from specification through release readiness (including Discovery/Spike to Production Graduation). |
| [`sdd-01-plan-repository-implementation`](skills/spec-driven-development/01-plan/sdd-01-plan-repository-implementation/SKILL.md) | You need a read-only, repository-grounded implementation plan. |
| [`sdd-02-assess-implementation-spec`](skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/SKILL.md) | You need evidence-based review or refinement of an implementation specification. |
| [`sdd-03-execute-implementation-plan`](skills/spec-driven-development/03-execution-and-verification/sdd-03-execute-implementation-plan/SKILL.md) | You approved a multi-phase plan and want its work implemented and verified. |
| [`sdd-04-verify-implementation-independently`](skills/spec-driven-development/04-independent-verification/sdd-04-verify-implementation-independently/SKILL.md) | You need a separate reviewer to verify implementation evidence and acceptance criteria. |
| [`sdd-05-assess-release-readiness`](skills/spec-driven-development/05-release-readiness/sdd-05-assess-release-readiness/SKILL.md) | You need an evidence-based release decision after Independent Verification and before publication. |
| [`sdd-06-operate-and-handover`](skills/spec-driven-development/06-operation-and-handover/sdd-06-operate-and-handover/SKILL.md) | You need post-launch stabilization (`O1`–`O7`), 5 Whys incident closure, and structured internal team or external client handover after deployment. |

`career-management` and `.sdd-local/` are local-only and are excluded from the public package.

## External upstream skills

Unmodified third-party skills are linked upstream rather than embedded in this repository:

| Skill | Upstream source | License | Use it when |
| --- | --- | --- | --- |
| `caveman` | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman/blob/main/skills/caveman/SKILL.md) | Apache-2.0 | You want terse responses without losing technical facts. |
| `ponytail` | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail/SKILL.md) | MIT | You want minimal-diff coding discipline and YAGNI guardrails. |
| `socratic-tutor` | [janestreet/agent_skills](https://github.com/janestreet/agent_skills/blob/master/socratic-tutor/SKILL.md) | MIT | You want structured Socratic tutoring or practice toward mastery. |

## Recommended workflow

For substantial work, start with the Orchestrator. It coordinates this sequence:

1. Establish the exact user specification. When goals, user flows, constraints, or acceptance criteria are unclear, run `interview-for-requirements` first to produce a frozen `COMPLETE_BRIEF` (or `PARTIAL_BRIEF` with read-only `Safe Parallel Work`), preserving the original user request and derived brief separately.
2. Ask the Planner to draft a read-only plan from that input. Keep the plan source separate from the specification/input packet. The draft plan's authoritative requirement map supports the Spec report but does not count as Plan Gate approval.
3. Run the Assessor's Spec Gate on the exact specification/input packet. Spec Assessment must reach `READY` before Plan Assessment.
4. If Spec Assessment needs revision or is blocked, stop before Plan Assessment, approval, and implementation. Ask the Planner to revise the specification/plan draft, then reassess.
5. After Spec Assessment is `READY`, run the Assessor's Plan Gate on the exact plan and its requirement-to-acceptance-to-task-to-verification mapping.
6. Require a READY Plan Gate result, then approve the same plan version, scope, and hashes.
7. Ask the Executor to implement the approved phases and record sandbox, trace, checkpoint, and verification evidence.
8. Ask a different subagent to run Independent Verification against the frozen candidate. Continue only after `PASS`.
9. Run the Release Readiness Assessor before merge, push, tags, or publication. It requires evidence for SLO disposition, security, rollback, and operations.
10. After authorized deployment, run `sdd-06-operate-and-handover` when post-launch observation (`O1`–`O7`), 5 Whys incident closure, or internal team/external client handover is in scope.

The Release Gate uses existing SLO targets and measurements. It allows a row-level N/A only when source evidence shows that no service SLO exists. It does not invent thresholds or use publication results as pre-publication evidence. The manual release scenarios are separate from automated tests; they remain `NOT RUN` in this candidate.

For a small, direct implementation request that does not need a formal plan, implement and verify it directly. Do not require the full sequence for that request.

## Install, invoke, and update

### One-command multi-host harness bootstrap (Recommended)

Clone this repository on any machine and run `install.sh` to back up existing host configs (`~/.ai-harness-backups/`, `chmod 700`/`600`), compile shared rules (`harness/core/`, `harness/overrides/`) into Antigravity, Claude Code, and Codex, copy managed role contracts (`harness/roles/`), link packaged and lockfile-tracked upstream skills (with optional commit SHA pinning in `harness/upstream-skills.lock.json`), and register a non-blocking `SessionStart` auto-sync hook:

```sh
git clone git@github.com:TayPark/ai-harness.git ~/repositories/ai-harness
sh ~/repositories/ai-harness/install.sh
```

Useful maintenance commands (Python 3 standard library only):

```sh
python3 ~/repositories/ai-harness/harness/scripts/harness.py doctor
python3 ~/repositories/ai-harness/harness/scripts/harness.py sync
python3 ~/repositories/ai-harness/harness/scripts/harness.py restore latest
```

### Antigravity hooks and CI gates

For Antigravity, `harness.py sync` registers 4 hook entries backed by 3 subcommands: `hook-sync` (`SessionStart`), `hook-guard` (`PreToolUse`), and `hook-budget` (`PreInvocation`, `Stop`). Set `AI_HARNESS_TELEMETRY=1` both during `sync` and at runtime to add `hook-telemetry` (`PostToolUse`, `Stop`). Claude Code gets `hook-sync` and `hook-guard`; Codex gets `hook-sync` only.

- `AI_HARNESS_HOOK_MODE=enforce|audit`: default `enforce` blocks (invalid values also enforce); `audit` logs would-be blocks without blocking.
- `AI_HARNESS_NO_HOOKS=1`: bypasses the guard, budget, and telemetry hooks.
- `AI_HARNESS_READ_ONLY=1`, or `"mode": "read_only"` in `.ai-harness/read-only-policy.json`: makes the guard deny writes. It is off by default.
- `harness/core/TOOLCHAIN.md`: on-demand language toolchain reference copied to `roles/` by `sync`.
- `scripts/check_test_gaming.py --base origin/main`: fails on new skip markers, test or assertion count drops, and edits to protected gate files. A protected edit passes only when every commit touching the file carries a `Gate-Edit: <reason>` trailer, so CI accepts audited gate changes.
- `scripts/eval_trajectory.py --fixture tests/fixtures/harness_golden_trajectories.json`: replays golden agent trajectories against guardrail rules.

### Release to main

`scripts/deploy-and-sync.py` runs the gates, then merges, pushes, and syncs the hosts. Without `--execute` it only prints the plan, although it still fetches the base branch. Rebase the feature branch onto `origin/main` before the gates and the review; the script refuses a branch that is behind.

```sh
.venv/bin/python scripts/deploy-and-sync.py --verify-only
.venv/bin/python scripts/deploy-and-sync.py --risk-tier T2 --verdict-file /path/to/ReviewVerdict.json
```

`--risk-tier` is required. T2 and T3 need a passing `ReviewVerdict` for the current `HEAD` with `independent_verifier: true`, and T3 also needs `human_signoff: true`. Changes under `harness/` or to protected gate files (`scripts/`, `.github/`, `tests/fixtures/`, and the rubric evaluator scripts) count as at least T2.

### Manual skills-only symlink loop

Run these commands from a trusted checkout if you only want to link `skills/` without compiling host instructions or hooks. Codex reads `~/.codex/skills/`; Claude Code reads `~/.claude/skills/`; Antigravity reads `~/.gemini/config/skills/`. For project-only installation use `.claude/skills/` (Claude Code) or `.agents/skills/` (Antigravity) instead. Check destinations first: the loop refuses to overwrite an existing folder or link.

```sh
skill_home="$HOME/.codex/skills" # Claude Code: "$HOME/.claude/skills" | Antigravity: "$HOME/.gemini/config/skills"
mkdir -p "$skill_home"
for skill in "$PWD"/skills/* "$PWD"/skills/spec-driven-development/*/sdd-*; do
  [ -f "$skill/SKILL.md" ] || continue
  name="${skill##*/}"
  if [ -e "$skill_home/$name" ] || [ -L "$skill_home/$name" ]; then
    printf 'Already exists: %s\n' "$skill_home/$name" >&2
    continue
  fi
  ln -s "$skill" "$skill_home/$name"
done
```

Start a new session and check the available skills. In Codex, explicitly invoke a skill with `$sdd-01-plan-repository-implementation`. In Claude Code, use `/sdd-01-plan-repository-implementation`. Automatic selection depends on the host and is not guaranteed. Check the host's output when discovery or invocation fails.

Update the checkout with `git pull --ff-only` to refresh linked skills. If a link points to the old repository layout, inspect it and replace it with a link to the matching directory under `skills/`. Existing copies require a separate update.

### Migration

Existing invocation names do not remain as compatibility aliases. Remove or relocate an old installed folder or link after inspecting it, then install the corresponding new name. Update local prompts and automation that call the old name.

| Previous name | New name |
| --- | --- |
| `ai-slop-postprocess`, `remove-ai-slop` | `anti-slop` (`postprocess` mode) |
| `ask-chatgpt` | `ask-to-chatgpt` |
| `ask-to-web-gemini` | `ask-to-gemini` |
| `debate-web-models` | `debate-models` (explicit peer/transport declaration) |
| `chatgpt-rubric-evaluator`, `evaluate-with-chatgpt` | `evaluate-with-rubric` |
| `by-subagent`, `codex-team-orchestration`, `orchestrate-agent-team`, `orchestrate-agents` | Replaced by built-in harness contracts ([`harness/core/CONTRACTS.md`](harness/core/CONTRACTS.md), [`harness/core/ROUTING.md`](harness/core/ROUTING.md), and `harness/roles/`) |
| `requirements-interview` | `interview-for-requirements` |
| `teach-socratically` | Upstream [`socratic-tutor`](https://github.com/janestreet/agent_skills/blob/master/socratic-tutor/SKILL.md) (linked upstream, not packaged locally) |
| `implementation-workflow-orchestrator` | `sdd-00-orchestrate-implementation` |
| `repository-implementation-planner` | `sdd-01-plan-repository-implementation` |
| `implementation-spec-assessor` | `sdd-02-assess-implementation-spec` |
| `implementation-plan-executor` | `sdd-03-execute-implementation-plan` |
| `independent-workflow-verifier` | `sdd-04-verify-implementation-independently` |
| `release-readiness-assessor` | `sdd-05-assess-release-readiness` |

SDD `00` is the entry point; `02` assesses both specifications and plans. Numbers show a common order, not mandatory steps for every task.

### Skill harness and routing guardrails

Every packaged skill enforces explicit activation boundaries and pre-flight gates so agents invoke the right tool without burning local tokens unnecessarily or crossing role boundaries:

| Skill | Use when | Do NOT use when | Mandatory pre-flight guardrail |
| --- | --- | --- | --- |
| `anti-slop` | Drafting EN/KO prose (`draft`) or stripping observable slop from supplied docs (`postprocess`) | Factual rewriting or code review | Declare `draft` vs `postprocess`; never save cover letters to disk; run `check_slop.py --strict` |
| `ask-to-chatgpt` | Single-shot Web ChatGPT query via the system default browser | Multi-round debate (`debate-models`) or rubric scoring (`evaluate-with-rubric`) | Confirm browser control, login, and highest reasoning before sending; never substitute models silently |
| `ask-to-gemini` | Single-shot Web Gemini (`Neon High`) query via the system default browser | Multi-round debate (`debate-models`) or rubric scoring (`evaluate-with-rubric`) | Confirm browser control, login, Chat mode, and `Neon` + `High` before sending; use Quill-safe text insertion |
| `debate-models` | High-stakes decision needing 2-node ACH falsification (up to 3 rounds) | Single-shot lookup (`ask-to-*`) or rubric scoring (`evaluate-with-rubric`) | Explicitly declare Peer A, Peer B, and transport (`web-pair` vs `local-pair` vs `hybrid-pair`) before Round 1 |
| `enhance-prompt` | Rewriting a rough request into a grounded, stage-matched prompt for a coding agent | Full requirements elicitation (`interview-for-requirements`), specification gating (`sdd-02`), or executing the draft's task | Inspect the repository read-only; never invent requirements, paths, or targets; return `PASS_THROUGH` when the draft is already sufficient |
| `evaluate-with-rubric` | Reproducible binary Pass/Fail rubric evaluation of a file or directory | Unstructured Q&A (`ask-to-*`) or open-ended debate (`debate-models`) | Pass deterministic checks first; declare critic backend; inspect packet before sharing; validate JSON locally |
| `interview-for-requirements` | Unclear goals, flows, constraints, acceptance criteria, or hidden system context | Requirements are already clear, or structured tutoring (`socratic-tutor`) | Inspect system facts read-only first; enforce 5-label provenance (`OBSERVED_FACT` separate from `R-NN`) and Slice 1 IDs before `sdd-01`/`sdd-02` |
| `root-cause-analysis` | Surface request masks a deeper bottleneck, recurring defect/test failure, or production incident needing 5 Whys causal analysis | Full scope elicitation (`interview-for-requirements`), 2-model debate (`debate-models`), or rubric scoring (`evaluate-with-rubric`) | Inspect evidence read-only; never chain two unverified `HYPOTHESIS` links; pass reverse-causality check before prescribing fixes |
| `sdlc-stage-rubrics` | Risk-tiered (T1-T3) 4-stage binary Pass/Fail SDLC gating (with AI, Data Pipeline, and Systems Integration profiles) | Generic non-SDLC rubrics | Run `evaluate_sdlc_gate.py` for tier blocking sets, hard fails, and `T3` human sign-off |
| `sdd-00`..`sdd-06` | Formal Spec-Driven Development from plan through release readiness and post-launch handover (with Discovery/Spike Graduation Gate) | Small direct edits that do not need formal gates | Keep planning read-only; require `READY` Spec/Plan Gates + explicit approval before execution; freeze candidate before independent verification; keep `sdd-06` strictly post-deployment |

## Requirements

Most skills are Markdown instructions. `anti-slop`, `sdlc-stage-rubrics`, `sdd-02`, and `sdd-05` also ship Python scripts or tests. The `sdd-02` scripts and tests require Python 3.11 or newer. The `evaluate-with-rubric` scripts require Python 3.10 or newer and use the standard library. Install the Assessor and repository test dependencies in an isolated environment:

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/requirements.txt
```

## Contributing

1. Check the catalog for an existing skill that covers the proposed task.
2. Read [AGENTS.md](AGENTS.md) for the required gate.
3. Make the change under `skills/`, update affected catalog and validator entries, and run the checks.
4. Open a pull request describing the use case and the checks you ran.

Run the Assessor's report validator from its folder:

```sh
cd skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec
python scripts/validate_assessment.py --report tests/fixtures/reports/excellent.json --source tests/fixtures/excellent-prompt.md
```

The manual release scenario is in `skills/spec-driven-development/05-release-readiness/sdd-05-assess-release-readiness/scenarios/`. Do not treat it as an automated test or claim it ran without recorded evidence.

## License

MIT. See [LICENSE](LICENSE).
