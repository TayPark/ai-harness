# Evidence

Sources checked on 2026-12-29. Papers were read at abstract level, and the figures for CodeScout, CONTRA, the under-specification study, Evaluating AGENTS.md, and Termination Lag were checked against the full text. Most measure bug fixing or code generation, so applying them to the Requirement, Design, Release, and Operation stages is inference. No source here tests this skill.

## Rules and Their Support

| Rule | Support | Limit |
| --- | --- | --- |
| Ground the prompt in the repository first | [CodeScout](https://arxiv.org/abs/2603.05744): its full pipeline (scoping, analysis, filtering, synthesis) improved SWE-bench Verified resolution by up to 20% relative, with up to 27 more issues in another configuration. In the ablation study the gains were 7.7-13.1% | Bug fixing only. The gain belongs to the whole pipeline |
| Keep only relevant repository facts | CodeScout's ablation: without relevance filtering, resolved issues fell from 125, 209, and 207 to 116, 190, and 190 across three models | The relevance test in `SKILL.md` is this skill's adaptation |
| Ask when a gap changes the result | [Ambig-SWE](https://arxiv.org/abs/2502.13069): interaction improved results on underspecified inputs by up to 74%, but models struggle to tell which inputs are underspecified. [Ask or Assume?](https://arxiv.org/abs/2603.26233): separating gap detection from coding reached a 69.40% resolve rate and beat a single agent | Simulated users |
| Ask few questions, only behavior-changing ones | [CONTRA](https://arxiv.org/abs/2610.01769): filtering by behavioral effect and then choosing each question from earlier answers gave the best F1 with all four agents tested | The method runs generated programs and allows five questions. Judging impact by reading and the limit of 3 are this skill's adaptations |
| Clarify while the prompt is being written | [Interactive Prompting Assistant](https://arxiv.org/abs/2611.35585): adding this to later clarification improved blocker response by 4.5-13.0 percentage points | Simulated authors, 100 tasks |
| Pass a sufficient draft through; avoid padding | [Under-specification study](https://arxiv.org/abs/2604.24712): removing detail had near-zero net effect on already rich tasks, because gains and losses on individual tasks cancelled out | It did not compare passing a prompt through with enhancing it; `PASS_THROUGH` is a design inference |
| Leave out repository overviews | [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988): generated context files added 20-23% average cost without a significant change in success. Developer-written files added at most 19% cost, with a 2.4% average gain that was not significant. Overviews did not help; specific instructions were followed | [Another study](https://arxiv.org/abs/2601.20404) associates AGENTS.md with 28.64% lower median runtime, so keep commands and unusual conventions |
| Name the checks and a stopping point | [Termination Lag](https://arxiv.org/abs/2611.14960): agents kept working after a correct patch, and 1-8% of the runs that reached one ended with an incorrect patch | The paper measures the lag; it does not say how many checks are best |
| Separate evidence from claims at each stage | [SDLC survey of coding agents](https://arxiv.org/abs/2612.11858): benchmarks give more direct evidence for tested outcomes than for process trustworthiness | Survey of 344 studies, not an experiment |

## Vendor Guidance

- [Claude Code best practices](https://code.claude.com/docs/en/best-practices): write down only what the agent cannot find, name the file and symptom, say what "fixed" looks like, and give it a check that returns pass or fail. Use hooks or permission rules where no exception is allowed. Tell a reviewer to skip style.
- [Claude prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices): prefer general instructions over prescribed steps and soften forceful wording that causes overtriggering. Self-check instructions help some models and cause over-verification on others, so follow the guide for the target model.
- [Codex prompting guide](https://github.com/openai/openai-cookbook/blob/main/examples/codex/prompting/README.md): start from what someone should see and what a test can check, state what must stay unchanged, and ask before editing if a missing decision changes visible behavior.
- [GPT-6.3 Astra guide](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra): remove broad style instructions one at a time and compare on the same tasks. For unattended work, define verification, require a check-in before substituting a different result, and finish what a blocker does not affect.

## Updating This Skill

Recheck the vendor pages when the target model changes. Change one rule at a time and run [the scenarios](../tests/scenarios.md) before and after.
