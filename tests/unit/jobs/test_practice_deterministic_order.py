"""Practice deterministic ordering, content-addressed names, _selection.json (WO-rec-20261216-04, P2-B4)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from recertia.app.jobs import JobDispatch, JobService
from recertia.jobs import JobBudget, build_job_runner
from recertia.jobs.practice_estimate import ESTIMATOR_VERSION
from recertia.jobs.workers import practice_from_fail_clusters, practice_from_one_offs
from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore
from recertia.memory.procedural.store import SkillStore
from recertia.policy_load import load_policy
from recertia.ports.identity import Principal

SELECTION_FILE = "_selection.json"


@dataclass
class _ClusterRow:
    signature: str
    task_class: str
    n_runs: int = 3


class _FakeIndex:
    """In-memory IndexReader for estimates that need many attempts."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def list_index(self) -> list[dict[str, Any]]:
        return list(self._rows)


def _index_rows(task_class: str, *, solved: int, attempts: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for i in range(attempts):
        rows.append(
            {
                "task_class": task_class,
                "outcome": "solved" if i < solved else "failed",
                "failure_class": None if i < solved else "execution",
                "approach": "strategy:scratch",
            }
        )
    return rows


def _write_case(
    store: EpisodicStore,
    case_id: str,
    *,
    task_class: str,
    outcome: str = "failed",
    failure_class: str | None = "execution",
    dead_end_why: str | None = None,
    session_id: str = "s1",
) -> None:
    store.write(
        CaseRecord(
            case_id=case_id,
            run_id=f"run-{case_id}",
            attempt_no=1,
            task_class=task_class,
            outcome=outcome,  # type: ignore[arg-type]
            failure_class=failure_class,
            approach="strategy:scratch",
            dead_end=(
                DeadEnd(approach="scratch", why_failed=dead_end_why)
                if dead_end_why is not None
                else None
            ),
            session_id=session_id,
        )
    )


def _plant_task_class(
    store: EpisodicStore,
    task_class: str,
    *,
    solved: int,
    failed: int,
    make_eligible_cluster: bool = False,
) -> None:
    for i in range(solved):
        _write_case(
            store,
            f"{task_class}-s-{i}",
            task_class=task_class,
            outcome="solved",
            failure_class=None,
        )
    for i in range(failed):
        _write_case(
            store,
            f"{task_class}-f-{i}",
            task_class=task_class,
            outcome="failed",
            failure_class="execution",
            dead_end_why=f"{task_class} failure" if make_eligible_cluster else None,
            session_id="s1" if i % 2 == 0 else "s2",
        )


def _run_job(tmp_path: Path, job_name: str, *, dry_run: bool = False) -> Any:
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
            dry_run=dry_run,
        )
        return JobService(pdp=None).run(
            Principal.local_operator(),
            job_name,
            dispatch=dispatch,
        )
    finally:
        runner.close()


def _expected_name(task_class: str, signature: str) -> str:
    digest = hashlib.sha256(f"{task_class}\n{signature}".encode("utf-8")).hexdigest()[:12]
    return f"practice-cluster-{digest}.json"


def _emitted(proposals: list[Any]) -> list[tuple[str, str]]:
    return [(p.skill_id, Path(p.payload["curriculum_path"]).name) for p in proposals]


def _classes(proposals: list[Any]) -> list[str]:
    return [p.payload["task_class"] for p in proposals]


# Three calibrated classes plus one uncalibrated class, with distinct distances to 0.5.
_MIXED = [
    # (task_class, solved, failed, n_runs): raw p, |p-0.5|
    ("tc_low", 1, 7, 3),  # 0.2, 0.3
    ("tc_mid", 4, 4, 3),  # 0.5, 0.0
    ("tc_high", 6, 2, 3),  # 0.7, 0.2
    ("tc_few", 1, 1, 3),  # uncalibrated 0.5, 0.0
]


def _mixed_fixture(root: Path) -> tuple[EpisodicStore, list[_ClusterRow]]:
    store = EpisodicStore(root / "episodic")
    rows = []
    for tc, solved, failed, n_runs in _MIXED:
        _plant_task_class(store, tc, solved=solved, failed=failed)
        rows.append(_ClusterRow(signature=f"execution::{tc}", task_class=tc, n_runs=n_runs))
    return store, rows


def test_dw1_three_insertion_orders_give_identical_order_and_file_names(tmp_path: Path) -> None:
    store, rows = _mixed_fixture(tmp_path)
    orders = [rows, list(reversed(rows)), [rows[2], rows[0], rows[3], rows[1]]]
    results = []
    for n, order in enumerate(orders):
        curr = tmp_path / f"curr{n}"
        proposals = practice_from_fail_clusters(order, curriculum_dir=curr, episodic=store)
        names = sorted(p.name for p in curr.iterdir())
        results.append((_emitted(proposals), names))
    assert results[0] == results[1] == results[2]
    emitted, names = results[0]
    # Nearest 0.5 first: tc_few and tc_mid at distance 0 (signature asc), then 0.7, then 0.2.
    assert [skill for skill, _ in emitted] == [
        "practice-cluster-"
        + hashlib.sha256(f"{tc}\nexecution::{tc}".encode()).hexdigest()[:12]
        for tc in ("tc_few", "tc_mid", "tc_high", "tc_low")
    ]
    assert names == sorted(name for _, name in emitted)
    assert all(skill + ".json" == name for skill, name in emitted)


def test_dw2_equal_distance_breaks_on_n_runs_descending(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    # 0.3 and 0.7 are both 0.2 away from 0.5; 0.25 and 0.75 are both 0.25 away.
    planted = [
        ("tc_a", 2, 6, 4),  # 3/10 = 0.3
        ("tc_b", 6, 2, 9),  # 7/10 = 0.7
        ("tc_c", 1, 6, 9),  # 2/9 = 0.2222 -> outside? (1+1)/(7+2) = 2/9 = 0.2222, keep
    ]
    rows = []
    for tc, solved, failed, n_runs in planted:
        _plant_task_class(store, tc, solved=solved, failed=failed)
        rows.append(_ClusterRow(signature=f"execution::{tc}", task_class=tc, n_runs=n_runs))
    proposals = practice_from_fail_clusters(rows, curriculum_dir=tmp_path / "c", episodic=store)
    # tc_c: 2/9, distance 0.2778 -> last. tc_b (n_runs 9) before tc_a (n_runs 4).
    assert _classes(proposals) == ["tc_b", "tc_a", "tc_c"]


def test_dw2_equal_distance_and_n_runs_break_on_signature_ascending(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _plant_task_class(store, "tc_x", solved=2, failed=6)  # 0.3
    _plant_task_class(store, "tc_y", solved=6, failed=2)  # 0.7
    rows = [
        _ClusterRow(signature="execution::zeta", task_class="tc_x", n_runs=5),
        _ClusterRow(signature="execution::alpha", task_class="tc_y", n_runs=5),
        _ClusterRow(signature="execution::mid", task_class="tc_x", n_runs=5),
    ]
    proposals = practice_from_fail_clusters(rows, curriculum_dir=tmp_path / "c", episodic=store)
    assert [p.payload["cluster_signature"] for p in proposals] == [
        "execution::alpha",
        "execution::mid",
        "execution::zeta",
    ]


def test_dw2_equal_distance_n_runs_and_signature_break_on_task_class_ascending(
    tmp_path: Path,
) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _plant_task_class(store, "tc_b", solved=2, failed=6)  # 0.3
    _plant_task_class(store, "tc_a", solved=6, failed=2)  # 0.7
    rows = [
        _ClusterRow(signature="execution::same", task_class="tc_b", n_runs=5),
        _ClusterRow(signature="execution::same", task_class="tc_a", n_runs=5),
    ]
    proposals = practice_from_fail_clusters(rows, curriculum_dir=tmp_path / "c", episodic=store)
    assert _classes(proposals) == ["tc_a", "tc_b"]
    names = {p.payload["curriculum_path"] for p in proposals}
    assert len(names) == 2  # same signature, different task_class -> different content names


def test_dw2_distance_uses_unrounded_p(tmp_path: Path) -> None:
    # Both round to 0.4444, but 4/9 (distance 0.055556) is nearer 0.5 than 523/1177 (0.055650).
    # The farther item has more n_runs and the smaller signature, so a rounded-distance
    # comparison would tie and put it first.
    fake = _FakeIndex(
        _index_rows("tc_exact", solved=3, attempts=7)
        + _index_rows("tc_near", solved=522, attempts=1175)
    )
    rows = [
        _ClusterRow(signature="execution::a_far", task_class="tc_near", n_runs=9),
        _ClusterRow(signature="execution::z_close", task_class="tc_exact", n_runs=3),
    ]
    curr = tmp_path / "c"
    proposals = practice_from_fail_clusters(rows, curriculum_dir=curr, episodic=fake)
    stored = [
        json.loads(Path(p.payload["curriculum_path"]).read_text(encoding="utf-8"))[
            "predicted_success"
        ]
        for p in proposals
    ]
    assert stored == [0.4444, 0.4444]
    assert _classes(proposals) == ["tc_exact", "tc_near"]


def test_dw2_uncalibrated_ties_with_calibrated_half(tmp_path: Path) -> None:
    # 5000/10001 rounds to 0.5 but is just under it; uncalibrated sits at exactly 0.5.
    fake = _FakeIndex(_index_rows("tc_round_half", solved=4999, attempts=9999))
    store_rows = fake.list_index()
    assert len(store_rows) == 9999
    rows = [
        _ClusterRow(signature="execution::a", task_class="tc_round_half", n_runs=9),
        _ClusterRow(signature="execution::b", task_class="tc_uncal", n_runs=3),
    ]
    proposals = practice_from_fail_clusters(rows, curriculum_dir=tmp_path / "c", episodic=fake)
    assert _classes(proposals) == ["tc_uncal", "tc_round_half"]


def test_dw3_cluster_file_names_follow_sha256_rule(tmp_path: Path) -> None:
    store, rows = _mixed_fixture(tmp_path)
    curr = tmp_path / "curr"
    proposals = practice_from_fail_clusters(rows, curriculum_dir=curr, episodic=store)
    for p in proposals:
        expected = _expected_name(p.payload["task_class"], p.payload["cluster_signature"])
        assert p.skill_id + ".json" == expected
        assert Path(p.payload["curriculum_path"]).name == expected
        body = json.loads(Path(p.payload["curriculum_path"]).read_text(encoding="utf-8"))
        assert body["skill_id"] == p.skill_id
    assert not (curr / "practice-cluster-0.json").exists()
    # Names with "::" and free text in the signature never leak into the path.
    weird = _ClusterRow(signature="execution::a/b c::d", task_class="tc/mid", n_runs=3)
    curr2 = tmp_path / "curr2"
    practice_from_fail_clusters([weird], curriculum_dir=curr2, episodic=store)
    assert [p.name for p in curr2.iterdir()] == [
        _expected_name("tc/mid", "execution::a/b c::d")
    ]


def test_dw3_one_off_names_and_input_order_unchanged(tmp_path: Path) -> None:
    reasons = ["zeta reason", "alpha reason", "mid reason"]
    curr = tmp_path / "oneoff"
    proposals = practice_from_one_offs(reasons, curriculum_dir=curr)
    assert [p.skill_id for p in proposals] == ["practice-0", "practice-1", "practice-2"]
    assert [p.payload["cluster_reason"] for p in proposals] == reasons
    assert sorted(p.name for p in curr.iterdir()) == [
        "practice-0.json",
        "practice-1.json",
        "practice-2.json",
    ]


def _selection(root: Path) -> dict[str, Any]:
    return json.loads((root / "practice-curriculum" / SELECTION_FILE).read_text(encoding="utf-8"))


@pytest.mark.parametrize("job_name", ["practice", "fail_cluster"])
def test_dw4_selection_lists_items_in_emitted_order_with_estimates(
    tmp_path: Path, job_name: str
) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    for tc, solved, failed in (("tc_low", 2, 6), ("tc_mid", 4, 4), ("tc_high", 7, 3)):  # 0.3, 0.5, 0.7
        _plant_task_class(episodic, tc, solved=solved, failed=failed, make_eligible_cluster=True)
    result = _run_job(tmp_path, job_name)
    assert len(result.proposals) == 3
    emitted_files = [p.skill_id + ".json" for p in result.proposals]
    emitted_classes = _classes(result.proposals)
    assert emitted_classes == ["tc_mid", "tc_high", "tc_low"]

    sel = _selection(tmp_path)
    assert sel["selection_reason"] == "fail_cluster_band"
    assert sel["files"] == emitted_files
    assert [item["file"] for item in sel["items"]] == emitted_files
    assert [item["task_class"] for item in sel["items"]] == emitted_classes
    for item, proposal in zip(sel["items"], result.proposals, strict=True):
        body = json.loads(
            (tmp_path / "practice-curriculum" / item["file"]).read_text(encoding="utf-8")
        )
        assert item["signature"] == proposal.payload["cluster_signature"]
        for key in ("predicted_success", "attempts", "solved", "uncalibrated"):
            assert item[key] == body[key]
    assert [item["predicted_success"] for item in sel["items"]] == [0.5, 0.6667, 0.3]


def test_dw4_one_off_selection_lists_one_offs_in_input_order(tmp_path: Path) -> None:
    result = _run_job(tmp_path, "practice")
    assert [p.skill_id for p in result.proposals] == ["practice-0"]
    sel = _selection(tmp_path)
    assert sel["selection_reason"] == "no_eligible_clusters"
    assert sel["files"] == ["practice-0.json"]
    assert sel["items"] == [
        {
            "file": "practice-0.json",
            "reason": "unsolved one-off cluster",
            "predicted_success": 0.5,
            "attempts": 0,
            "solved": 0,
            "uncalibrated": True,
        }
    ]


@pytest.mark.parametrize("job_name", ["practice", "fail_cluster"])
def test_dw5_selection_keeps_b3_fields_and_adds_files_and_ordering(
    tmp_path: Path, job_name: str
) -> None:
    normal = tmp_path / "normal"
    ep = EpisodicStore(normal / "episodic")
    _plant_task_class(ep, "tc_mid", solved=4, failed=4, make_eligible_cluster=True)
    _plant_task_class(ep, "tc_low", solved=0, failed=8, make_eligible_cluster=True)
    result = _run_job(normal, job_name)
    curr = normal / "practice-curriculum"
    assert sorted(p.name for p in curr.iterdir() if p.name != SELECTION_FILE) == [
        result.proposals[0].skill_id + ".json"
    ]
    sel = _selection(normal)
    assert set(sel) == {
        "selection_reason",
        "dropped_count",
        "estimator_version",
        "ordering",
        "files",
        "items",
    }
    assert sel["selection_reason"] == "fail_cluster_band"
    assert sel["dropped_count"] == 1
    assert sel["estimator_version"] == ESTIMATOR_VERSION
    assert sel["ordering"].startswith("nearest_to_0.5_first")
    assert sel["files"] == [result.proposals[0].skill_id + ".json"]
    assert [item["task_class"] for item in sel["items"]] == ["tc_mid"]

    dropped = tmp_path / "dropped"
    ep = EpisodicStore(dropped / "episodic")
    _plant_task_class(ep, "tc_low_1", solved=0, failed=8, make_eligible_cluster=True)
    _plant_task_class(ep, "tc_low_2", solved=0, failed=8, make_eligible_cluster=True)
    result = _run_job(dropped, job_name)
    sel = _selection(dropped)
    assert sel["selection_reason"] == "band_dropped_all_clusters"
    assert sel["dropped_count"] == 2
    assert sel["estimator_version"] == ESTIMATOR_VERSION
    if job_name == "fail_cluster":
        assert result.proposals == []
        assert sel["files"] == []
        assert sel["items"] == []
    else:
        assert sel["ordering"] == "input_order"
        assert sel["files"] == [p.skill_id + ".json" for p in result.proposals]
        assert all(name.startswith("practice-") for name in sel["files"])


@pytest.mark.parametrize("job_name", ["practice", "fail_cluster"])
def test_dw5_dry_run_writes_no_files_and_populates_job_result(
    tmp_path: Path, job_name: str
) -> None:
    ep = EpisodicStore(tmp_path / "episodic")
    _plant_task_class(ep, "tc_mid", solved=4, failed=4, make_eligible_cluster=True)
    _plant_task_class(ep, "tc_low", solved=0, failed=8, make_eligible_cluster=True)
    result = _run_job(tmp_path, job_name, dry_run=True)
    assert not (tmp_path / "practice-curriculum").exists()
    assert result.selection_reason == "fail_cluster_band"
    assert result.dropped_count == 1
    assert result.estimator_version == ESTIMATOR_VERSION
    assert len(result.proposals) == 1


def test_selection_record_replace_is_atomic_and_leaves_no_temp_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from recertia.jobs import practice_estimate
    from recertia.jobs.practice_estimate import PracticeSelection, write_selection_record

    curr = tmp_path / "practice-curriculum"
    write_selection_record(
        curr, PracticeSelection(selection_reason="no_eligible_clusters", dropped_count=0)
    )
    before = (curr / SELECTION_FILE).read_bytes()
    assert sorted(p.name for p in curr.iterdir()) == [SELECTION_FILE]

    def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("simulated crash before replace")

    monkeypatch.setattr(practice_estimate.os, "replace", _boom)
    with pytest.raises(OSError, match="simulated crash"):
        write_selection_record(
            curr, PracticeSelection(selection_reason="fail_cluster_band", dropped_count=2)
        )
    # The previous record is intact and the temp file is cleaned up.
    assert (curr / SELECTION_FILE).read_bytes() == before
    assert sorted(p.name for p in curr.iterdir()) == [SELECTION_FILE]

# CTO-rec review of r1: exactly equidistant pairs must tie on the distance and fall through
# to the Q10 tie-breaks. Binary-float |p-0.5| split these pairs by rounding noise.


def _pair_fixture(
    root: Path, first: tuple[str, int], second: tuple[str, int]
) -> EpisodicStore:
    store = EpisodicStore(root / "episodic")
    for tc, solved in (first, second):
        _plant_task_class(store, tc, solved=solved, failed=8 - solved)
    return store


def _both_orders(rows: list[_ClusterRow], store: EpisodicStore, root: Path) -> list[list[str]]:
    out = []
    for n, order in enumerate((rows, list(reversed(rows)))):
        proposals = practice_from_fail_clusters(
            order, curriculum_dir=root / f"tie{n}", episodic=store
        )
        out.append(_classes(proposals))
    return out


def test_r2_exact_tie_0_3_vs_0_7_breaks_on_n_runs_descending(tmp_path: Path) -> None:
    # 0.3 (solved=2, attempts=8) and 0.7 (solved=6, attempts=8): exact distance 1/5 each.
    store = _pair_fixture(tmp_path, ("tc_03", 2), ("tc_07", 6))
    rows = [
        _ClusterRow(signature="execution::tc_03", task_class="tc_03", n_runs=9),
        _ClusterRow(signature="execution::tc_07", task_class="tc_07", n_runs=4),
    ]
    assert _both_orders(rows, store, tmp_path) == [["tc_03", "tc_07"]] * 2


def test_r2_exact_tie_0_3_vs_0_7_equal_n_runs_breaks_on_signature_ascending(
    tmp_path: Path,
) -> None:
    store = _pair_fixture(tmp_path, ("tc_03", 2), ("tc_07", 6))
    rows = [
        _ClusterRow(signature="execution::aaa", task_class="tc_03", n_runs=5),
        _ClusterRow(signature="execution::zzz", task_class="tc_07", n_runs=5),
    ]
    assert _both_orders(rows, store, tmp_path) == [["tc_03", "tc_07"]] * 2


def test_r2_exact_tie_0_2_vs_0_8_equal_n_runs_breaks_on_signature_ascending(
    tmp_path: Path,
) -> None:
    # 0.2 (solved=1, attempts=8) and 0.8 (solved=7, attempts=8): exact distance 3/10 each.
    store = _pair_fixture(tmp_path, ("tc_02", 1), ("tc_08", 7))
    rows = [
        _ClusterRow(signature="execution::zzz", task_class="tc_02", n_runs=5),
        _ClusterRow(signature="execution::aaa", task_class="tc_08", n_runs=5),
    ]
    assert _both_orders(rows, store, tmp_path) == [["tc_08", "tc_02"]] * 2


def test_r2_distance_to_half_is_exact_fraction() -> None:
    from fractions import Fraction

    from recertia.jobs.practice_estimate import (
        PredictedSuccessEstimate,
        distance_to_half,
    )

    def est(solved: int, attempts: int, uncalibrated: bool = False) -> PredictedSuccessEstimate:
        return PredictedSuccessEstimate(
            predicted_success=0.5, attempts=attempts, solved=solved, uncalibrated=uncalibrated
        )

    assert distance_to_half(est(2, 8)) == distance_to_half(est(6, 8)) == Fraction(1, 5)
    assert distance_to_half(est(1, 8)) == distance_to_half(est(7, 8)) == Fraction(3, 10)
    assert distance_to_half(est(4, 8)) == Fraction(0)
    assert distance_to_half(est(0, 2, uncalibrated=True)) == Fraction(0)
    assert isinstance(distance_to_half(est(2, 8)), Fraction)
