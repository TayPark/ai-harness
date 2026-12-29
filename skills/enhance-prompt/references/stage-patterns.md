# Stage Patterns

Read only the section for the stage you identified. "Must supply" lists what most often changes the result at that stage. The examples are fictional; replace every path and command with ones you verified.

## Requirement

Must supply: the user and the problem, known constraints, what is out of scope, and who decides open points.
Done when: each requirement has an acceptance criterion someone can judge true or false, and undecided items are listed instead of filled in.
Watch for: a solution stated as a problem ("add a chatbot"). Ask for the underlying problem.

```text
Write requirements for CSV export of the orders list. Support staff currently copy rows by hand for refund audits.
Cover who can export, which columns, and behavior on an empty list. Follow the format of docs/specs/import.md.
Done when each requirement has a pass/fail acceptance criterion. List undecided points with their owner; do not pick answers for them.
Do not write code.
```

## Design

Must supply: the forces in tension, fixed interfaces, expected scale if known, and how reversible the choice is.
Done when: one option is recommended, rejected options have reasons tied to this repository, and migration and rollback are covered if state changes.
Watch for: asking for a plan and its implementation together when a person must approve the plan.

```text
Propose how to move session storage out of process memory so two app instances can run. Read src/session/ and deploy/compose.yml first.
The SessionStore interface must stay unchanged. Compare at most three options on failure behavior, operating cost, and rollback.
Recommend one, list the files it touches, and name the check that would prove it works. Do not edit files; I will approve the plan first.
```

## Implementation

Must supply: the observable behavior, the pattern to copy, and what must not change.
Done when: a named test or command passes and the diff stays in scope.
Watch for: "clean up while you are there", which removes the scope limit.

```text
Add a Cancel button to the profile form in src/profile/Form.tsx. It discards unsaved edits and returns to /profile.
Follow the button pattern in src/billing/Form.tsx. Keep the form's props and the save flow unchanged; add no dependencies.
Done when a new test covers discard-and-return and `npm test -- profile` passes. Report the command output.
```

## Debugging

Must supply: exact error text, reproduction steps, expected and actual behavior, when it started, and what was already ruled out.
Done when: for a fix, a test fails before it for the reported reason and passes after it. For diagnosis only, the cause is shown by evidence and no code changes.
Watch for: a guessed cause written as fact; label it as the reporter's hypothesis. If the code does the reported thing on purpose, the request is a policy change: say so and ask for the new policy.

```text
Login fails with "token expired" after a session has been idle for 30 minutes; it should refresh silently. Started after the 2.4 release.
I suspect src/auth/refresh.ts, but that is unconfirmed. Reproduce it with a failing test, find the cause, then fix the cause.
Do not lengthen the token lifetime or weaken existing tests. Done when the new test and `npm test -- auth` pass.
If you cannot reproduce it, stop and report what you tried.
```

## Verification

Must supply: the exact revision, the requirements to judge against, and the severity that matters.
Done when: every requirement has a verdict with evidence, and checks that did not run are marked as such.
Watch for: handing the reviewer the author's conclusions. Give it the diff and the specification in a fresh context that does not inherit the author's conversation. Without a severity limit, a reviewer tends to report trivia.

```text
Review commit 3f2a91c against docs/specs/rate-limit.md. Read-only; use a fresh context.
For each requirement, report pass, fail, or unverified, with file:line or command output.
Report only gaps that affect correctness, security, or a stated requirement; skip style. No findings is a valid result.
```

## Release

Must supply: the target environment, the approved version, the rollback path, and which actions need a person.
Done when: preflight checks have recorded results and the authorized actions are complete and confirmed in the target environment. Without approval, the agent stops before the first irreversible action.
Watch for: "deploy it" with no environment. Ask; never assume production.

```text
Prepare release 2.5.0 for staging following docs/release.md. Run the preflight checks and draft the changelog from commits since v2.4.0.
Stop before tagging, pushing, or running migrations, and show me the exact commands.
Report each check with its result and the rollback command.
```

## Operation

Must supply: the time window and time zone, impact, affected service, available read access, and actions that are off limits.
Done when: the timeline cites log or metric evidence, and containment is kept separate from the permanent fix.
Watch for: investigation prompts that silently allow changes in production.

```text
Investigate the checkout 5xx spike on 2026-03-02 between 14:00 and 14:40 UTC. Read-only access: logs and dashboards; change nothing in production.
Build a timeline with a source for each entry. Separate confirmed causes from hypotheses, and give the check that would settle each hypothesis.
Propose containment and a permanent fix separately, each with its risk. If the evidence is inconclusive, say so.
```

## Host Adjustments

Apply these outside the pasted prompt unless noted. Check the current vendor guide before relying on a model-specific behavior.

- Long autonomous run: put the outcome, its check, and one constraint into the host's goal feature if it has one (`/goal` in Claude Code and Codex).
- Reviewer or subagent: write the prompt to stand alone. Some hosts can fork the conversation into a subagent; do not use a fork for independent review.
- Rules that apply to every task: suggest `AGENTS.md` or `CLAUDE.md` instead of repeating them in each prompt.
- Prompts carried over from an older model: remove one legacy instruction at a time and compare results on the same tasks.
