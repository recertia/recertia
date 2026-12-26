"""build_metric_report snapshot pairing and Bernoulli fallback (specs §19).

EvalStore.variance_inputs already locks the SQL path. Weekly / CLI reports go
through metric_rows → build_metric_report, which had no equivalent test: a
list-zip of per-arm snapshot lists would invent a paired gap on misaligned ids.
"""

from __future__ import annotations

from recertia.evals.metrics import build_metric_report


def _row(
    *,
    arm: str,
    snapshot_id: str,
    success: bool,
    fixture: bool = False,
    strategy: str | None = None,
) -> dict[str, object]:
    return {
        "arm": arm,
        "snapshot_id": snapshot_id,
        "first_attempt_success": success,
        "is_eval_fixture": fixture,
        "strategy": strategy,
    }


def test_misaligned_snapshots_pair_on_intersection_only() -> None:
    """Treatment {s1,s2,s3} vs control {s2,s3,s4} pairs s2 and s3 only."""

    rows = [
        _row(arm="treatment", snapshot_id="s1", success=True),
        _row(arm="treatment", snapshot_id="s2", success=True),
        _row(arm="treatment", snapshot_id="s3", success=False),
        _row(arm="control", snapshot_id="s2", success=False),
        _row(arm="control", snapshot_id="s3", success=False),
        _row(arm="control", snapshot_id="s4", success=True),
        # Filtered before arms form; must not add a phantom snapshot.
        _row(arm="treatment", snapshot_id="s1", success=True, fixture=True),
        _row(
            arm="treatment",
            snapshot_id="s5",
            success=True,
            strategy="faithfulness:empty",
        ),
        _row(arm="practice", snapshot_id="s1", success=True),
        _row(arm="shadow", snapshot_id="s1", success=True),
    ]
    report = build_metric_report(rows, snapshot_id="report", min_independent_runs=2)
    lift = report.causal_lift
    assert lift is not None
    assert lift.treatment_variance is not None
    assert lift.control_variance is not None
    assert lift.lift_variance is not None
    assert lift.treatment_variance.n_runs == 3
    assert lift.control_variance.n_runs == 3
    assert lift.treatment_variance.best_worst_gap == 1.0
    assert lift.lift_variance.n_runs == 2
    assert lift.lift_variance.best_rate == 1.0  # s2: 1.0 − 0.0
    assert lift.lift_variance.worst_rate == 0.0  # s3: 0.0 − 0.0
    assert lift.lift_variance.best_worst_gap == 1.0


def test_single_snapshot_uses_bernoulli_not_one_rate() -> None:
    """One snapshot with mixed 0/1 must not collapse to n_runs=1 / gap=0."""

    rows = [
        _row(arm="treatment", snapshot_id="s1", success=True),
        _row(arm="treatment", snapshot_id="s1", success=False),
        _row(arm="control", snapshot_id="s1", success=False),
        _row(arm="control", snapshot_id="s1", success=False),
    ]
    report = build_metric_report(rows, snapshot_id="s1", min_independent_runs=2)
    lift = report.causal_lift
    assert lift is not None
    assert lift.treatment_variance is not None
    assert lift.control_variance is not None
    assert lift.treatment_variance.n_runs == 2
    assert lift.treatment_variance.best_rate == 1.0
    assert lift.treatment_variance.worst_rate == 0.0
    assert lift.treatment_variance.best_worst_gap == 1.0
    assert lift.control_variance.n_runs == 2
    assert lift.lift_variance is None


def test_one_arm_with_two_snapshots_still_uses_snapshot_rates() -> None:
    """Either arm ≥2 snapshots selects snapshot rates, not Bernoulli for that arm."""

    rows = [
        _row(arm="treatment", snapshot_id="s1", success=True),
        _row(arm="treatment", snapshot_id="s2", success=False),
        _row(arm="control", snapshot_id="s1", success=False),
        _row(arm="control", snapshot_id="s1", success=True),
    ]
    report = build_metric_report(rows, snapshot_id="report", min_independent_runs=2)
    lift = report.causal_lift
    assert lift is not None
    assert lift.treatment_variance is not None
    assert lift.control_variance is not None
    assert lift.lift_variance is not None
    assert lift.treatment_variance.n_runs == 2
    assert lift.control_variance.n_runs == 1
    assert lift.control_variance.best_worst_gap == 0.0
    assert lift.lift_variance.n_runs == 1
    assert lift.lift_variance.best_rate == 0.5  # s1: 1.0 − 0.5
