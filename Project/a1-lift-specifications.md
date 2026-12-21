# Specifications: a1 causal_lift Confirmatory Window

**Assumption:** a1 — Machine-checkable repo-chore domains show positive causal_lift from skill retrieval vs a retrieval-suppressed control.  
**Pre-registration date:** 2026-12-21 (lock before first live observation).  
**Status until result:** under evaluation.

## 1. Primary estimand

```text
causal_lift = first_attempt_success(treatment) − first_attempt_success(control)
```

- Unit of analysis: episode (one Goal walk).
- Success definition: reached distill with `attempt_no == 1` (specs §11).
- Reported as a Newcombe–Wilson difference interval at level 0.95.
- Status rules (already implemented in `evals/statistics.py`):
  - `established_positive` if interval.low > 0 and independent_runs ≥ min_independent_runs
  - `established_negative` if interval.high < 0 and floor met
  - `not_established` if interval spans zero
  - `low_run_count` if the interval would otherwise establish but independent runs < floor
  - `insufficient_data` if either arm has zero trials

## 2. Arms

| Arm | Definition | Assignment |
|-----|------------|------------|
| Treatment | Full MemoryBundle retrieval | Default |
| Control | Retrieval suppressed (`retrieve` returns empty bundle, `suppressed=True`); otherwise identical | Stratified Bernoulli at `ablation_rate` (default 0.05), assigned at intake |

Exclusions (never sampled into control, and excluded from lift sample):
- Eval fixtures (`is_eval_fixture=True`)
- Tasks with external side effects
- Explicit caller-supplied skills

Practice and shadow arms are also filtered out of the user-facing lift calculation.

## 3. Pre-registered parameters

| Parameter | Value | Notes |
|-----------|-------|-------|
| Task class | `repo-chore` | Locked |
| Ablation rate | 0.1 (live value from policy/default.json budgets.ablation_rate; code fallback is 0.05) | Changing this is T3 |
| Confidence level | 0.95 | Newcombe–Wilson |
| min_independent_runs | Policy default (currently 5) or higher if pre-registered | Below this, status cannot be established_* |
| Noise band ε | To be set from a short baseline control rate (half-width) or explicitly locked at 0.05 | Control leaving the band voids the window |
| Window close | Both arms ≥ 30 trials **or** 14 counted days with ≥ 15 trials per arm (whichever comes later) | Adjustable before first row; lock once traffic starts |

## 4. What counts as a valid observation

A row enters the lift sample only if:
- It is a normal production run (not a fixture, not practice, not shadow, not faithfulness-tagged).
- It has a recorded `arm` of `treatment` or `control`.
- Success is defined by the first-attempt criterion above.
- The run occurred after the pre-registration timestamp.

## 5. Control-arm integrity

- The control arm must remain inside the pre-registered noise band relative to its baseline rate.
- If the control rate leaves the band, the window is void and must be restarted or explicitly re-registered.
- The ablation rate itself is T3 and must not be altered by improvement-plane code.

## 6. Reporting rules

- Never report a point estimate alone.
- Always report trial counts for both arms, the interval, the method, and the status.
- “Not established” is the correct language when the interval spans zero.
- A correct implementation is allowed to discover a null or negative result; that outcome is recorded, not hidden.

## 7. Artifacts to produce at close

- Raw trial counts (treatment successes/trials, control successes/trials).
- Estimate and [low, high] interval.
- Status string.
- Confirmation of noise-band compliance.
- Snapshot id and model version (if available).
- Optional ledger entry (`action=lift_report`).

## 8. Relationship to other claims

- This window addresses only a1.
- a2 (evidence floor), a3 (self-modification boundary), and a4 (judge false-pass) remain separate.
- Closing this window does not affect the operator-GA cadence interpretation already recorded on 2026-12-21.
