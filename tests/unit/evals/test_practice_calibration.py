"""Practice calibration eval hook on fixtures (WO-rec-20261216-06, P2-B6)."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from recertia.app.jobs import JobDispatch, JobService
from recertia.evals.practice_calibration import (
    bin_index,
    load_emitted_items,
    order_stability,
    practice_calibration_report,
)
from recertia.jobs import JobBudget, build_job_runner
from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore
from recertia.memory.procedural.store import SkillStore
from recertia.policy_load import load_policy
from recertia.ports.identity import Principal

SELECTION_FILE = "_selection.json"


def _cluster_name(tag: str) -> str:
    return f"practice-cluster-{tag}.json"


def _plant(
    root: Path,
    items: list[dict[str, Any]],
    *,
    stale: list[dict[str, Any]] | None = None,
) -> Path:
    """Write curriculum files plus _selection.json listing `items` in the given order."""

    root.mkdir(parents=True, exist_ok=True)
    for item in items + (stale or []):
        body = {"skill_id": item["file"][:-5], **{k: v for k, v in item.items() if k != "file"}}
        (root / item["file"]).write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    selection = {
        "selection_reason": "fail_cluster_band",
        "dropped_count": 0,
        "estimator_version": "fixture",
        "ordering": "fixture",
        "files": [item["file"] for item in items],
        "items": [{"file": item["file"]} for item in items],
    }
    (root / SELECTION_FILE).write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
    return root


def _cluster(tag: str, predicted: float, task_class: str, *, solved: int, attempts: int) -> dict[str, Any]:
    return {
        "file": _cluster_name(tag),
        "predicted_success": predicted,
        "attempts": attempts,
        "solved": solved,
        "uncalibrated": False,
        "task_class": task_class,
        "signature": f"execution::{tag}",
    }


# Planted: 0.2 solved, 0.5 failed, 0.8 solved.
_PLANTED = [
    _cluster("aaaa", 0.2, "tc_a", solved=1, attempts=8),
    _cluster("bbbb", 0.5, "tc_b", solved=4, attempts=8),
    _cluster("cccc", 0.8, "tc_c", solved=7, attempts=8),
]
_PLANTED_OUTCOMES = {_cluster_name("aaaa"): True, _cluster_name("bbbb"): False, _cluster_name("cccc"): True}
# (0.2-1)^2 + (0.5-0)^2 + (0.8-1)^2 = 0.64 + 0.25 + 0.04 = 0.93; / 3 = 0.31
_PLANTED_BRIER = 0.31


def _bin_counts(bins: list[dict[str, Any]]) -> list[int]:
    return [b["count"] for b in bins]


def test_dw1_planted_curriculum_returns_known_brier_and_bin_counts(tmp_path: Path) -> None:
    curr = _plant(tmp_path / "curr", _PLANTED)
    report = practice_calibration_report(curr, _PLANTED_OUTCOMES)
    cal = report["calibration"]
    assert cal["status"] == "ok"
    assert cal["n_scored"] == 3
    assert cal["brier"] == pytest.approx(_PLANTED_BRIER)
    assert _bin_counts(cal["bins"]) == [0, 1, 1, 0, 1]
    assert [(b["lower"], b["upper"]) for b in cal["bins"]] == [
        (0.0, 0.2),
        (0.2, 0.4),
        (0.4, 0.6),
        (0.6, 0.8),
        (0.8, 1.0),
    ]
    assert cal["bins"][1]["observed_rate"] == 1.0
    assert cal["bins"][2]["observed_rate"] == 0.0
    assert cal["unmatched_items"] == []


def test_dw1_outcomes_as_records_keyed_by_skill_id(tmp_path: Path) -> None:
    curr = _plant(tmp_path / "curr", _PLANTED)
    records = [
        {"skill_id": name[:-5], "outcome": outcome} for name, outcome in _PLANTED_OUTCOMES.items()
    ]
    cal = practice_calibration_report(curr, records)["calibration"]
    assert cal["status"] == "ok"
    assert cal["brier"] == pytest.approx(_PLANTED_BRIER)


def test_dw1_stale_files_not_listed_in_selection_are_ignored(tmp_path: Path) -> None:
    stale = [_cluster("dead", 0.9, "tc_old", solved=9, attempts=9)]
    curr = _plant(tmp_path / "curr", _PLANTED, stale=stale)
    outcomes = {**_PLANTED_OUTCOMES, _cluster_name("dead"): False}
    report = practice_calibration_report(curr, outcomes)
    assert report["emitted_count"] == 3
    assert report["calibration"]["brier"] == pytest.approx(_PLANTED_BRIER)


@pytest.mark.parametrize(
    ("predicted", "expected"),
    [
        (0.0, 0),
        (0.1999, 0),
        (0.2, 1),
        (0.3999, 1),
        (0.4, 2),
        (0.5, 2),
        (0.6, 3),
        (0.7999, 3),
        (0.8, 4),
        (1.0, 4),
    ],
)
def test_dw1_bin_boundaries_are_exact(predicted: float, expected: int) -> None:
    assert bin_index(predicted) == expected


@pytest.mark.parametrize("predicted", [-0.1, 1.1])
def test_dw1_bin_index_rejects_out_of_range(predicted: float) -> None:
    with pytest.raises(ValueError, match=r"predicted_success out of \[0, 1\]"):
        bin_index(predicted)


@pytest.mark.parametrize(
    "predicted",
    [None, True, False, "0.5"],
    ids=["missing", "true", "false", "string"],
)
def test_dw1_load_emitted_items_rejects_non_numeric_predicted_success(
    tmp_path: Path, predicted: Any
) -> None:
    curr = _plant(
        tmp_path / "curr",
        [{"file": "practice-cluster-bad.json", "predicted_success": 0.5}],
    )
    body = json.loads((curr / "practice-cluster-bad.json").read_text(encoding="utf-8"))
    body["predicted_success"] = predicted
    (curr / "practice-cluster-bad.json").write_text(
        json.dumps(body, indent=2) + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="predicted_success missing or not a number"):
        load_emitted_items(curr)


def test_dw1_boundary_values_land_in_expected_bins(tmp_path: Path) -> None:
    items = [
        {"file": "practice-0.json", "predicted_success": 0.0, "uncalibrated": True},
        {"file": "practice-1.json", "predicted_success": 0.2, "uncalibrated": True},
        {"file": "practice-2.json", "predicted_success": 0.5, "uncalibrated": True},
        {"file": "practice-3.json", "predicted_success": 0.8, "uncalibrated": True},
        {"file": "practice-4.json", "predicted_success": 1.0, "uncalibrated": True},
    ]
    curr = _plant(tmp_path / "curr", items)
    outcomes = {item["file"]: True for item in items}
    cal = practice_calibration_report(curr, outcomes)["calibration"]
    assert _bin_counts(cal["bins"]) == [1, 1, 1, 0, 2]


def test_dw1_by_task_class_groups_after_per_item_join(tmp_path: Path) -> None:
    items = [
        _cluster("aaaa", 0.2, "tc_a", solved=1, attempts=8),
        _cluster("bbbb", 0.5, "tc_a", solved=4, attempts=8),
        _cluster("cccc", 0.8, "tc_c", solved=7, attempts=8),
    ]
    curr = _plant(tmp_path / "curr", items)
    cal = practice_calibration_report(curr, _PLANTED_OUTCOMES)["calibration"]
    grouped = cal["by_task_class"]
    assert grouped["tc_a"]["n"] == 2
    assert grouped["tc_a"]["brier"] == pytest.approx((0.64 + 0.25) / 2)
    assert grouped["tc_c"]["n"] == 1
    assert grouped["tc_c"]["brier"] == pytest.approx(0.04)


@pytest.mark.parametrize("outcomes", [None, {}, [], {"practice-cluster-ffff.json": True}])
def test_dw2_no_per_item_outcomes_reports_unavailable(tmp_path: Path, outcomes: Any) -> None:
    curr = _plant(tmp_path / "curr", _PLANTED)
    report = practice_calibration_report(curr, outcomes)
    cal = report["calibration"]
    assert cal["status"] == "unavailable"
    assert cal["brier"] is None
    assert cal["n_scored"] == 0
    assert _bin_counts(cal["bins"]) == [0, 0, 0, 0, 0]
    assert cal["unmatched_items"] == [item["file"] for item in _PLANTED]
    # Band share does not need outcomes and is still reported.
    assert report["band_share"] == 1.0


def test_dw3_outcomes_keyed_only_by_task_class_do_not_join(tmp_path: Path) -> None:
    items = [
        _cluster("aaaa", 0.3, "tc_shared", solved=2, attempts=8),
        _cluster("bbbb", 0.7, "tc_shared", solved=6, attempts=8),
    ]
    curr = _plant(tmp_path / "curr", items)
    cal = practice_calibration_report(curr, {"tc_shared": True})["calibration"]
    assert cal["status"] == "unavailable"
    assert cal["n_scored"] == 0
    assert cal["unmatched_items"] == [_cluster_name("aaaa"), _cluster_name("bbbb")]

    records = [{"task_class": "tc_shared", "outcome": True}]
    cal = practice_calibration_report(curr, records)["calibration"]
    assert cal["status"] == "unavailable"
    assert cal["n_scored"] == 0


def test_dw3_outcome_keyed_to_one_item_scores_only_that_item(tmp_path: Path) -> None:
    items = [
        _cluster("aaaa", 0.3, "tc_shared", solved=2, attempts=8),
        _cluster("bbbb", 0.7, "tc_shared", solved=6, attempts=8),
    ]
    curr = _plant(tmp_path / "curr", items)
    cal = practice_calibration_report(curr, {_cluster_name("bbbb"): True})["calibration"]
    assert cal["status"] == "ok"
    assert cal["n_scored"] == 1
    assert cal["brier"] == pytest.approx(0.09)
    assert cal["unmatched_items"] == [_cluster_name("aaaa")]


def test_dw3_helper_never_reads_task_class_from_outcomes() -> None:
    import recertia.evals.practice_calibration as module

    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    for fn_name in ("_outcome_index", "_match"):
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
        strings = {n.value for n in ast.walk(fn) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        attrs = {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute)}
        assert "task_class" not in strings
        assert "task_class" not in attrs


def test_dw4_band_share_counts_inclusive_bounds_on_unrounded_estimate(tmp_path: Path) -> None:
    items = [
        _cluster("aaaa", 0.2, "tc_a", solved=1, attempts=8),  # 0.2 in
        _cluster("bbbb", 0.8, "tc_b", solved=7, attempts=8),  # 0.8 in
        _cluster("cccc", 0.1, "tc_c", solved=0, attempts=8),  # 0.1 out
        _cluster("dddd", 0.9, "tc_d", solved=8, attempts=8),  # 0.9 out
        {
            "file": "practice-0.json",
            "predicted_success": 0.5,
            "attempts": 0,
            "solved": 0,
            "uncalibrated": True,
        },
    ]
    curr = _plant(tmp_path / "curr", items)
    report = practice_calibration_report(curr, None)
    assert report["emitted_count"] == 5
    assert report["in_band_count"] == 3
    assert report["band_share"] == pytest.approx(3 / 5)


def test_dw4_band_share_uses_unrounded_counts_not_rounded_value(tmp_path: Path) -> None:
    # solved=1, attempts=9 -> unrounded 2/11 = 0.1818.. < 0.2, out of band, even though the stored
    # rounded value is 0.2, which would count as in band.
    items = [_cluster("aaaa", 0.2, "tc_a", solved=1, attempts=9)]
    curr = _plant(tmp_path / "curr", items)
    assert practice_calibration_report(curr, None)["band_share"] == 0.0


def test_dw4_band_share_none_when_nothing_emitted(tmp_path: Path) -> None:
    curr = _plant(tmp_path / "curr", [])
    report = practice_calibration_report(curr, None)
    assert report["emitted_count"] == 0
    assert report["band_share"] is None
    assert report["calibration"]["status"] == "unavailable"


def test_dw4_order_stability_across_snapshots(tmp_path: Path) -> None:
    a = _plant(tmp_path / "a", _PLANTED)
    b = _plant(tmp_path / "b", list(_PLANTED))
    c = _plant(tmp_path / "c", [_PLANTED[1], _PLANTED[0], _PLANTED[2]])
    stable = practice_calibration_report(a, None, rerun_dirs=[b])["order_stability"]
    assert stable["status"] == "stable"
    assert stable["snapshots"] == 2
    unstable = practice_calibration_report(a, None, rerun_dirs=[b, c])["order_stability"]
    assert unstable["status"] == "unstable"
    single = practice_calibration_report(a, None)["order_stability"]
    assert single["status"] == "unavailable"
    assert order_stability([["x"], ["x"]])["status"] == "stable"
    assert order_stability([["x"], ["y"]])["status"] == "unstable"


def _write_case(store: EpisodicStore, case_id: str, task_class: str, *, solved: bool, dead: bool) -> None:
    store.write(
        CaseRecord(
            case_id=case_id,
            run_id=f"run-{case_id}",
            attempt_no=1,
            task_class=task_class,
            outcome="solved" if solved else "failed",  # type: ignore[arg-type]
            failure_class=None if solved else "execution",
            approach="strategy:scratch",
            dead_end=DeadEnd(approach="scratch", why_failed=f"{task_class} failure") if dead else None,
            session_id="s1" if int(case_id.rsplit("-", 1)[1]) % 2 == 0 else "s2",
        )
    )


def _run_practice(tmp_path: Path) -> Any:
    episodic = EpisodicStore(tmp_path / "episodic")
    for tc, solved, failed in (("tc_low", 2, 6), ("tc_mid", 4, 4), ("tc_high", 7, 3)):
        for i in range(solved):
            _write_case(episodic, f"{tc}-s-{i}", tc, solved=True, dead=False)
        for i in range(failed):
            _write_case(episodic, f"{tc}-f-{i}", tc, solved=False, dead=True)
    policy = load_policy()
    store = SkillStore(tmp_path / "skills")
    runner = build_job_runner(store, runs_root=tmp_path / "jobs", policy=policy)
    try:
        dispatch = JobDispatch(
            store=store,
            runner=runner,
            budget=JobBudget(),
            policy=policy,
            runs_root=tmp_path,
            lineage=SimpleNamespace(index=None, queue=None),
        )
        return JobService(pdp=None).run(Principal.local_operator(), "practice", dispatch=dispatch)
    finally:
        runner.close()


def test_dw4_real_curriculum_output_unchanged_by_report(tmp_path: Path) -> None:
    result = _run_practice(tmp_path)
    assert len(result.proposals) == 3
    curr = tmp_path / "practice-curriculum"
    before = {p.name: p.read_bytes() for p in sorted(curr.iterdir())}
    selection = json.loads(before[SELECTION_FILE])
    report = practice_calibration_report(curr, None)
    rerun = practice_calibration_report(curr, None, rerun_dirs=[curr])
    after = {p.name: p.read_bytes() for p in sorted(curr.iterdir())}
    assert after == before
    assert [item.file for item in load_emitted_items(curr)] == selection["files"]
    assert report["band_share"] == 1.0
    assert report["calibration"]["status"] == "unavailable"
    assert rerun["order_stability"]["status"] == "stable"
