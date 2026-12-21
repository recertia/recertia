# Technical Implementation Plan: a1 causal_lift Live Window

**Goal:** Produce the first stable Newcombe–Wilson interval for `causal_lift` on real `repo-chore` traffic (treatment vs retrieval-suppressed control).  
**Status of claim:** remains `under evaluation` until the interval is recorded; a null or “not established” is a valid outcome.  
**Date:** 2026-12-21

## Scope

This plan covers only the research-outcome window for assumption `a1`. It does not expand Table I, does not claim compounding, and does not change the operator-GA gate interpretation.

## Pre-conditions (already true)

- Ablation arm assignment shipped (`src/recertia/evals/ablation.py`, default rate 0.05, T3).
- `causal_lift` + Newcombe–Wilson difference shipped (`src/recertia/evals/statistics.py`).
- Metric aggregation and “not established” rule shipped (`src/recertia/evals/metrics.py`, `src/recertia/cli/lift.py`, `scripts/weekly_metrics_report.py`).
- Task class and example criteria locked (`evals/probes/repo-chore.json`, golden fixtures).
- Fixtures and synthetic rows are correctly excluded from the lift sample.

## Phase 0 — Pre-registration (before first live row)

1. Record the confirmatory design in a short note or ledger entry (see `a1-lift-specifications.md`).
2. Lock:
   - Primary metric: first-attempt success difference
   - Control definition: retrieval suppressed
   - Noise band ε
   - `min_independent_runs` (policy default or explicit higher floor)
   - Task class: `repo-chore`
   - Window close rule (minimum trials per arm or calendar + trial floor)
3. Confirm the ablation rate that will be active on the host (default 0.05 or a reviewed T3 change).

## Phase 1 — Host setup

1. Clone `recertia/recertia` on a host that can run containers.
2. Set environment:
   - `RECERTIA_EXECUTION_BACKEND=container`
   - Non-stub model credentials (OpenRouter or direct)
   - Optional: distinct `RECERTIA_VERIFIER_MODEL_ID` (useful later for a4)
3. Initialize local state:
   ```bash
   recertia init   # or equivalent first-run setup
   mkdir -p .recertia
   ```
4. Smoke-test the harness on synthetic/fixture data only (does not count toward the window):
   ```bash
   recertia probes run --probes evals/probes/repo-chore.json
   python3 scripts/weekly_metrics_report.py --eval-db .recertia/evals.db --output /tmp/smoke.json
   ```
   Expect “not established” or insufficient data. Confirm the path runs.

## Phase 2 — Generate the live window

1. Drive real (non-fixture) `repo-chore` tasks against a real or realistic repository.
   - Source tasks from the probe/golden templates turned into ordinary Goals (see setup script).
   - Or accept natural operator traffic of the same class.
2. Ensure every run is a normal production run so the ablation sampler can assign control.
   - Do **not** mark them as eval fixtures.
   - Do **not** supply explicit skills that force exclusion.
3. Continue until both arms have accumulated enough trials to meet the pre-registered floor (or the window close rule fires).
4. Periodically inspect:
   ```bash
   recertia lift --task-class repo-chore --eval-db .recertia/evals.db
   ```
   Or the weekly report script.

## Phase 3 — Close and record

1. When the window closes, capture:
   - Treatment successes/trials
   - Control successes/trials
   - Estimate
   - Interval [low, high] and method
   - Status (`established_positive`, `not_established`, `low_run_count`, `insufficient_data`)
   - Confirmation that control rate stayed inside the pre-registered noise band
2. Write the result into:
   - `docs/assumptions.md` (status update for a1)
   - A short paper status note (or direct paper section if the interval is stable)
   - Optional ledger entry via `recertia lift --ledger ...`
3. If the interval excludes zero in the positive direction **and** the run floor is met → status may move to `supported`.  
   Otherwise record the honest “not established” or negative result. Both are reportable.

## Success criteria for this plan

- A non-empty control arm exists in the live eval store.
- `recertia lift` (or weekly metrics report) prints a real interval or an explicit insufficient-data reason on live rows.
- The outcome is recorded with trial counts and the pre-registered design parameters.
- No fixture or synthetic rows are counted toward the claim.

## Out of scope

- Changing the ablation rate without a T3 review.
- Using golden fixtures as the lift sample.
- Claiming compounding or expanding Table I.
- a2, a3, a4, or Dream-46 decisions (separate workstreams).
