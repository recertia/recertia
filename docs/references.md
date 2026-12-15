# References

Literature this design draws on, and — more usefully — where it **contradicted** an earlier
draft and forced a change.

Two honesty notes. First, the architecture was designed before this survey was run, so the
citations below are post-hoc grounding rather than provenance; where the evidence disagreed with
the design, the design changed (§1). Second, verification status is marked per entry, because
several 2026 entries were read through a citing paper's bibliography rather than fetched
directly: **[F]** = primary source fetched and read, **[B]** = citation taken from a fetched
paper's bibliography and not independently verified, and **[F, practitioner]** = non-academic
source read directly, carrying no measurements of its own and weighted as argument rather than
evidence.

## 1. Findings that changed the design

### 1.1 Self-authored skills showed no benefit; curation was the bottleneck

> "human-curated skills deliver +16.2pp over a no-skill baseline, while LLM-self-generated
> skills deliver +0.0pp"

— **SkillsBench: Benchmarking how well agent skills work across diverse tasks**, Li et al.,
arXiv:2602.12670, 2026 **[B]**

This is the most important result for us, because a naive reading says the entire premise of
this system does not work. The reframing comes from:

> "The bottleneck, across two dozen surveyed systems, is not the author but the librarian:
> lifecycle management (versioning, conflict detection, deprecation) is 'largely neglected'."

— **Ratchet: A Minimal Hygiene Recipe for Self-Evolving LLM Agents**, arXiv:2605.22148, 2026
**[F]**

Ratchet holds the author fixed (frozen model, no weight updates) and varies **only** lifecycle
management, lifting held-out pass@1 on MBPP+ hard-100 from 0.258 to a late-window 0.584
(+0.328 ± 0.018 rolling-mean gain across 100 rounds and 3 seeds), with a no-skill control at
+0.002 ± 0.005. The same recipe transfers to an agentic solver on SWE-bench Verified (+0.22 peak
lift). It names the failure mode **library drift**: silent degradation of a library's effective
quality through unchecked growth, redundancy, or premature pruning.

**Changes made:** bounded active cap and contribution-score retirement
([ADR-0006](adr/0006-bounded-library-and-retirement.md)); `curation` provenance with a higher
evidence bar for self-distilled skills than for human-authored or human-artifact-mined ones;
the Miner promoted from cold-start convenience to a primary source of library quality.

### 1.2 Premature pruning is worse than no library at all

Ratchet's ablation A4 (harsh retirement: evidence floor lowered to 20 trials, threshold
tightened to 0) posts **−0.019 ± 0.010** — *below* the no-skill floor. Retirement and the
authoring prior are load-bearing; explicit deduplication is subsumed by the authoring prior at
their scale.

**Changes made:** the earlier `min_trust = 0.4` filter after only 3 applications was a textbook
harsh-retirement setting, so demotion now requires an evidence floor of 30 trials and a loose
threshold, and low-evidence skills are score-demoted rather than dropped. Deduplication was
downgraded from a primary Curator mechanism to a secondary one.

### 1.3 An authoring prior is the single most valuable component

Ablation A3 (removing the meta-skill authoring prior from the synthesiser) costs **−0.141**,
retaining only 57% of the gain — the largest single-component effect measured.

**Change made:** the authoring prior moved from M7 (correction mining) into M3, so the distiller
has explicit, versioned authoring guidance from the moment it first writes a skill.

### 1.4 Skills synthesised from failures, not successes

Ratchet synthesises skills from *failure clusters*, making them pitfall-oriented, and connects
this to the guardrails result below. Our design distilled only from successes and kept failures
merely as retrievable dead ends.

> "Do agent rules shape or distort? Guardrails beat guidance in coding agents"

— Zhang et al., arXiv:2604.11088, 2026 **[B]**

**Change made:** a second distillation path that authors skills from recurring failure clusters,
and a preference for pitfall-shaped `failure_modes` content over aspirational step prose.

### 1.5 Flat retrieval degrades at modest library size

> "flat retrieval can degrade in the moderate-library-size regime, often around tens to hundreds
> of skills"

— **Dynamic Agent Skills: A Lifecycle Survey and Taxonomy of Evolving Skill Libraries**,
arXiv:2607.10113, 2026 **[F]** (124-paper audit, 2023–2026)

The same survey finds verifier quality materially affects skill-aware RL, and that current
benchmarks under-report library trajectories, usage-utility gaps, and safety surfaces.

**Confirmed rather than changed:** `retrieval_decay` as an early-warning metric, composition and
Curator abstraction as the response, criteria integrity as load-bearing, and `library_yield`
plus `causal_lift` as the reported-trajectory metrics the survey says are missing.

### 1.6 A non-divergence floor requires finite cap and threshold

Ratchet's Proposition 1: with a bounded active cap `C`, retirement threshold `τ`, and evidence
floor `N_min`, expected eval pass@1 is lower-bounded by `E[p0] − (τ + ε) − Cδ`. Systems with
unbounded `C` and no `τ` "have no finite analogue: the bound collapses."

**Change made:** finiteness of cap and threshold is now a structural invariant (T3), and the
floor property is stated as a design goal rather than an aspiration.

### 1.7 Graph execution: fake edges, verifier isolation, hidden edges, silent merges

> **"Graph Engineering explained: what it is, when to use it and when not to"** — Anatoli Kopadze,
> X long-form article, 24 July 2026,
> [x.com/AnatoliKopadze/status/2080668775796314331](https://x.com/AnatoliKopadze/status/2080668775796314331)
> **[F, practitioner]**

A practitioner explainer rather than research: no citations, no measurements of its own, and a
promotional close. Weighted accordingly — but it names four execution problems the design either
had or had solved only partially, and the reasoning behind each survives scrutiny independent of
the source.

Section numbers in the right-hand column refer to the [specifications index](specifications.md).

| Claim | Our response |
| --- | --- |
| The **fake-edge test**: a dependency is real only if the later step consumes the earlier one's output; steps ordered by habit serialise for nothing | Skill step edges are derived from typed `input_bindings` onto named predecessor `outputs`, so independent steps run concurrently and free-floating `depends_on` cannot be authored (§26.1) |
| Fan-out for **decomposition** — split, reduce, synthesise — is distinct from racing strategies | Added `decomposition` branches alongside the existing `portfolio` kind, with all-must-complete join semantics (§18) |
| **A worker and its verifier must never share a context**, or the check is agreement in a different font | `judge` criteria now require `fresh_context`, and the producing model instance may not score its own artifact (§26.3) |
| **Split the checking three ways** — correct, current, is the source real — since different lenses catch what identical ones miss | Multiple `judge` criteria must use distinct `lens` values (§26.3) |
| **Hidden edges**: two steps look independent while sharing a file, lock, or rate-limited API | Declared resource claims; overlapping `write`/`exclusive` claims forbid concurrency regardless of workspace isolation (§26.2) |
| **Silent node failure**: in a graph one dead branch can vanish into a result that looks complete | Merge audits recording expected against received, failing on gaps for decomposition joins (§26.4) |
| **Context collapse**: feeding a large raw fan-in into one synthesis exhausts the window | Layered fan-in — batch, summarise, combine — with deterministic code reduction where mechanical (§26.4) |
| **Anchors**: topology does not buy truth; verification needs facts that cannot argue back, and rules an optimiser would weaken must be frozen | Independent corroboration of two decisions already made: the non-`judge` criterion requirement (ADR-0003) and the T3 boundary (ADR-0005). No change |

Its framing that graphs supersede loops is timeline commentary and was ignored; a graph of loops
is still loops. Its cost illustration is worth recording, though: the Bun runtime rewrite it cites
ran roughly 50 workflows at up to 64 concurrent agents for about $165,000 in usage, with human
supervision throughout — which is the scale at which our budget and approval controls stop being
theoretical.

### 1.8 A biased judge silently disables retirement

> "A biased judge does not merely add noise; it *silently switches off the curator*."

— **The Blind Curator: How a Biased Judge Silently Disables Skill Retirement in Self-Evolving
Agents**, Zhang et al., arXiv:2607.07436, 2026 **[B]** (applicability score 10 in the preprint
survey; not previously cited here)

Ratchet's floor property assumes an unbiased reward. On reference-free tasks the reward is an
LLM judge, and that assumption fails. The paper's corrupted-reward analysis and behavioral study
show that *symmetric* noise leaves contribution-based retirement intact, but **false-pass bias**
— failures scored as passes — disables it past a sharp threshold that more data cannot cross.
The system still looks healthy: contribution stays high, the active set looks curated, and the
library drifts below the no-skill floor with nobody watching, because the mechanism that was
supposed to notice has been switched off.

**Change made:** contribution estimates (§24.2) are computed from required non-`judge`
criteria only, on the per-skill shadow-versus-suppression contrast — not by subtracting a
class control baseline from a selected skill. A skill whose only required criteria are
model-scored has `contribution = null` and MUST NOT be retired (or protected from retirement)
on contribution grounds — the same honesty rule that applies when either randomization arm
lacks observations. Judge isolation (§26.3) remains necessary but is no longer treated as
sufficient: an isolated judge that is still false-pass-biased would disable the curator just
as quietly.

### 1.9 Trajectory events are the missing measurement substrate — without weight updates

> Current agentic online RL systems lack "(i) a standardized Agent Trajectory Data Protocol
> (ATDP) that carries RL learning signals at step granularity across heterogeneous agent
> paradigms, (ii) an enterprise-grade data proxy that converts real workloads into governed
> learning substrates, and (iii) a unified agent evolution control plane that can automatically
> decide when and how to update policy weights or evolve in-context harnesses based on
> trajectory statistics."

— **Next-Generation Agentic Reinforcement Learning Systems Enable Self-Evolving Agents**,
Yan et al., arXiv:2607.01120, 2026 **[F]**

The paper's diagnosis of the trajectory gap is the useful part for us. Causal lift and
run-start ablation answer treatment-versus-control at admission time; they cannot answer
whether a *library change* would have altered outcomes on traffic already observed.
`RunState` is a live state object, not a decision event stream, and the memory ledger
records only storage mutations. That left contribution retirement and Curator proposals
without offline counterfactual evidence.

**Changes made:** ADR-0011 introduces an append-only decision-level trajectory event stream
(engine-emitted, not node-written) and offline replay under a candidate `WorldState`
(`retrieval_only` first; `validate_only` / gated `full_execution` as extensions). Replay packs
are additive Curator evidence; golden gates remain mandatory for promote-to-approved.

**What we deliberately did not take:** AReaL2.0's agent-oriented online RL loop for policy
weight updates, multi-tenant data proxies, and multi-surface evolution control planes remain
out of scope (ADR-0005). The adaptation is scaffolding-only and non-parametric: trajectories
measure and support library hygiene; they do not train weights.

### 1.10 Strategy lock-in is already encoded — confirming, not changing

> "What agents lack is neither experience, guidance, nor reasoning compute, but a
> mechanism for spontaneously reevaluating their strategy during execution."

— **What is Missing from AI Post-Training AI: An Empirical Analysis**, Lim, Huang, Peng,
Lu, Cong, Zhang, Sun, and Lin, arXiv:2608.19072, 19 August 2026 **[F]**

The paper separates *execution-level* capability (iterate inside a chosen training
strategy) from *strategy-level* capability (revise the high-level plan as evidence
accumulates). Across 1,338 PostTrainBench trajectories, strategy is locked in before the
first training run; remaining budget is local adjustment. Experience scaffolds lift
execution (+12.6 GSM8K, +40.8 HumanEval) but leave strategy static. Human guidance
redirects the *initial* strategy, then erodes once training starts. Extra inference
compute helps easy tasks and plateaus on hard ones.

**Confirmed rather than changed.** Recertia already encodes that split. [`plan`](../src/recertia/nodes/plan.py)
chooses `apply` / `adapt` / `scratch` / `portfolio` / `decomposition` / `abstain` once.
[`evolve`](../src/recertia/nodes/evolve.py) is class-gated local repair: only `plan` and
`retrieval` failure classes switch strategy; `environment` / `tool` / `execution` /
`merge` keep it. A Practice-published `PatchTemplate` apply is O(1) and does not change
strategy ([ADR-0015](adr/0015-improvement-plane-search.md)). Strategy-level search (HEX)
is Practice-only, offline, default-off — the paper's "experience scaffold" result is why
HEX was not put on the task graph. Full take/decline in [§12](#12-attached-papers-reviewed-for-applicability-2026-08-23).

**What we deliberately did not take:** PostTrainBench's object is weight updates of
another LLM. Recertia's explicit non-goal remains "no model weight training"
([overview](architecture/overview.md) §1). No 16th `replan` node. No new assumption —
`strategy_change_rate` is unscheduled telemetry, not a remaining-work item.

### 1.11 Phantom Gains: every transition statistic needs a measured null — confirming, not changing

> "Transition-level auditing therefore requires a separately measured null for every
> statistic it reports."

— **Phantom Gains: Auditing Self-Improvement Against a Measured Null**, Xu, Yan, Chen,
and Kechadi, arXiv:2608.20290, 20 August 2026 **[F]**

Item-level "learned / corrupted" ledgers are differences of two noisy estimates. Auditing
three rounds of LoRA self-training against a frozen copy pushed through the identical
pipeline, the authors isolate seven measurement failures, each of which **inverts a
reported finding** when its control is absent. A single greedy decode manufactures
capability changes on an untrained model (largely an inference-batching artifact). The
expansion statistic that separates acquisition from sharpening assigns that same frozen
model a rate of 0.280; the obvious threshold repair still has a non-zero measured null.
The repair is a per-problem exact test against a pooled baseline under FDR, which detects
nothing on held-out replicates. Applied to matched arms, external distillation improves
problems the base model rarely reaches; three self-training arms do not, and self-training
corrupts baseline-solved problems well above the measured floor.

**Confirmed rather than changed.** Recertia already refuses "the score went up": Wilson
intervals, `not established`, the ablation arm, and contribution from non-`judge`
criteria only ([§1.8](#18-a-biased-judge-silently-disables-retirement), ADR-0003). This
paper is the item-level version of that honesty. It supports RW-M2 / `a1` reporting:
multi-run lift, order stress, and not treating a single greedy pass as a state. Full
take/decline in [§13](#13-five-day-arxiv-scan-2026-08-18-to-2026-08-23).

**What we deliberately did not take:** the object they audit is LoRA self-training — a
Recertia non-goal. No weight-update loop. No remaining-work item for a transition ledger;
`route_log` already records per-run outcomes. A per-task ledger against the control arm
is unscheduled telemetry.

### 1.12 Skill-set packing under a token budget is retrieve-time, not a new node — not implemented

> Loading reusable skill documents into a bounded context window is now the primary way
> LLM agents acquire task-specific capabilities, which makes skill selection a first-order
> determinant of task performance and token cost.

— **Optimal Skill Selection for LLM Agents with Provable Bicriteria Guarantees**, Chen,
Chen, Wang, Li, and Huang, arXiv:2608.19993, 20 August 2026 **[F]**

Independent top-*k* / greedy packing ignores complementarity, redundancy, and context
tax. The authors maximize monotone-submodular benefit minus a linear length penalty
under a hard token budget; **Best Prefix Selection (BPS)** is a polynomial bicriteria
\((1-1/e, 1)\) guarantee. On a contamination-controlled BigCodeBench-style coding setup:
**0.73** task success vs **0.20–0.52** for released routers, retrievers, and the
executor's own selection, on **28% fewer tokens**. Wrong or extra skills can drop
success **below** the no-skill baseline.

**What this does not change today.** Recertia's bounded active set (ADR-0006) is
*library* capacity, not *prompt* capacity. `retrieve` still returns a federated bundle
behind a score floor. BPS is scaffolding (frozen executor, no weight updates, coding
domain) and would live **inside** the existing `retrieve` node as a packer — not a 16th
node, and not a learned ranker, which is in scope only as a candidate arm against the pinned `rule_based@v1` control (ADR-0024). Fit the
benefit from Recertia's own pass/fail traces before claiming lift. Full take/decline in
[§13](#13-five-day-arxiv-scan-2026-08-18-to-2026-08-23).

**What we deliberately did not take:** implementing BPS in this change; growing the
installed library because "selection is now optimal"; fitting a capability model from
live traffic without the ablation firewall.

## 2. Skill libraries and lifecycle management

| Work | Relevance |
| --- | --- |
| **Voyager: An Open-Ended Embodied Agent with LLMs**, Wang et al., arXiv:2305.16291, 2023 **[F]** | The origin of this architecture pattern: ever-growing skill library of verified executable code, automatic curriculum, self-verification, compositional skills, retrieval by description embedding, no fine-tuning |
| **MUSE-Autoskill: Self-Evolving Agents via Skill Creation, Memory, Management, and Evaluation**, arXiv:2605.27366, 2026 **[F]** | Five-stage skill lifecycle; per-skill memory accumulating known failure modes and input quirks — close kin to our `failure_modes` plus affordance plane |
| **Experience Compression Spectrum: Unifying Memory, Skills, and Rules in LLM Agents**, Zhang et al., arXiv:2604.15877, 2026 **[B]** | L0 raw traces → L1 episodic → L2 procedural → L3 declarative rules; independent support for plural memory (ADR-0002) |
| **Trace2Skill: Parallel Inductive Skill Distillation**, Ni et al., arXiv:2603.25158, 2026 **[B]** | Distillation from execution traces with a pruning/merging gate |
| **AutoSkill: Experience-Driven Lifelong Learning via Skill Self-Evolution**, arXiv:2603.01145, 2026 **[B]** | Skill self-evolution lifecycle |
| **SkillRL: Evolving Agents via Recursive Skill-Augmented RL**, arXiv:2602.08234, 2026 **[B]** | Skill-augmented RL; relevant to the deferred policy-learning line |
| **CASCADE: Cumulative Agentic Skill Creation**, Huang et al., arXiv:2512.23880, 2025 **[B]** | Autonomous skill development and evolution |
| **Self-Evolving LLM Agents through an Experience-Driven Lifecycle**, Wu et al., arXiv:2510.16079, 2025 **[B]** | Lifecycle framing of experience accumulation |
| **Self-Improvements in Modern Agentic Systems** — [survey hub](https://selfimproving-agent.github.io/) **[F]** | Taxonomy separating foundation-model improvement from scaffolding improvement (~166 scaffolding papers); our design is entirely in the scaffolding branch |
| **Break It Down, Pass It On: Cross-Task Skill Transfer in LLM Agents**, Feng, Bijoy, Balasubramanian, and Zhou, arXiv:2608.20274, 2026 **[F]** | Task-level induced skills often fall *below* the no-memory baseline; subtask-level skills raise it. Text transfers better than code. Skill utility (specificity × abstractness) predicts transfer before a new run. Confirms pitfall/subtask-shaped `failure_modes` and a possible advisory retrieve pre-filter — not a new node. See [§13](#13-five-day-arxiv-scan-2026-08-18-to-2026-08-23) |
| **SkillForge: Self-Distilling Agents for Project-Specific Issue Resolution**, Chen, Li, Gu, Shi, and Guan, arXiv:2608.18933, 2026 **[F]** | Synthesizes project issues from test-covered core functions, then distills entity-grounded skills. SWE-bench Verified +5.6–5.8pp over Mini-SWE-Agent. Repo-chore cousin of Miner + Practice; do not add a synthetic-issue generator until Practice conversion is a measured number |
| **Optimal Skill Selection for LLM Agents with Provable Bicriteria Guarantees**, Chen, Chen, Wang, Li, and Huang, arXiv:2608.19993, 2026 **[F]** | Set-level packing under a token budget with a bicriteria guarantee; bad extras can beat the empty-bundle control the wrong way. Retrieve-time packer candidate; not implemented. See [§1.12](#112-skill-set-packing-under-a-token-budget-is-retrieve-time-not-a-new-node--not-implemented) |
| **Recursive Experiential–Working Memory Evolution for Long-Horizon Agent Harnesses** (Recuris), Yu, Wu, Yin, Chen, Zhao, Wang, Yan, and Yang, arXiv:2608.24876, 25 August 2026 **[F]** | Closest published sibling: frozen model, fixed Meta-Agent, gated patches to experiential skills, working-memory spec, invocation policy, and checkers. Cite; do not reshape T3. See [§14](#14-recuris-2026-08-26--cite-do-not-reshape-t3) |
| **RACE: Rule-evolving Agentic Context Engineering**, Zihao Chen, Xiangyue Zhao, and Peilin Zhao, arXiv:2612.03366, 2026 **[F]** | Gives each playbook rule a versioned record and an empirically estimated leave-out utility, with a lower confidence bound shown to the curator, on a frozen agent. Independent confirmation of contribution-score retirement with an interval (ADR-0006, ADR-0016) and of versioned records with lineage (ADR-0007). Declined: the admission gate that keeps an edit when the same training example scores higher after it (in-sample, one example), the "keep it if the score went up" pattern in [§15.3](#153-pace-score-9--confirm) and [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing); bandit-chosen leave-out targeting would change the T3 ablation sampler and is not adopted. The paper's numbers are its own, not Recertia results |
| **EvoSkillQA: Failure-Driven, Regression-Gated Evolution of Web Question Answering Skill Libraries**, Wei Yuan, Luoxuan Weng, Qianghuai Jia, Feng Gu, Longyue Wang, Weihua Luo, arXiv:2612.13341, 2026 **[F]** | "A failure may trigger a change proposal but cannot authorize admission": a candidate library version is admitted only after replay over target, unseen-family, historical, cluster-adjacent and general cases, and unresolved failures go to human review. Independent confirmation of propose-anything, promote-nothing (ADR-0004) and of the standing acceptance suite in [§15.1](#151-falsifiable-release-gates-score-9--confirm). Replaying cluster-adjacent (neighbor) goldens at the golden gate is not adopted. The library has per-section size budgets but no global active cap (ADR-0006). Proprietary data; the paper's numbers are its own |
| **Self-Regression-Test: Persistent Behavioral Contracts for Skill-Evolving Agents**, Xinjian Yi, Rui Qian, Xutao Mao, Yingbo Zhou, Boxue Yang, Junming Liu, Jiulin Cai, Zhisheng Chen, Jingyu Sun, Yu Li, and Yuhe Wu, arXiv:2611.36802, 2026 **[F]** | Attaches to each skill a versioned regression suite built once from its past trajectories and frozen during each proposal–repair cycle; the paper attributes the gain to the persistence of the tests rather than to extra verification. Independent support for versioned criteria (ADR-0003) and the golden gate. Declined: automatic suite refresh, predicate retirement, direct admission of new skills without tests, and LLM-judge predicates that gate admission. Frozen, human-written trace predicates are noted only; they are not part of the golden gate. The paper's numbers are its own |
| **DxSkill: How Feedback Shapes Clinical Agents' Learning from Experience**, Jiawei Xu, Yiming Xiong, Yining Wu, Jinrui Fang, Eunseo Kang, Yan Han, Peihao Wang, Pan Li, and Ying Ding, arXiv:2612.20113, 2026 **[F]** | On a frozen agent, the paper finds that outcome feedback is needed before a skill is revised, that a higher count of accepted updates is not evidence of learning, and that a single transient tool error can leave a "do not retry" rule that later causes a regression. Kin to failure-derived skills ([§1.4](#14-skills-synthesised-from-failures-not-successes)) and to the higher evidence bar for self-distilled skills ([§1.1](#11-self-authored-skills-showed-no-benefit-curation-was-the-bottleneck)). Declined: ungated acceptance of revisions, reflection with no outcome signal, and the rankings among feedback conditions reported without intervals. The paper's numbers are its own |

### 2.1 Improvement-plane search and packaging (ADR-0015)

These informed [ADR-0015](adr/0015-improvement-plane-search.md). Mechanisms were kept;
placement on the *task* graph was declined (T3 topology, default `max_attempts`, Phase-2
measurement first).

| Work | What we took | What we declined |
| --- | --- | --- |
| **How We Built Our Multi-Agent Research System**, Anthropic, MLSys 2026 **[F]** | Bounded investigation loop; deterministic control signals | A 16th `align_skills` node or in-run tree search |
| **A Survey of Agent Memory in the Second Half**, TMLR 2026, [arXiv:2602.06052](https://arxiv.org/abs/2602.06052) **[F]** | Plural memory planes; authoring vs application identity | Collapsing application sessions onto the immutable version |
| **SkillHEX / SkillProx / SkillAligner** (skill-library search and alignment line) **[B]** | Practice-only HEX; O(1) `PatchTemplate` apply in `evolve` | PUCT / hypothesis trees on `RunState` |
| **Feedback Dynamics; PoisonedEvolution** **[B]** | Async lineage revoke from quarantined authoring sources | Inline revoke on `record_dead_end` |
| **Packaging-lint study (~138K skills)** **[B]** | Deterministic packaging rules + `lint_content_hash` skip | Happy-path LLM lint; R1.3 as a hard error before seeds/miner are clean |
| **Token-Efficient Agent Skill Evolution via Adaptive Experience Selection and Empirical Convergence**, Wenzhe Zhang, Jiaxin Qi, Jiaying Li, Baisheng Lai, and Jianqiang Huang, arXiv:2612.20695, 2026 **[F]** | Hypothesis-driven selection of practice tasks, as a candidate ordering idea for Practice; resetting the first-attempt window after a change, as measurement hygiene | Keeping an edit after one source-task rerun; the same-model judge for edits; the two-window stop rule as convergence or quality evidence; the token-savings figures |

HEX and unit-level compress stay default-off until `practice_conversion` and a weekly lift
interval are numbers.

## 3. Memory and experiential learning

| Work | Relevance |
| --- | --- |
| **Reflexion: Language Agents with Verbal Reinforcement Learning**, Shinn et al., NeurIPS 2023 **[B]** | Self-reflection from failure feedback; the L0 anchor of the compression spectrum |
| **MemGPT: Towards LLMs as Operating Systems**, Packer et al., arXiv:2310.08560, 2023 **[B]** | Explicit memory management; L1 anchor |
| **Generative Agents: Interactive Simulacra of Human Behavior**, Park et al., UIST 2023 **[B]** | Episodic memory with reflection and retrieval scoring — closest prior art to our episodic plane |
| **ExpeL: LLM Agents Are Experiential Learners**, Zhao et al., AAAI 2024 **[B]** | Cross-task insight extraction without weight updates |
| **AutoManual: Generating Instruction Manuals by LLM Agents**, Chen et al., NeurIPS 2024 **[B]** | Rule/manual induction from interaction; kin to our semantic plane |
| **Agent Workflow Memory**, Wang et al., arXiv:2409.07429, 2024 **[B]** | Reusable workflows induced from experience; kin to composite skills |
| **MemTrapBench: Benchmarking Cognitive Traps in LLM Memory Use**, Wang et al., arXiv:2608.20202, 2026 **[F]** | Faithfully stored, semantically relevant memories can still distort reasoning (fixation, belief distortion); all evaluated memory stacks lost >10pp vs no-memory. Independent support for the empty-bundle floor and Zhao faithfulness tests. AdaptiveMem is a prompt, not a new plane |
| **B-MEM: Belief-Grounded Procedural Knowledge Use for LLM Agents**, Minsung Kim, Nakyeong Yang, Kang-il Lee, Seunghyun Yoon, Minbeom Kim, and Kyomin Jung, arXiv:2612.16400, 2026 **[F]** | At inference time, an explicit natural-language belief state is used to judge each retrieved skill's applicability and utility, and skill content is retained, modified or omitted before use. Recertia checks applicability at retrieval with deterministic preconditions; the paper adds a use-time, state-conditioned angle on skill selection ([§1.12](#112-skill-set-packing-under-a-token-budget-is-retrieve-time-not-a-new-node--not-implemented) treats selection as a retrieve-time decision). Declined: the supervised and RL weight-training arm. Any adapted skill text is use-time only and is never stored as a skill version. The paper's numbers are its own |
| **Forth-and-Back: Experiential Learning for Self-Evolving Agents through Back-Propagated Failure Attribution**, Jiaxi Li, Huaqin Zhao, Zhisheng Qi, Haowen Xu, Bing He, Zhongzhi Li, Ninghao Liu, Yu Wang, and Jin Lu, arXiv:2612.12383, 2026 **[F]** | Traces each terminal failure backward step by step to its earliest attributable step, then repairs a defective skill, records skill-misuse guidance, or turns a primitive-action failure into reusable guidance. Confirms skills synthesised from failures ([§1.4](#14-skills-synthesised-from-failures-not-successes)) and adds step-level localisation as an offline attribution reference. Declined: the test-stream results as held-out evidence (the evaluator's outcome on each test task feeds later test tasks), and skill replacement admitted on syntactic validity only. The experience set grows without a cap. The paper's numbers are its own |
| **ADMIT: Support-Gated Memory-Write Admission for Document QA Agents**, Joongmin Shin, Gyuho Shim, Hyeonseok Moon, and Jaehyung Seo, arXiv:2612.18217, 2026 **[F]** | Treats showing an answer and storing its value for reuse as separate decisions: a cheap, model-free check admits a value to reusable memory only if it appears in the exact text the reader was given, while a withheld answer stays visible to the user as unverified. Also cited for its matched random-withholding control. Declined: treating a lexical pass as verification or as grounds to raise trust, and the paper's zero-contamination figure as evidence of correct memory (planted distractors can pass the lexical check). The paper's numbers are its own |
| **HarnessKG: Evolving Hypergraph Memory for LLM Context Engineering**, João Viterbo Vieira, José P. Carvalho, and A. Pedro Aguiar, arXiv:2612.19018, 2026 **[F]** | Cited narrowly: external memory structured as a hypergraph is searched and selected against a frozen executor, with deterministic, size-capped compilation; and any memory-search claim needs a budget-matched best-of-N control and a content-identical flat-rendering counterfactual. Declined: the admission ladder that lets ties climb, the online variant that applies every revision without validation, builder additions drawn from pretrained knowledge without a recorded source, and an agentic builder with shell access. The paper's numbers are its own |

## 4. Self-improving scaffolding and optimisation

| Work | Relevance |
| --- | --- |
| **DSPy**, Khattab et al., arXiv:2310.03714, 2023 **[B]** | Compiling declarative LM pipelines into self-improving programs; the T2 tier is this idea, governed |
| **Large Language Models as Optimizers (OPRO)**, Yang et al., ICLR 2024 **[B]** | Prompt optimisation as search; relevant to the deferred learned-ranker line |
| **TextGrad**, Yuksekgonul et al., arXiv:2406.07496, 2024 **[B]** | Textual "differentiation" for scaffolding improvement |
| **Self-Refine**, Madaan et al., NeurIPS 2023 **[B]** | Iterative self-feedback; the inner revise loop, with our addition that the checker is not the author |
| **ReAct**, Yao et al., ICLR 2023 **[B]** | Interleaved reasoning and acting; the solver's basic shape |
| **Rethinking Search Agents Beyond Weights: Harness Evolution via Recursive Self-Improvement** (SearchEvo), Xikai Liu, Chunyang Li, Yingxin Li, Kaiyu Jiang, Bin Wen, and Tingting Gao, arXiv:2612.15230, 2026 **[F]** | Separates locked evaluation layers (sandbox, zero-cache gateway, version-pinned judge) that the optimizer cannot modify from evolvable execution layers, and evolves only on a practice split so that gains are checked on a sealed split. Independent confirmation of the T3 boundary (ADR-0005) and the eval firewall (ADR-0004) for harness self-improvement with frozen weights. Declined: the judge from the same model family as a backbone, the accept rule that keeps a change which "holds score", and stall escalation that lets the optimizer write loop-control code. The paper's numbers are its own |
| **ASSAY: Testing Harness Edits Where the Agent Fails**, Yang Meng, Jiachun Li, Qizheng Zhang, Zhenya Liu, Zhuokai Zhao, and Yuxin Chen, arXiv:2612.17171, 2026 **[F]** | **Not the ASSAY cited in [§15.2](#152-assay-score-9--confirm)** (arXiv:2606.15390), which is a different paper on per-task skill masking. This paper argues that whole-run outcomes can credit a harness edit that never fired, locates states where passing and failing runs of the same task diverge, and tests an edit with paired on/off continuations from the same replayed state. Related to offline replay as additive evidence (ADR-0011, [§1.9](#19-trajectory-events-are-the-missing-measurement-substrate--without-weight-updates)); `full_execution` replay is currently always skipped. Declined: the Bayesian admission rule, which tests average net gain and accepts per-state regressions, and block/guard/rewrite edits of the pending action. The paper's numbers are its own |
| **Intervened partial replay for multi-turn agent trajectory repair**, Hanav Modasiya, R. Patrick Xian, Ahmed Alaa, and Reza Abbasi-Asl, arXiv:2612.17271, 2026 **[F]** | Cited narrowly: a failed multi-turn transcript is traced back to a failure turn, a short instruction is inserted there, and the run resumes from that turn (partial replay), compared against a partial-reroll control that resumes from the same point without an instruction. Related to replay as additive evidence (ADR-0011, [§1.9](#19-trajectory-events-are-the-missing-measurement-substrate--without-weight-updates)). Declined: oracle-selected best-of-N success rates as evidence of improvement, a runtime intervenor agent that edits a live trajectory (T3 topology; ADR-0015), the same-model judge, and the test-time-training use of repair data. The paper's numbers are its own |
| **StackEvolve: Autonomous Optimization of AI Systems with Coding Agents**, Haoyu Zheng, Zhengyu Chen, Huaisheng Zhu, Teng Xiao, Jingang Wang, and Wenqiao Zhang, arXiv:2612.16914, 2026 **[F]** | Treats every patch as untrusted until it passes a small frozen verification core that agents cannot touch: static checks, order-balanced paired benchmarking against the exact parent with fixed work denominators, evidence-only isolated review, and periodic post-merge whole-step checks with batch rollback. Confirms frozen measurement outside the agent's reach (ADR-0005) and the standing invariants in [§15.1](#151-falsifiable-release-gates-score-9--confirm). Declined: a noise prior re-estimated from recent proposals as a promotion statistic, a reviewer on the same model as the worker, an unbounded knowledge base, gate hardening not written by a human, and training agents on evolution trajectories. A post-promotion whole-library re-run with rollback is not adopted. The paper's numbers are its own |

## 5. Evaluation, measurement, and background

| Work | Relevance |
| --- | --- |
| **SWE-bench**, Jimenez et al., ICLR 2024 **[B]** | Repository-task benchmark; the natural external eval for our first domain |
| **EvalPlus / MBPP+**, Liu et al., NeurIPS 2023 **[B]** | Rigorous code-correctness evaluation; the substrate for Ratchet's result |
| **Judging LLM-as-a-Judge with MT-Bench**, Zheng et al., NeurIPS 2023 **[B]** | Limits of model-scored evaluation; why `judge` criteria never gate promotion alone |
| **Overcoming Catastrophic Forgetting**, Kirkpatrick et al., PNAS 2017 **[B]** | Why external memory avoids the forgetting problem parametric learning has |
| **Retrieval-Augmented Generation**, Lewis et al., NeurIPS 2020 **[B]** | The retrieval substrate |
| **The Bitter Lesson**, Sutton, 2019 **[B]** | The standing argument against elaborate hand-built scaffolding; the reason `architecture/overview.md` defers parametric learning rather than dismissing it |
| **Next-Generation Agentic Reinforcement Learning Systems Enable Self-Evolving Agents**, Yan et al., arXiv:2607.01120, 2026 **[F]** | ATDP / trajectory substrate for step-granular learning signals and offline replay; informed ADR-0011. Weight-update loop and evolution control plane rejected (ADR-0005); scaffolding-only adaptation only |
| **On the Fragility of Self-Improving Agents: Variance, Task Order, and Underspecification**, Ye et al., arXiv:2608.18066, 2026 **[F]** | Memory-based self-improvers amplify evaluation variance (71% of cases) and degrade under shuffled task order; underspecification produces inapplicable memories. Directly supports multi-run lift reporting, order stress-tests, stronger criteria/env specification at distillation, and pre-promotion filtering |
| **Phantom Gains: Auditing Self-Improvement Against a Measured Null**, Xu, Yan, Chen, and Kechadi, arXiv:2608.20290, 2026 **[F]** | Item-level learned/corrupted ledgers invert findings without a measured null; greedy+batching manufactures transitions on a frozen model. Confirms Wilson / `not established` / ablation-arm honesty at transition grain. See [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing) |
| **Large Language Model Agents Are Not Always Faithful Self-Evolvers**, Zhao et al., arXiv:2601.22436, 2026 **[F]** | Causal interventions show agents depend on raw experience but frequently ignore or misinterpret condensed experience. Supports faithfulness tests on retrieved skills via trajectory events, more specific/actionable skill content, and uncertainty-gated retrieval |
| **Building Multi-Agent Systems: When and How to Use Them**, Morgan et al., ICIS 2025 **[F]** | Practical decision checklist (context overflow, specialization, parallelism, high risk, maintainability). Supports keeping single-agent default and using structured handoffs / local-context protection only if measurement shows a clear ceiling |
| **From LLM Inference to Agentic Workloads: Characterization and Implications for Serving Systems**, Chang et al., arXiv:2608.15127, 2026 **[F]** | Six properties of agentic workloads; sandbox working-set peaks ~28 GB; idle intervals of minutes–hours; state offloading 4.6× on *held-live* sandboxes; tool-result caching cut redundant search 35.2%. Recertia containers are `--rm` / 512 MiB / one command, so the 4.6× does **not** import. Mapped as ADR-0018 working-set residency (workdirs, snapshots, cold index pages) plus a read-only tool/retrieve cache. Default offload remains off until Recertia RSS is baselined |
| **ClawGym II: Exploring Black-Box RL on Agent Harness**, Song et al., arXiv:2608.16798, 2026 **[F]** | Sandbox concurrent rollouts, serving-proxy capture, prefix-tree reconstruction, PPO/GRPO over recovered trees. Recertia takes capture at `ModelClient.complete` (no new HTTP proxy; ADR-0011 out-of-scope) and a derived prefix-tree view over existing trajectory JSONL. Weight updates / mix-harness training rejected (ADR-0005); Improvement-plane output remains proposals gated by golden + control-arm lift |
| **Where Self-Evolving Memory Systems Lose Their Gains: Failure Modes of the Evolution Loop**, Bowen Fang, Xiaobin Wang, Tianshu Xiao, Kangning Zhang, Xiaoqing Zhang, Liang Wang, Xiaonan Shi, Junming Chen, and Pengjun Xie, arXiv:2611.39847, 2026 **[F]** | The paper finds that re-evaluating an unchanged system changes its failed set and that at least half of accepted single-step gains fall within that noise, and recommends evaluating each revision more than once and tracking repairs and regressions at the question level. Confirms the measured-null demand in [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing) and the accept-rule caution in [§15.3](#153-pace-score-9--confirm). Recertia's golden gate uses one run per golden. The no-edit flip baseline is measurement only; paired acceptance is not adopted. The paper's numbers are its own |
| **Better at Tasks, Better at Self-Improvement? Controlling Collateral Regressions in Recursive Self-Improvement via Error Books**, Yizhuo Li, Hongliang Sun, Bolin Zhang, Yao Zhu, Qingbin Liu, Dianhui Chu, Zhiying Tu, and Dianbo Sui, arXiv:2612.16674, 2026 **[F]** | Cited for the two-ledger audit that separates gains on previously unsolved items from collateral losses on previously solved ones, measured against the parent run's own noise, and for the fixed controller structure of the task-level variant. A single validation score can hide collateral regressions; kin to [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing). Declined: the meta-level variant, in which the evolving improver writes its own accept rule, and all of the task-level variant's accept thresholds (a loss tolerance above self-noise, a floor, and a paired-test bar), which are looser than the T1 zero-regression bar (ADR-0005). The paper's numbers are its own |
| **Your Research Loop Is Measuring Noise: Accept Rules for Autonomous Experimentation**, Brian Jalaian and Venkat R. Dasari, arXiv:2612.15967, 2026 **[F]** | Whether a single-run "keep it if the number improved" rule accepts noise depends on the typical true effect relative to re-execution noise; the paper recommends measuring the noise floor of the scored artifact and gating with a test whose guarantee matches how the loop stops. Confirms [§15.3](#153-pace-score-9--confirm) and [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing). The audited pipeline trains weights, a Recertia non-goal; only the accept-rule analysis transfers. An A/A repeated-look audit is measurement only, and no threshold changes. The lift report and contribution estimates use fixed-sample Newcombe–Wilson intervals. The paper's numbers are its own |
| **When the Gain Is in the Ruler: Criteria, Sampling, and Models: Quantifying Measurement Sensitivity in Post-Training and Agent Evaluation**, Jiawei Xin and Minjie Chen, arXiv:2612.16742, 2026 **[F]** | In a production evaluation pipeline, the paper finds that the scoring "ruler" (scoring scripts, adjudication rubrics, judge prompts) moves headline numbers more than the model or method does, with verdict disagreement on matched items ordered criterion ≫ sampling > model family, and that without a human anchor "accuracy" is only agreement with the active ruler. Supports freezing, versioning and pre-registering criteria (ADR-0003). Declined: the weight-training arm, and agent-adjudicated silver labels as promotion evidence. The paper's numbers are its own |
| **Illusion of Progress: How a Single Bit of Feedback Can Overfit a Fixed Benchmark**, Mateusz Gniewkowski, Tomasz Walkowiak, Paweł Walkowiak, and Marek Klonowski, arXiv:2612.18423, 2026 **[F]** | A benchmark that repeatedly decides which candidate to keep is a validation set: the paper finds that one bit per round is enough to inflate the reused benchmark score while independent test accuracy stays flat, even when candidates are fixed in advance, and that the final test has to be drawn after the last choice. Confirms [§15.3](#153-pace-score-9--confirm) and the eval firewall ([§6](#6-ideas-used-without-a-specific-citation)). Declined: fresh synthetic validation batches as promotion evidence, and the stricter paired update rule as a promotion rule. The paper's numbers are its own |
| **When Do Explicit Verifier Verdicts Help LLM Agents? Evidence Quality and Repair in Self-Correction**, Ruide Yin, Nanyi Zhao, and Chen Wang, arXiv:2612.19424, 2026 **[F]** | Cited narrowly: with evidence held fixed, an LLM controller that decides accept or rewrite follows displayed verifier verdicts even when they carry no information, which supports keeping acceptance outside the agent (ADR-0004, ADR-0005; [§15.4](#154-self-authored-verification-score-9--confirm)); and the fixed-state design with a mismatch control, as a pattern for controlled measurements. Declined: loops in which the agent accepts its own work, the post-hoc arm gains, and showing a calibrated reliability estimate to the agent. The paper's numbers are its own |

### 5.1 Long-horizon audited state and control planes (2026 confirmatory)

Independent 2026 work that converges on external verified state, independent audit before commit, and deterministic control-plane governance. These entries **confirm** rather than reshape the design; they strengthen grounding for optional MEA-style long-horizon execution and for the external-trajectories plan.

| Work | Relevance |
| --- | --- |
| **LongHorizon-Harness: Advancing Long-Horizon Agents for Real-World Tasks**, Ma et al., arXiv:2608.01964, 2026 **[F]** | Manage-Execute-Audit (MEA) loop; task state held outside the executor and updated only with independently verified environment facts; large multi-model gains on WeaveBench, Terminal-Bench, and OSWorld. Strong confirmation of external verified state + independent auditor |
| **StateM: Reaching 95.3% Raw Accuracy… via Harness Scaling**, Qin et al., arXiv:2608.15089, 2026 **[F]** | Durable states, phase-local context, checked transitions, recoverable runbooks; harness-level gains without weight changes (Terminal-Bench 2.1 up to 95.3%) |
| **A Deterministic Control Plane for LLM Coding Agents**, Madatha, arXiv:2606.26924, 2026 **[F]** | Configuration, permissions, and state transitions should live in deterministic code, not further LLM orchestration |
| **Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?**, Gloaguen et al., arXiv:2602.11988, 2026 **[F]** | Repository-level context files frequently increase cost without improving resolution rates; supports precise machine-checkable criteria over broad narrative dumps |
| **AgentPoison: Red-teaming LLM Agents via Poisoning Memory or Knowledge Bases**, Chen et al., arXiv:2407.12784, 2024 **[F]** | Memory / knowledge-base poisoning achieves high ASR at very low poison rates; later 2026 studies reconfirm why memory writes must remain gated and provenance-required |
| **Recuris**, Yu et al., arXiv:2608.24876, 25 August 2026 **[F]** | Checked working-memory commits and component-localized blame on a frozen harness. Confirms external verified state; does not add a node. See [§14](#14-recuris-2026-08-26--cite-do-not-reshape-t3) |

## 6. Ideas used without a specific citation

These are standard practice in other fields, adapted here rather than taken from agent
literature: **pre-registration** of hypotheses (clinical trials and empirical science, the basis
of ADR-0003), **mutation testing** (software testing, the basis of sensitivity proofs),
**A/B holdout arms** (online experimentation, the basis of the ablation control),
**train/test leakage discipline** (machine learning, the basis of the eval firewall),
**sagas and compensating transactions** (distributed systems, the basis of attempt isolation),
and **append-only hash chains** (tamper-evident logging, the basis of the provenance ledger).

## 7. Scored survey and next reading

The full applicability scoring of ~117 preprints against Recertia's non-negotiables lives in
[`../research/preprints-self-improving-agents.xlsx`](../research/preprints-self-improving-agents.xlsx)
(machine-readable: [`../research/preprints-self-improving-agents.scored.json`](../research/preprints-self-improving-agents.scored.json)),
with sheets for the rubric, every entry's score and rationale, the core/high cut (7–10), and the
distribution. Score-10 papers are absorbed above. The four score-9 papers that were queued here
are absorbed in [§15](#15-score-9-papers-absorbed-2026-10-08): cited, not design-changing.
No score-9 paper remains in the unread queue.

| Paper | arXiv | Status |
| --- | --- | --- |
| **Falsifiable Release Gates for Self-Improving Systems** | [2607.13070](https://arxiv.org/abs/2607.13070) | Absorbed [§15.1](#151-falsifiable-release-gates-score-9--confirm) |
| **Not All Skills Help: Measuring and Repairing Agent Knowledge** | [2606.15390](https://arxiv.org/abs/2606.15390) | Absorbed [§15.2](#152-assay-score-9--confirm) |
| **PACE: Anytime-Valid Acceptance Tests for Self-Evolving Agents** | [2606.08106](https://arxiv.org/abs/2606.08106) | Absorbed [§15.3](#153-pace-score-9--confirm) |
| **Self-Authored Verification Is Unreliable in Heuristic Self-Improving Agents** | [2607.24300](https://arxiv.org/abs/2607.24300) | Absorbed [§15.4](#154-self-authored-verification-score-9--confirm) |

Reference lists extracted from the four score-10 papers are in
[`../research/score10-references/`](../research/score10-references/) and
[`../research/preprints-score10-reference-lists.xlsx`](../research/preprints-score10-reference-lists.xlsx).

## 8. Open questions the literature does not settle for us

This section has moved to [`docs/assumptions.md`](assumptions.md), which turns each open
question below into a tracked claim (`a1`, `a2`, `a3`) with an explicit status and an explicit
split between the engineering gate that can be checked today and the research outcome that
cannot (refactor-plan B7). Kept here only as a pointer:

- SkillsBench's null result → [`assumptions.md#a1`](assumptions.md#a1-machine-checkable-domains-show-a-positive-causal-lift-from-skill-retrieval).
- Ratchet's evidence floor at our throughput → [`assumptions.md#a2`](assumptions.md#a2-ratchets-evidence-floor-is-reachable-at-our-traffic-volume).
- No external precedent for the ADR-0005 self-modification boundary → [`assumptions.md#a3`](assumptions.md#a3-a-tiered-self-modification-boundary-is-sufficient-without-an-externally-reported-precedent).

## 9. Attached one-pagers reviewed and declined (2026-08)

Three IEEE-styled posters/compilations were reviewed for bibliography inclusion. None met the
threshold used elsewhere in this file — a design-shaping claim with measurements or a
practitioner argument that survived independent scrutiny — so they are **not** cited in
§§1–5. Scores are 0–10 for topical *relevance* and for *importance* as evidence. Cite only if
both are high.

| Artifact | How read | Relevance | Importance | Verdict |
| --- | --- | --- | --- | --- |
| **Continuous Skill Acquisition** (poster: Scan→Filter→Curate→Extract→Evaluate→Generate→Store→Publish from public OSS) | Chat attachment (twice); **no public PDF/Drive/arXiv** under distinctive phrases | 6 | 2 | Decline |
| **Graph Engineering: The Karpathy Loop, Improved 1000x… The Anthropic Playbook** | Chat attachment + full [Drive PDF](https://drive.google.com/file/d/1-GOg0kxcp8tx1BMUECMj2yJq6JYGmfhb/view) (11 pp.) + OCR **[F, practitioner]** | 5 | 2 | Decline |
| **My 4 Steps — From Loop Engineering to Graph Engineering** | Chat attachment + LinkedIn one-pager OCR **[F, practitioner]** | 5 | 1 | Decline |

**Continuous Skill Acquisition.** Re-read from the re-attached poster. Architecture is three
layers / eight steps: Discovery (Scan GitHub trending & tech reports → Filter duplicates /
malware → Curate by risk/utility), Extraction (Workflow Extraction → Skill Evaluation via
lint/tests → Skill Generation as YAML/JSON), Deployment (Store in org library → Publish to
agents). Abstract claims agents must discover workflows across public repos; index terms
include “remote sensing” (domain-mismatched tell). Still **not citable**: no fetchable
primary, no measurements, and open-ecosystem crawl-and-install contradicts SkillsBench (§1.1)
— Miner prefers `mined_from_human_artifact` in the owner’s repo. Pipeline rhyme with Miner →
validate → promote / Curator is already covered by Dynamic Agent Skills (§1.5) and Voyager /
MUSE (§2). No change. A durable PDF upload would not change the importance score without
measurements.

**Graph Engineering / “Anthropic Playbook” [F, practitioner].** The circulating Drive PDF’s
cover and acknowledgment state **independent synthesis, July 2026 — not affiliated with
Karpathy or Anthropic**. Content maps public sources (`autoresearch` / AgentHub; Anthropic
workflows + KG Cookbook). Useful surviving claims (measured loop before swarm, typed shared
state, edge-grounded evaluators, persistence, human ownership of objectives) restate Kopadze
§1.7 and ADR-0001. The “1000×” headline has no benchmark in the PDF. Chat re-attachments
sometimes present a different surface branding (Anthropic mark, “2024” header, role-swarm
diagram); treat those as the same viral compilation family, not as Anthropic authorship. Do
not cite; cite primaries or §1.7. No change.

**“Andrew Ng / 4 Steps” [F, practitioner].** OCR: “Independently compiled, July 2026 — not
affiliated with Andrew Ng and not endorsed.” Restates Ng’s four patterns and the Batch
HumanEval anecdote; the loop→graph ladder is the compiler’s overlay. Patterns already
anchored in §§3–4 (Reflexion, ReAct, Self-Refine). Do not cite this compilation. No change.

## 10. Human-interface design for post-prompt systems

New category. Grounds the post-prompt interface exploration in
[`../research/loops-and-graphs-horizon.md`](../research/loops-and-graphs-horizon.md)
— an exploration, not a design-shaping input to the current milestone stack, but held to
the same [F]/[B] discipline as §§1–5 because that document makes citable claims about what
replaces a prompt as the point of contact between a person and this system. The full
argument lives in that research note; this entry is the bibliography record.

| Work | Relevance |
| --- | --- |
| **Direct Manipulation: A Step Beyond Programming Languages**, Shneiderman, *IEEE Computer* 16(8), 1983 **[F]** | Names the property — continuous representation, reversible action, gesture instead of command syntax — that a prompt box regresses from |
| **Direct Manipulation Interfaces**, Hutchins, Hollan & Norman, *Human–Computer Interaction* 1(4), 1985 **[F]** | Origin of the gulf of execution / gulf of evaluation; a chat window makes both gulfs linguistic instead of closing them with visible state |
| **Bridging the Gulf of Envisioning**, Subramonyam, Pondoc, Seifert, Agrawala & Pea, CHI 2024, arXiv:2309.14459 **[F]** | Extends Norman's gulfs with an LLM-specific one — capability / instruction / intentionality gaps; Goal compilation (ADR-0010) answers two of three by construction |
| **Why Johnny Can't Prompt: How Non-AI Experts Try (and Fail) to Design LLM Prompts**, Zamfirescu-Pereira, Wong, Hartmann & Yang, CHI 2023 **[B]** | Non-experts design prompts opportunistically and default to treating them as human-to-human instructions, because the interface offers no other vocabulary |
| **Principles of Mixed-Initiative User Interfaces**, Horvitz, CHI 1999 **[F]** | Coupling automated services with direct manipulation; efficient invoke / dismiss / correct as design requirements, not afterthoughts |
| **Guidelines for Human-AI Interaction**, Amershi, Weld, Vorvoreanu et al., CHI 2019 **[F]** | 18 guidelines across the interaction lifecycle; several map onto T0–T3 (ADR-0005) as an enforcement mechanism not yet surfaced as a console-legible control |
| **Levels of Autonomy for AI Agents**, arXiv:2506.12469, 2025 **[F]** | Five user roles — operator, collaborator, consultant, approver, observer — that nearly reproduce T0–T3 independently, as a user-facing rather than backend property |
| **Trust in Automation: Designing for Appropriate Reliance**, Lee & See, *Human Factors* 46(1), 2004 **[F]** | Calibration / resolution / specificity as the three properties a trust display owes; the argument against ever showing one opaque skill-quality number |
| **Graphologue: Exploring Large Language Model Responses with Interactive Diagrams**, Jiang, Rayan, Dow & Xia, UIST 2023, arXiv:2305.11473 **[F]** | Retrofits node-link diagrams onto linear LLM chat; Recertia's graph runtime (ADR-0001) produces the same structure natively |
| **Sensecape: Enabling Multilevel Exploration and Sensemaking with Large Language Models**, Suh, Min, Palani & Xia, UIST 2023, arXiv:2305.11483 **[F]** | Retrofits hierarchy/abstraction-level views onto linear chat for the same underlying reason |
| **Usability Analysis of Visual Programming Environments: A 'Cognitive Dimensions' Framework**, Green & Petre, *J. Visual Languages & Computing* 7(2), 1996 **[F]** | Vocabulary — viscosity, closeness of mapping, premature commitment, secondary notation — for evaluating Goal/DesiredState/Constraint authoring as a notation |
| **Watch What I Do: Programming by Demonstration**, Cypher et al. (eds.), MIT Press, 1993 **[F]** | Precedent for specifying desired behaviour by example rather than describing it in prose; motivates authoring-from-precedent over blank-page Goal writing |
| **End-User Programming**, Myers & Ko, invited research overview, 2006 **[F]** | Survey of end-user programming as a field distinct from professional programming; frames Goal authoring as an end-user-programming problem |
| **Malleable Software: Restoring User Agency in a World of Locked-Down Apps**, Litt, Horowitz, van Hardenberg & Matthews, Ink & Switch, 2025 **[F, practitioner]** | Names the "editable, not appliance" property the diffable, versioned memory plane (ADR-0002) already has, and the gentle-slope pattern a library browser still owes |

## 11. Loops-and-graphs horizon note (not a design change)

[`../research/loops-and-graphs-horizon.md`](../research/loops-and-graphs-horizon.md) is a
dated research essay (August 2026) on **runtime topology**.
Inner / outer / meta loops stay distinct; “graphs supersede loops” remains the overlay
already ignored in §1.7; the scarce 10-year good is a falsifiable loop, not a larger graph.
It cites primaries already in this file. It is **not** an ADR, not remaining work, and it
does not update `a1`–`a4`. No topology, engine, HEX, or C5 change follows from it.

## 12. Attached papers reviewed for applicability (2026-08-23)

Four preprints were attached as first pages, then fetched from arXiv **[F]** and scored
against the existing rubric in
[`../research/preprints-self-improving-agents.scored.json`](../research/preprints-self-improving-agents.scored.json)
(1–10, scaffolding-only, `repo-chore` domain, no weight training, 15-node T3 graph). None
was in the 2026-07-30 scored survey. None is remaining work. Fifteen nodes stay T3. The
first domain stays repository chores
([measurement-and-scope.md](architecture/measurement-and-scope.md) §17).

| Paper | arXiv | Relevance | Importance | Verdict |
| --- | --- | --- | --- | --- |
| **What is Missing from AI Post-Training AI** | [2608.19072](https://arxiv.org/abs/2608.19072) | 8 | 7 | **Confirm.** Strategy lock-in is already encoded; see [§1.10](#110-strategy-lock-in-is-already-encoded--confirming-not-changing). |
| **What makes prompts a graph** | [2607.27578](https://arxiv.org/abs/2607.27578) | 7 | 4 | **Vocabulary.** Recertia already passes T1–T4; distinctive stance is T3 freeze of the *task* graph. |
| **MerchantBench** | [2607.28956](https://arxiv.org/abs/2607.28956) | 4 | 3 | **Decline for design.** Domain-locked e-commerce; keep the delayed-feedback analogy only. |
| **Recirculation** | [2608.17981](https://arxiv.org/abs/2608.17981) | 2 | 2 | **Decline.** Inference-time model architecture; Recertia does not own the forward pass. |

Relevance is topical fit to Recertia's scaffolding, graph, and memory planes.
Importance is whether the paper should change a load-bearing decision. Cite only if both
are high — the same bar as §9.

### 12.1 What is Missing from AI Post-Training AI (score 8) — confirm

**Lim, Huang, Peng, Lu, Cong, Zhang, Sun, and Lin**, arXiv:2608.19072, 19 August 2026
**[F]**. Empirical analysis of 1,338 PostTrainBench trajectories (seven benchmarks, four
base models, 20 agent configurations). Agents conflate execution-level capability
(iterate inside a chosen strategy) with strategy-level capability (revise the high-level
plan as evidence accumulates). Strategy is locked in before the first training run;
remaining budget is local adjustment. Experience scaffolds lift execution but leave
strategy static. Human guidance redirects the initial strategy, then erodes once training
starts. Extra inference compute helps easy tasks and plateaus on hard ones. What is
missing is a mechanism that reopens strategic choice during execution.

**Take:** independent empirical support for keeping `plan` a one-shot node, refusing
in-run tree search, treating `evolve` as execution-level except on `plan` / `retrieval`
classes, and putting genuine strategy revision on the improvement plane. Design impact is
recorded in [§1.10](#110-strategy-lock-in-is-already-encoded--confirming-not-changing);
this subsection is the longer reading note.

**Decline:** PostTrainBench's object is weight updates of another LLM. Do not add an
AI-for-AI post-training domain. Do not add a `replan` node. Do not add an assumption
unless we later choose to *measure* `strategy_change_rate` on live traffic — `route_log`
already records evolve moves; that derived metric is unscheduled.

### 12.2 What makes prompts a graph (score 7) — vocabulary

**Macedo**, *What makes prompts a graph: necessary and sufficient conditions for prompt
graph engineering*, arXiv:2607.27578, 30 July 2026 **[F]**. Definitional; no
measurements. Four conditions: (T1) explicit enumerable structure; (T2) separation of
topology from prompt text; (T3) executable semantics including cycles; (T4) graph as a
first-class artifact (inspect / version / check / optimize). Inclusion test: LangGraph,
DSPy, Prompt Flow in; AutoGen / CrewAI mode-split; Claude Code subagents out (authored
nodes, emergent flow).

Recertia against the test:

| Condition | Task graph (15 nodes, T3) | Skill step graphs |
| --- | --- | --- |
| T1 explicit | Yes: [`contracts/graph.py`](../contracts/graph.py) | Yes: `input_bindings` → waves |
| T2 structure vs content | Yes: frozen topology vs skill/prompt text | Yes: Curator parallelise/serialise vs step prose |
| T3 executable + cycles | Yes: in-house engine, back-edge `evolve → solve` | Yes: dependency waves |
| T4 first-class artifact | Partial: inspectable and versioned, **not optimizable** (T3) | Yes: Curator proposals, golden gate |

The paper's object clause is "prompt-parameterized model invocations as nodes." Recertia's
**task** graph is a concern graph (`intake`, `retrieve`, `plan`, `solve`, …) with LLM
calls as leaves — closer to a cyclic workflow engine than to DSPy modules. Skill step
graphs are the closer prompt-graph. That is a fifth design position the six evaluated
systems do not occupy: the control graph is T3-frozen; the skill graphs are the
improvable artifacts.

**Take:** cite next to Kopadze (§1.7) and DSPy (§4) as the operational definition Recertia
already satisfies, and as independent support for [ADR-0001](adr/0001-graph-with-loops.md)'s
rejection of LangGraph (own the state schema). Use T1–T4 as the vocabulary when someone
asks whether Recertia is doing prompt graph engineering.

**Decline:** the paper's research agenda (search over graph topology, emergent→explicit
lift, automatic graph optimization) is exactly what Recertia declined for the *task*
graph (remaining-work rule 3; [ADR-0005](adr/0005-self-modification-boundary.md) T3). Do
not grow `contracts.graph.NODES`. Definitional papers with no measurements do not enter
§1 as design-shaping.

### 12.3 MerchantBench (score 4) — decline for design

**Shi, Tao, Jin, Kang, Dou, Zhu, Pan, Fu, Wang, Li, Cheng, Weng, and Huo**,
*MerchantBench: Benchmarking LLM Agents for Long-Term Coherence in E-Commerce
Operations*, arXiv:2607.28956, 4 August 2026 **[F]**. 365-day seller simulation grounded
in 98,843 product records and 26 tools; best LLM configuration reaches 27.3% of human
mean final net assets.

**Long-term coherence** (preserve purpose across a long horizon while adapting to delayed
evidence) is Recertia's *outer* loop in prose: memory written by one run is read by the
next. The delayed-feedback mechanic (orders commit cash before settlement; rating damage
arrives later) is the same shape as Recertia's Recertifier + episodic dead ends: action
now, outcome later, incoherent behavior compounds.

**Why it does not shape design.** Rubric band 3–4 (domain-locked trading/ops). Recertia's
evaluation unit is a **bounded run** with machine-checkable criteria on `repo-chore`, not
a 365-day persistent operator
([measurement-and-scope.md](architecture/measurement-and-scope.md) §17). Opening
e-commerce would be a third task class before Phase 4 — remaining work lists that as out
of scope. Recertia already refused to be a long-running daemon; improvement is scheduled
jobs ([ADR-0004](adr/0004-offline-improvement-plane.md)). The headline gap (27.3% of human
net assets) does not transfer: Recertia does not optimize net assets.

**Take (one sentence):** delayed, heterogeneous feedback is why Recertifier and negative
knowledge exist; MerchantBench is a domain-locked measurement of that failure mode, not a
benchmark Recertia should run.

**Decline:** no MerchantBench evals, no cash-flow tools, no 365-day soak as a product
goal. RW-GA soak stays four weeks of `repo-chore`.

### 12.4 Recirculation (score 2) — decline

**Mozer, Siddiqui, Sawyer, Sanyal, and Liu**, *Recirculation*, arXiv:2608.17981, 18 August
2026 **[F]**. Training-free inference-time recurrence: leak a deep residual-stream
activation into a shallower layer so the model tracks belief state. Gemma 3: −23%
perplexity, +21% GSM8K. Requires changing the **forward pass** (serial prefill); vLLM has
an experimental RFC.

**Why it is out of scope.** Recertia consumes OpenAI-compatible gateways
([ADR-0013](adr/0013-openai-compat-gateways.md)). It does not own weights, KV cache, or
layer execution. Belief-state tracking is already Recertia's job **outside** the model:
`RunState`, plural memory, checkpoints. Recirculation would be a serving-stack choice for
an operator who self-hosts Gemma 3; it cannot be implemented in this repo without
violating the scaffolding-only non-goal
([overview](architecture/overview.md) §1).

**Decline.** Do not add remaining work. Do not propose a Recertia serving feature.

## 13. Five-day arXiv scan (2026-08-18 to 2026-08-23)

Papers first posted (or first seen in the cs.AI/cs.SE new listings) from 18 through 23
August 2026, scored against the same rubric as §12. Already in this file and skipped
here: Ye et al. fragility (`2608.18066`, §5), Lim et al. strategy lock-in (`2608.19072`,
§1.10 / §12), Recirculation (`2608.17981`, §12.4). None of the rows below is remaining
work. Fifteen nodes stay T3. No learned ranker, no weight-update loop, no third domain.

| Paper | arXiv | Relevance | Importance | Verdict |
| --- | --- | --- | --- | --- |
| **Optimal Skill Selection for LLM Agents with Provable Bicriteria Guarantees** | [2608.19993](https://arxiv.org/abs/2608.19993) | 9 | 8 | **Cite; packer later.** Set-level retrieve packing. See [§1.12](#112-skill-set-packing-under-a-token-budget-is-retrieve-time-not-a-new-node--not-implemented). |
| **Phantom Gains: Auditing Self-Improvement Against a Measured Null** | [2608.20290](https://arxiv.org/abs/2608.20290) | 8 | 8 | **Confirm.** Item-level measured nulls. See [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing). |
| **Break It Down, Pass It On: Cross-Task Skill Transfer in LLM Agents** | [2608.20274](https://arxiv.org/abs/2608.20274) | 8 | 7 | **Confirm.** Subtask-grain distill; utility as advisory retrieve filter. |
| **SkillForge: Self-Distilling Agents for Project-Specific Issue Resolution** | [2608.18933](https://arxiv.org/abs/2608.18933) | 7 | 5 | **Cite.** SWE cousin of Miner + Practice; no synthetic-issue generator yet. |
| **MemTrapBench: Benchmarking Cognitive Traps in LLM Memory Use** | [2608.20202](https://arxiv.org/abs/2608.20202) | 7 | 5 | **Cite.** Retrieved memory can hurt; supports the empty-bundle floor. |
| **Measuring What a Specification Determines** | [2608.19475](https://arxiv.org/abs/2608.19475) | 6 | 4 | **Decline for design.** Execution-judged spec quality; 14.4pp noise floor. Kin to criteria preregistration only. |
| **SkillGate: Training In-Policy Skill Selection in Long-Horizon Agents** | [2608.18852](https://arxiv.org/abs/2608.18852) | 5 | 3 | **Decline mechanism.** Selector credit starvation is real; the fix is RL on weights (ADR-0005). |
| **Write, Execute, Refine** | [2608.17587](https://arxiv.org/abs/2608.17587) | 5 | 3 | **Decline mechanism.** Skill optimizer via RL from execution feedback. |
| **From Agent Behaviour to Agent-Friendly Documentation** | [2608.20195](https://arxiv.org/abs/2608.20195) | 4 | 2 | **Decline.** Agents prefer instruction files over API docs; Miner already prefers owner-repo artifacts. |
| **AI4AI-Bench** | [2608.20318](https://arxiv.org/abs/2608.20318) | 4 | 2 | **Decline.** Recursive algorithm-design self-improvement; weight/search non-goal. |
| **Learning When to Think** | [2608.20256](https://arxiv.org/abs/2608.20256) | 3 | 2 | **Decline.** GRPO mode routing inside the model. |
| **Repo0 / Loreley** | [2608.19854](https://arxiv.org/abs/2608.19854) / [2608.19703](https://arxiv.org/abs/2608.19703) | 3 | 2 | **Decline.** Zero-to-all codegen and QD repo search; not Recertia's bounded-run loop. |

### 13.1 Optimal skill selection (score 9) — cite; packer not implemented

**Chen, Chen, Wang, Li, and Huang**, arXiv:2608.19993, 20 August 2026 **[F]**. Skills as
documents under a hard token budget. Independent top-*k* wastes tokens and can degrade
success. BPS packs a complementary set with a bicriteria \((1-1/e, 1)\) guarantee; 0.73
vs 0.20–0.52 on a contamination-controlled coding setup, 28% fewer tokens than the
strongest released router.

**Take:** independent evidence that retrieval is a *set* decision, that extras can beat
the empty-bundle control the wrong way, and that a retrieve-time packer belongs inside
`retrieve` — not as a 16th node and not as the deferred learned ranker. Design note in
[§1.12](#112-skill-set-packing-under-a-token-budget-is-retrieve-time-not-a-new-node--not-implemented).

**Decline for this change:** do not implement BPS; do not grow the installed library;
do not fit a capability model from live traffic without the ablation firewall. Enable
only after `a1` has an interval and a retrieve ablation can host the packer.

### 13.2 Phantom Gains (score 8) — confirm

**Xu, Yan, Chen, and Kechadi**, arXiv:2608.20290, 20 August 2026 **[F]**. Seven
measurement failures for item-level self-improvement ledgers, each reversing a finding
without its control. Repair: a separately measured null per statistic from baseline
replicates the study already owns; per-problem tests + FDR.

**Take:** confirms Wilson / `not established` / ablation-arm practice at transition
grain. Supports RW-M2 reporting. Design note in
[§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing).

**Decline:** LoRA self-training remains a non-goal. No remaining-work item for a
transition ledger.

### 13.3 Cross-task skill transfer (score 8) — confirm

**Feng, Bijoy, Balasubramanian, and Zhou**, arXiv:2608.20274, 20 August 2026 **[F]**.
Controlled comparison: task-level vs subtask-level induction, text vs code, three
long-horizon benches, eleven models. Task-level skills often fall below the no-memory
baseline; subtask-level skills raise it. Text transfers better than code. Neither
specificity nor abstractness alone predicts success; their product (skill utility) does,
and can be scored from skill + task text before a new run.

**Take:** prefer pitfall/subtask-shaped `failure_modes` (already in the authoring prior).
Utility is an advisory retrieve signal later, next to the score floor and Zhao
faithfulness — still inside `retrieve` / Curator.

**Decline:** do not make executable code-skills the primary library; do not add a node.

### 13.4 SkillForge (score 7) — cite only

**Chen, Li, Gu, Shi, and Guan**, arXiv:2608.18933, 19 August 2026 **[F]**. Synthesizes
issues from test-covered core functions, distills entity-grounded skills. SWE-bench
Verified +5.6–5.8pp over Mini-SWE-Agent.

**Take:** SWE-specific cousin of Miner (human artifacts) and Practice (curriculum). Cite
in §2.

**Decline:** no synthetic-issue generator until Practice conversion is a measured number.

### 13.5 MemTrapBench (score 7) — cite only

**Wang et al.**, arXiv:2608.20202, 20 August 2026 **[F]**. Faithfully stored, semantically
relevant memories can still distort reasoning (fixation, belief distortion). Evaluated
memory stacks lost >10pp versus no-memory. AdaptiveMem (retrieve vs overwrite vs ignore)
is a prompt policy, not a Recertia plane.

**Take:** independent evidence that "always retrieve" is not free. Supports the
empty-bundle floor and Zhao faithfulness tests already in [§3](#3-memory-and-experiential-learning).

**Decline:** do not add AdaptiveMem as a node or a new memory plane.

### 13.6 Just outside the window (17 August)

Not this batch: **VCE-Skill** ([2608.16544](https://arxiv.org/abs/2608.16544)) — public
version-diff priors fused with trajectory evolution; Recertia already versions skills
and mines reviewer diffs. **HyperSkill** ([2608.16114](https://arxiv.org/abs/2608.16114))
— hypergraph memory; composition is already `uses` / step graphs.


## 14. Recuris (2026-08-26) — cite; do not reshape T3

**Yu, Wu, Yin, Chen, Zhao, Wang, Yan, and Yang**, *Recursive Experiential–Working Memory Evolution for Long-Horizon Agent Harnesses*, arXiv:2608.24876, 25 August 2026 **[F]** (primary read recorded in [`plans/2026-08-26-recuris.md`](plans/2026-08-26-recuris.md); abstract re-checked 2026-10-08).

Relevance **9**, importance **7**. Closest published sibling. Confirm. No 16th node. This is the section the Recuris plan already pointed at.

Frozen base model, frozen Meta-Agent, frozen gate, frozen tools. The moving object is a four-part memory-control package: experiential skills, working-memory spec, invocation policy, checkers. Working-memory status advances only when checkers plus environment agree. Failed traces are blamed onto one component before a patch is written. The gate admits a patch only if it repairs the source cluster and does not regress a frozen dev split of already-solved anchors. Abstract numbers, not ours: task success up in 35 of 37 completed model–benchmark pairs; tau-bench +17.8 on GPT-5.6 Sol and +15.6 on Claude Opus 5 (Opus 5 to 87.9%); SkillFlow +16.6 / +13.5 on Qwen3.6-27B / 35B; longest tasks +32.2; common long-horizon failures down by up to 80%. Neutral starter memory \(M_0\) does not beat the bare agent on the interesting suites; evolved memory does. Verifiers are programmatic (\(\tau^2\)-Retail / Airline, SkillFlow, Terminal-Bench 2.1).

**Take:** checked working-memory commits (episodic store + `validate`); four-way blame (skill / WM spec / invocation / checkers) as an evolve taxonomy; lift tables that report bare / \(M_0\) / treatment; frozen evolve/dev/test plus regression on already-solved anchors as golden-gate hygiene. Assumption [`a10`](assumptions.md#a10-checked-working-memory-plus-component-localized-patches-lift-versus-m_0-on-repo-chore) stays `untested` until a Recertia three-arm run exists.

**Decline:** RSI branding for a fixed critic. Unbounded skill accretion (no Recertifier, no ADR-0006 cap). SkillFlow family-internal evolution sold as unseen-task transfer. Terminal-Bench adaptation that is mostly extra retries. LLM-authored skills with only a small-dev gate (SkillsBench, [§1.1](#11-self-authored-skills-showed-no-benefit-curation-was-the-bottleneck)).

**What we deliberately did not take:** implementing RW-RC1–RC3. Those remain recorded, not scheduled, in [`plans/2026-08-26-recuris-backlog.md`](plans/2026-08-26-recuris-backlog.md).

## 15. Score-9 papers absorbed (2026-10-08)

These four were the unread score-9 queue in [§7](#7-scored-survey-and-next-reading). Abstracts fetched 2026-10-08. Numbers below are the authors' abstract claims, not Recertia measurements. None becomes remaining work. None changes T3.

### 15.1 Falsifiable Release Gates (score 9) — confirm

**Soni**, *Falsifiable Release Gates for Self-Improving Systems: Standing Invariants at Scale*, arXiv:2607.13070, submitted 11 July 2026, revised 21 July 2026 **[F abstract]**. Antahkarana runtime.

Every new capability must pass a pre-declared machine-checkable acceptance suite, and a fixed set of standing invariants is preserved across every gate. The abstract reports INV-1 through INV-6 held unchanged across six further releases; the suite grew from 122 tests to 563; a deliberately broken model yields a counterexample. Gated self-improvement on their hardware is a different object (small-model accuracy 20% to 70%, confidence-only candidates rejected).

**Take:** independent support for criteria preregistration (ADR-0003) and the T3 wall (ADR-0005). A gate that cannot fail is not a gate. Standing invariants are not a policy file.

**Decline:** do not import Antahkarana's capability-token ring, unlearning proofs, or post-quantum abstention. Do not treat their 20% to 70% figure as evidence for `causal_lift`. Their object is a runtime safety core, not a bounded skill library.

### 15.2 ASSAY (score 9) — confirm

**Wang, Zhou, Liang, Zhang, Liu, Zhou, and Yao**, *Not All Skills Help: Measuring and Repairing Agent Knowledge*, arXiv:2606.15390, 13 June 2026 **[F abstract]**.

Generation and curation are different jobs. Randomized masking finds causal heterogeneity: a skill helps some task types and hurts others, and the effects cancel in the aggregate, so global curation cannot see them. ASSAY attributes on a development set, restructures offline, and suppresses skills with a negative predicted effect per test task. Abstract claims: AppWorld hardest split, DeepSeek-V3 69.3% task-goal completion (47.4% relative); tau-bench retail, GPT-4.1 +8.7% relative, no weight change. Ablation says the gain is per-task masking, not global deletion.

**Take:** independent support for `causal_lift` and for contribution that is not a library-wide average. Matches the shadow-versus-suppression contrast already in [§1.8](#18-a-biased-judge-silently-disables-retirement). Offline restructure, online apply.

**Decline:** do not add a learned per-task masker. Remaining-work rule 3 still holds. Do not quote 69.3% as a Recertia result. AppWorld and tau-bench are not `repo-chore`.

### 15.3 PACE (score 9) — confirm

**Shawn**, *PACE: Anytime-Valid Acceptance Tests for Self-Evolving Agents*, arXiv:2606.08106, 6 June 2026 **[F abstract]**.

The acceptor, not the proposer, is the weak point. "Keep it if the score went up," applied hundreds of times to the same noisy dev estimate, is uncontrolled adaptive testing. PACE commits only when a testing-by-betting e-process accumulates decisive evidence, with a per-decision false-commit bound under optional stopping. Abstract claims on Qwen2.5 (0.5B–3B) prompt-level self-evolution (GSM8K, SVAMP, ARC-Challenge): greedy commits 30–42% false and 10–33% harmful edits when a real improvement is hidden; with no real gain, greedy commits 13–21 spurious edits per run and drops the most fragile agent 4.9 points; PACE holds baseline.

**Take:** confirms golden gates and the refuse-to-say-established rule. A single uptick is not a commit. Kin to the measured-null demand in [§1.11](#111-phantom-gains-every-transition-statistic-needs-a-measured-null--confirming-not-changing).

**Decline:** do not replace the golden gate with an e-process. PACE's object is prompt-level self-modification on small models. Recertia does not let the improver approve itself (ADR-0004, ADR-0005). No new acceptor node.

### 15.4 Self-authored verification (score 9) — confirm

**Guo, Cao, Yuan, Wang, Wang, and Wang**, *Self-Authored Verification Is Unreliable in Heuristic Self-Improving Agents*, arXiv:2607.24300, 27 July 2026 **[F abstract]**.

The agent that rewrites the policy also writes the tests. Self-assigned scores can stay near perfect while sealed deployment performance degrades. SEAL keeps self-authored tests but accepts only through a fixed harness-side audit the agent cannot author or inspect; a clear regression retains the incumbent. Abstract: the gap shows up in heuristic trial-and-error settings; weaker agents damage earlier strategies behind easy self-tests; stronger agents still mismeasure the deployment distribution; SEAL beats unprotected baselines across six models and three seeds.

**Take:** further support for ADR-0003. Promotion-weighted criteria must be exogenous to the author. Judge isolation is necessary and still not sufficient ([§1.8](#18-a-biased-judge-silently-disables-retirement)).

**Decline:** do not add a SEAL node. Do not let the distiller write the certification criterion it is then graded on. No new assumption; a4 already tracks false-pass bias.

## 16. ATLAS (2026-11-05) — cite; do not copy

**Chris Worsey**, *ATLAS*, [github.com/chrisworsey55/atlas-gic](https://github.com/chrisworsey55/atlas-gic) **[F, practitioner]**. Read 2026-11-05. MIT for the framework, architecture notes, and example prompts. Trained prompts are excluded by the repository's own license note and are not used here.

Relevance as architecture argument, not as evidence. The useful pieces are a stack of regime-conditioned skills, influence that follows measured results, and a specialist created only when a gap shows up. The published backtest in that repository's `results/summary.json` is not a Recertia result, and a deployment-phase claim in its README is not adopted.

**Take:** map those ideas onto the planes that already exist. Outcomes stay `metric` criteria on a Goal (ADR-0010, ADR-0003). Influence is a derived stat, not a stored authority (ADR-0007). A skill change is a proposal on the improvement plane (ADR-0004). Retirement still needs a measured contribution (ADR-0006). The decision is [ADR-0023](adr/0023-trading-skill-evolution.md).

**Decline:** do not copy ATLAS prompts, workers, or backtest code. Do not add a graph node. Do not place an order. Do not treat one uptick, or a tape that is shorter than the locked 30-by-20 paper gate, as lift.

