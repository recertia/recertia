# ADR-0024: Retrieval policy: a pinned rule-based control, with learned rankers only as arms

- **Status:** accepted
- **Date:** 2026-12-11
- **Accepted:** 2026-12-11, effective when this change merges. Number checked against `docs/adr/` on main `89bf64ac47f066ec18032cb236c7bf571f2b0d48`. The highest record was ADR-0023, so 0024 was free.
- **Related:** [ADR-0003](0003-criteria-preregistration.md), [ADR-0005](0005-self-modification-boundary.md), [ADR-0006](0006-bounded-library-and-retirement.md), [ADR-0011](0011-trajectory-and-counterfactual-replay.md), [ADR-0015](0015-improvement-plane-search.md), [ADR-0016](0016-interval-bounded-retirement.md)
- **Amends:** the "learned retrieval ranker" deferral in [`remaining-work.md`](../architecture/remaining-work.md) (rule 3 and the out-of-scope list) and [`measurement-and-scope.md`](../architecture/measurement-and-scope.md) §18, in this same change.
- **Labels:** "P1" means the Phase 1 ranker workstream (P1-S0 is this ADR; P1-S1 to P1-S6 are the slices after it). It is unrelated to the "Phase 0–4" and "Phase A–D" labels used in `remaining-work.md` and `ops/rsi_phase_d.py`.

## Context

Retrieval has no written policy. The pipeline, its weights and its defaults live in code, and the docs disagree about what kind of surface it is and whether a learned ranker is allowed at all.

- **A learned ranker was deferred.** `measurement-and-scope.md:54` and `remaining-work.md:49-52` put it out of scope for this year. Rob's 2026-12-11 override (Phase 1–4 may proceed without waiting for Phase 0) changes that. The change needs a pinned control and a pre-registered test first, so that a ranker cannot replace working retrieval on a confident transcript.
- **"Rule-based" is not purely lexical.** The current pipeline fuses full-text hits with hashed-embedding vector hits (`retrieval/pipeline.py:160`, `retrieval/index.py:35`). A control defined by technique name would already contain "embedding retrieval". The control has to be defined by code and version.
- **The tier is inconsistent.** `governance/tiers.py:24` has `recertia.retrieval` at T0. [ADR-0005](0005-self-modification-boundary.md) line 26 puts retrieval thresholds at T2, and `retrieval/config.py:1` calls them T2 surfaces. `architecture/portfolio-measurement.md:14` puts "which skills are retrievable" at T3. `pyproject.toml:152-158` leaves `recertia.retrieval` out of the `t3-unreachable` source list.
- **The ablation rate is unresolved.** `evals/ablation.py:15` and `rsi/t3_config.py:3` say 0.05. `policy_default.json:8` and `contracts/policy.py:56` say 0.10. Which one is live has not been established (P1-C3). This ADR does not change either value.

## Decision

### 1. The control is `rule_based@v1`, pinned by code

`rule_based@v1` is the behaviour of `src/recertia/retrieval/` at main `89bf64ac47f066ec18032cb236c7bf571f2b0d48`:

| Part | Where (at 89bf64ac) | Blob |
| --- | --- | --- |
| Stage order: candidate generation, RRF merge, filter (preconditions, active set, lifecycle, env fingerprint), rerank, score floor, demotions, top-3 | `retrieval/pipeline.py:1-5`, `:156-169` | `2e6c7a9f` |
| RRF fusion of the lexical and vector lists | `retrieval/pipeline.py:160` | |
| Fixed-weight rerank: `0.35·cosine + 0.50·lexical overlap + id boost + 0.15·min(20·rrf, 1)` | `retrieval/pipeline.py:241` | |
| `RetrievalConfig` defaults (top-k 20/20, `rrf_k` 60, `rerank_top_n` 10, `min_score` 0.40, `max_candidates` 3, evidence floor, priors, staleness) | `retrieval/config.py:9` | `e7614c54` |
| Hashed bag-of-words embedding (CRC32 features, dimension 64), deterministic and not learned | `retrieval/index.py:27,:35` | `ee5c79c1` |

The name `rule_based` means this deterministic behaviour. It does not mean "lexical only".

- **Always runnable.** `rule_based` stays selectable and unchanged for as long as any other retrieval policy exists. It is the control for every later candidate.
- **Changes need a new version.** Any change that alters ranking output (weights, defaults, stage order, embedding) needs CTO review and a new version id (`rule_based@v2`). That starts a new baseline. A change to these files during an open test window voids the window. A refactor that provably leaves the P1-S1 golden-ranking pin unchanged needs no bump.

### 2. Arm design: candidates are arms, never replacements

- **Candidates.** A learned or embedding ranker is a candidate arm, compared against `rule_based@v1`. It never replaces the control without the evidence in §4 and a recorded CTO decision with an evidence link. Even after a replacement is approved, `rule_based` stays runnable as the control for the next candidate.
- **What a candidate may change.** It may change candidate generation, fusion and scoring within the eligible set. It may not widen the set. The filter stage (preconditions, active set, lifecycle, env fingerprint), the score floor and the evidence, staleness and curation demotions apply to every arm. "Which skills are retrievable" stays T3 (`portfolio-measurement.md:14`; ADR-0006 decision 1).
- **Deterministic and pre-registered.** The retrieval arm is a pure function of a registered seed, task class and run id, with its own hash salt. Arm shares, classes and `n` are written to the ledger before the first A/B row, using the same register-before-first-row rule as the soak noise band (`ops/rsi_phase_d.py:213-240`). They cannot be changed afterwards.
- **Outside run-reachable code.** Assignment happens when a run is created, in the CLI or app layer, which is where ablation assignment already happens (`cli/runs.py:266-277`). The result is recorded in the run manifest and is read-only to `recertia.nodes` and `recertia.jobs`. The assignment module is not importable from either (enforced by a boundary test in P1-S2).
- **Separate from the memory-ablation arm.** `evals/ablation.py:26` (T3) is untouched. Ablation is assigned first. Only runs that ablation leaves in treatment and marks eligible are given a retrieval arm. Ablation-control runs (no memory) never see a candidate and never count in the A/B. The retrieval hash salt differs from the ablation hash material, so the two assignments are independent. The A/B must not shrink the ablation share.

### 3. Pre-registered test

| Item | Registration |
| --- | --- |
| Hypothesis | A candidate raises `first_attempt_success` over `rule_based@v1` (one-sided benefit, two-sided interval). |
| Primary metric | `first_attempt_success` (`evals/metrics.py:16`), measured per task class. |
| Secondary metric, no-regression | Cost per run from spend accounting. The 95% percentile-bootstrap upper bound of the candidate-over-control relative mean-cost difference must be ≤ +10%. |
| Classes | `repo-chore` and `research-synthesis` from `KNOWN_TASK_CLASSES` (`evals/task_classes.py:9-14`). The claim needs a lift established in both (two separate tests that must both pass, so no multiplicity adjustment). A different class can replace one only by an amendment to this ADR. |
| Split | 1:1 between `rule_based@v1` and the candidate, over runs that ablation leaves in treatment. |
| Confirmatory interval | Newcombe–Wilson difference at level 0.95, through `causal_lift` (`evals/statistics.py:78`) and `classify_lift` (`:68`). `established_positive` requires the lower bound > 0 and at least `min_independent_runs` per arm. `low_run_count` is not established. |
| Interim looks | Only the anytime-valid interval (`evals/statistics.py:202`). Early success, harm and futility are judged on it. The Newcombe–Wilson interval is used once, at planned `n`, or at the hard cap. |
| Noise band | `ε` is registered before the first row (pattern: `ops/rsi_phase_d.py:213`) as the half-width of the 95% Newcombe–Wilson interval of the class's `rule_based` baseline rate over the baseline window. If the control arm's rate leaves baseline ± ε, the window is void for that class, because the environment moved and the comparison is not clean. |
| No-regression, other classes | A candidate is exposed only to the registered classes. Every other class keeps serving `rule_based@v1`, and its control-rate drift is a sentinel. A candidate may become default in a further class only after its own registration with Newcombe–Wilson lower bound of (candidate − control) ≥ −0.05. A class with too little data stays on `rule_based`. |
| Stop rules | **Success:** both classes `established_positive` at planned `n` (or earlier on the anytime-valid interval) and the cost rule holds. **Harm:** anytime-valid upper bound < 0 in any class stops the candidate in that class. **Futility:** not established at the hard cap of 1.5 × `n` per arm, so the candidate is dropped. **Abort:** control rate outside the noise band, the ablation share not honoured, or a candidate fallback rate (§6) above 2% of calls. The default on any stop is `rule_based`. |

**Sample size.** The per-arm, per-class `n` for a two-proportion test:

```text
n = ( z(1−α/2)·√(2·p̄·(1−p̄)) + z(1−β)·√(p0(1−p0) + p1(1−p1)) )² / δ²
p1 = p0 + δ,  p̄ = (p0 + p1) / 2,  α = 0.05 (two-sided), power 1−β = 0.80, so z = 1.960 and 0.842
runs per class N = ⌈ 2n / (1 − a) ⌉   (a = live ablation rate; ablation-control runs are not in the split)
ablation-control runs in that traffic ≈ a · N
```

Worked values with minimum detectable lift δ = +0.10. `p0` is the placeholder baseline until Phase 0 live baselines (P0.2) are registered. The registered `p0` replaces it before the first A/B row, and `n` is recomputed with this formula.

| p0 | δ | n per arm | N per class at a = 0.05 | N per class at a = 0.10 | Ablation-control runs at 0.05 / 0.10 |
| --- | --- | --- | --- | --- | --- |
| 0.50 | 0.10 | 388 | 817 | 863 | ≈ 41 / ≈ 86 |
| **0.60** | **0.10** | **356** | **750** | **792** | **≈ 38 / ≈ 79** |
| 0.70 | 0.10 | 294 | 619 | 654 | ≈ 31 / ≈ 65 |
| 0.60 | 0.05 | 1471 | 3097 | 3269 | ≈ 155 / ≈ 327 |

The two candidate rates change required traffic by about 5%. **P1-S5 (the live A/B) is blocked until P1-C3 is resolved.** A docs-or-test slice must show which rate is live, citing a run or a test. The test registers one `a`, and the ablation share must match the live rate. Until then neither value changes, and both stay T3. P1-S0 to P1-S4 are not blocked.

### 4. Evidence required to replace the control

A candidate may become the default only when all of these hold, each linked in a CTO decision record:
1. Both registered classes are `established_positive` on the confirmatory interval, with the control arm inside its noise band.
2. The cost no-regression rule holds, and the other-class rule holds for every class where it becomes default.
3. The A/B ran with the ablation share unchanged.
4. A non-owner supplied the evidence link and a verifier confirmed it.

### 5. Tier entry and import boundary

| Surface | Tier | Mechanism |
| --- | --- | --- |
| Ranker artifact (parameters and weights, its version id, the registered arm config) | **T2** | Versioned config. Human approval plus golden-set and A/B comparison ([ADR-0005](0005-self-modification-boundary.md) line 26). Never written by a run or job. |
| `RetrievalConfig` values and `rule_based` weights | **T2** | As above. Changing them changes the control (§1). |
| Retrieval caches and the skill index | **T0** | Derived and rebuildable (`retrieval/cache.py`, `retrieval/index.py`). Any candidate-derived index data is keyed by ranker version. |
| Retrievable set, promotion thresholds, ablation rate, finiteness of cap and retirement threshold | **T3** | Unchanged. A ranker cannot reach them. |

- **Intended tier of `recertia.retrieval`.** It is T2 as a policy surface. Its derived caches and index stay T0. The existing T0 entry at `tiers.py:24` is the inconsistency, and this ADR states the intent. A follow-up code slice (P1-S1 or a dedicated tier slice) changes `tiers.py` so the ranker has an explicit entry. An untiered mutable surface is a review blocker (ADR-0005 line 51). **This PR changes no code.**
- **`recertia.retrieval` joins `t3-unreachable`: yes.** It must not import `recertia.governance`, `recertia.evals.ablation`, `recertia.evals.interventions` or `recertia.evals.faithfulness`. The contract adds it to `source_modules` (`pyproject.toml:152-158`). It imports none of them today, so the added line cannot break the contract. That change goes in a later code slice, with a CTO review of the `pyproject.toml` contract. **This PR does not touch `pyproject.toml`.**

### 6. Training labels, held-out separation, versioning, fallback, rollback

- **Labels.** A learned ranker is trained only on labels from required non-`judge` criteria (ADR-0006 decision 2; `references.md` §1.8) and from the ablation arm and review queue. Judge-only or `true` certification never provides a label.
- **Held-out separation.** Evaluation runs, golden fixtures and the held-out split (`evals/heldout_manifest.py`, `tests/boundary/test_heldout_not_committed.py`) never supply training labels. Labels come only from runs finished before the A/B registration time. The A/B window contains no run whose label could have been used for training. No raw task or request text is committed with a ranker artifact.
- **Version per run.** Every run records `retrieval_arm` and `ranker_version` in its manifest (P1-S2). `rule_based` runs record `rule_based@v1`. A candidate records its artifact hash.
- **Automatic fallback.** A missing artifact, version mismatch, exception, timeout or non-finite score returns the `rule_based` result for that call and records a `fallback_reason`. Fallback calls stay in the candidate arm for analysis (intention to treat), and the rate counts toward the 2% abort rule in §3.
- **Rollback by one flip.** One policy key (`retrieval.policy`, default `rule_based@v1`) selects the policy. Setting it to `rule_based@v1` sends every new run to the control. No migration is needed, because the index and skills do not depend on the ranker.
- **No ranker write path.** Nodes and jobs cannot write ranker artifacts, labels or arm config. Fine-tuning and RL stay out of scope (§18 stays as amended below).

### 7. Scope amendments in this change

- `architecture/remaining-work.md` lines 21-22 and 49-52: a learned retrieval ranker is no longer deferred. It is in scope only as an arm against `rule_based`, by Rob's 2026-12-11 override (Phase 1–4 may proceed without waiting for Phase 0).
- `architecture/measurement-and-scope.md:54`: the "Learned retrieval ranker" row is marked amended on the same basis.
- `references.md` lines 271, 620 and 647 mention "the deferred learned ranker" as historical notes. They are not edited here, and any absorb into `references.md` is a separate CTO decision.

## Consequences

- P1-S1 to P1-S4 can start once this lands. They are the `RetrievalPolicy` interface with a byte-identical `rule_based` wrapper and golden-ranking pin, the run-manifest fields and deterministic assignment, the offline replay harness (ADR-0011), and the first candidate in shadow only. P1-S5 waits for P1-C3. P1-S6 is the fallback and rollback test with a live drill.
- Any retrieval change that merges before this ADR is a veto. A candidate that is untiered, run-writable or assigned from run-reachable code is a veto. So is any change that shrinks the ablation arm, or a ranker trained on judge-only labels.
- `research-synthesis` has no live traffic yet (`remaining-work.md` §10, item 4). If it still has none when P1-S5 is ready, the test cannot meet the two-class rule. The fix is an amendment naming another class, never a one-class result.
- The numbers in §3 are a plan, not a result. No lift for any ranker is claimed here, and no external paper's numbers are used as Recertia results.
