# Evidence

Sources checked on 2026-12-29. Papers were read at abstract level only. Most measure bug fixing or code generation, so applying them to the Requirement, Design, Release, and Operation stages is inference. No source here tests this skill.

## Rules and Their Support

| Rule | Support | Limit |
| --- | --- | --- |
| Ground the prompt in the repository first | [CodeScout](https://arxiv.org/abs/2603.05744): exploring the codebase before rewriting the request improved SWE-bench Verified resolution by 20%, up to 27 more issues | Bug-fixing tasks only |
| Ask when a gap changes the result | [Ambig-SWE](https://arxiv.org/abs/2502.13069): interaction improved results on underspecified inputs by up to 74%, but models struggle to tell which inputs are underspecified. [Ask or Assume?](https://arxiv.org/abs/2603.26233): separating gap detection from coding reached a 69.40% resolve rate and beat a single agent | Simulated users |
| Ask few questions, only behavior-changing ones | [CONTRA](https://arxiv.org/abs/2610.01769): keeping only questions whose answers change program behavior gave the best F1 with all four agents tested. The limit of 3 questions is this skill's choice | One benchmark (ClarifyCodeBench) |
| Clarify while the prompt is being written | [Interactive Prompting Assistant](https://arxiv.org/abs/2611.35585): adding this to later clarification improved blocker response by 4.5-13.0 percentage points | Simulated authors, 100 tasks |
| Pass a sufficient draft through; avoid padding | [Under-specification study](https://arxiv.org/abs/2604.24712): removing detail had near-zero net effect on already rich tasks and sometimes helped by removing misleading cues | Exploratory; code generation, not repository work |
| Leave out repository overviews | [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988): context files did not generally raise success and added over 20% cost; overviews did not help, while specific instructions were followed | [Another study](https://arxiv.org/abs/2601.20404) associates AGENTS.md with 28.64% lower median runtime, so keep commands and unusual conventions |
| Give one check and a stopping point | [Termination Lag](https://arxiv.org/abs/2611.14960): agents kept working after a correct patch, and 1-8% of the time undid it | The paper measures the lag; it does not test this wording |
| Separate evidence from claims at each stage | [SDLC survey of coding agents](https://arxiv.org/abs/2612.11858): benchmarks give more direct evidence for tested outcomes than for process trustworthiness | Survey of 344 studies, not an experiment |

## Vendor Guidance

- [Claude Code best practices](https://code.claude.com/docs/en/best-practices): write down only what the agent cannot find, name the file and symptom, say what "fixed" looks like, and give it a check that returns pass or fail. Use hooks or permission rules where no exception is allowed. Tell a reviewer to skip style.
- [Claude prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices): prefer general instructions over prescribed steps and soften forceful wording that causes overtriggering. Self-check instructions help some models and cause over-verification on others, so follow the guide for the target model.
- [Codex prompting guide](https://github.com/openai/openai-cookbook/blob/main/examples/codex/prompting/README.md): start from what someone should see and what a test can check, state what must stay unchanged, and ask before editing if a missing decision changes visible behavior.
- [GPT-6.3 Astra guide](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra): remove broad style instructions one at a time and compare on the same tasks. For unattended work, define verification, require a check-in before substituting a different result, and finish what a blocker does not affect.

## Updating This Skill

Recheck the vendor pages when the target model changes. Change one rule at a time and run [the scenarios](../tests/scenarios.md) before and after.
