"""Practice curriculum band filter and empty-band fallback (WO-rec-20261216-03, P2-B3)."""

from __future__ import annotations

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


class _FakeIndex:
    """In-memory IndexReader for large-n rounding boundary checks."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self.calls = 0

    def list_index(self) -> list[dict[str, Any]]:
        self.calls += 1
        return list(self._rows)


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
    """Plant counted attempts for task_class.

    When make_eligible_cluster=True, failed rows carry a shared dead_end across two
    sessions so episodic.clusters.eligible() emits a cluster for task_class.
    """
    for i in range(solved):
        _write_case(
            store,
            f"{task_class}-s-{i}",
            task_class=task_class,
            outcome="solved",
            failure_class=None,
            session_id="s1",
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


def test_dw1_band_keeps_inclusive_bounds_and_drops_outside(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    planted = [
        ("tc_01", 0, 8),  # (0+1)/(8+2) = 0.1 -> drop
        ("tc_02", 1, 7),  # (1+1)/(8+2) = 0.2 -> keep (inclusive lower bound)
        ("tc_05", 4, 4),  # (4+1)/(8+2) = 0.5 -> keep
        ("tc_08", 7, 1),  # (7+1)/(8+2) = 0.8 -> keep (inclusive upper bound)
        ("tc_09", 8, 0),  # (8+1)/(8+2) = 0.9 -> drop
    ]
    rows = []
    for tc, solved, failed in planted:
        _plant_task_class(store, tc, solved=solved, failed=failed)
        rows.append(_ClusterRow(signature=f"execution::{tc}", task_class=tc))

    curr = tmp_path / "curr"
    proposals = practice_from_fail_clusters(rows, curriculum_dir=curr, episodic=store)

    emitted_classes = [p.payload["task_class"] for p in proposals]
    # B4 (Q10) emits nearest 0.5 first: tc_05 (0.5, distance 0), then tc_02 (0.2) and tc_08 (0.8).
    # Under the exact distance, 0.2 and 0.8 both sit at 3/10, so they tie; neither _ClusterRow
    # sets n_runs (both default 0), so the signature decides: execution::tc_02 < execution::tc_08.
    assert emitted_classes == ["tc_05", "tc_02", "tc_08"]

    emitted_ps = [
        json.loads(Path(p.payload["curriculum_path"]).read_text(encoding="utf-8"))[
            "predicted_success"
        ]
        for p in proposals
    ]
    assert emitted_ps == [0.5, 0.2, 0.8]


def test_dw1_band_compares_unrounded_ratio_near_boundaries(tmp_path: Path) -> None:
    # 800 solved / 4004 attempts -> raw 801/4006 = 0.199950... (rounds to 0.2, but < 0.2)
    # 3204 solved / 4004 attempts -> raw 3205/4006 = 0.800049... (rounds to 0.8, but > 0.8)
    def _rows(tc: str, solved: int, total: int) -> list[dict[str, Any]]:
        out = [
            {
                "task_class": tc,
                "outcome": "solved",
                "failure_class": None,
                "approach": "strategy:scratch",
            }
            for _ in range(solved)
        ]
        out.extend(
            {
                "task_class": tc,
                "outcome": "failed",
                "failure_class": "execution",
                "approach": "strategy:scratch",
            }
            for _ in range(total - solved)
        )
        return out

    fake_index = _FakeIndex(
        _rows("just_below", 800, 4004)
        + _rows("exact_low", 1, 8)
        + _rows("exact_high", 7, 8)
        + _rows("just_above", 3204, 4004)
    )
    clusters = [
        _ClusterRow(signature="execution::below", task_class="just_below"),
        _ClusterRow(signature="execution::low", task_class="exact_low"),
        _ClusterRow(signature="execution::high", task_class="exact_high"),
        _ClusterRow(signature="execution::above", task_class="just_above"),
    ]
    proposals = practice_from_fail_clusters(
        clusters, curriculum_dir=tmp_path / "curr", episodic=fake_index
    )
    # B4 (Q10): exact_low (0.2) and exact_high (0.8) tie at exact distance 3/10 and equal
    # n_runs, so signature decides: execution::high < execution::low.
    assert [p.payload["task_class"] for p in proposals] == ["exact_high", "exact_low"]
    assert fake_index.calls == 1


def test_dw2_uncalibrated_item_is_never_dropped(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    # 4/4 would be 5/6=0.8333 if calibrated; 0/4 would be 1/6=0.1667 if calibrated; 0/0 has no rows.
    # Calibrated 0/8 (0.1) proves the band filter is active while uncalibrated items survive.
    _plant_task_class(store, "tc_four_solved", solved=4, failed=0)
    _plant_task_class(store, "tc_four_failed", solved=0, failed=4)
    _plant_task_class(store, "tc_calibrated_out", solved=0, failed=8)
    clusters = [
        _ClusterRow(signature="execution::a", task_class="tc_four_solved"),
        _ClusterRow(signature="execution::b", task_class="tc_four_failed"),
        _ClusterRow(signature="execution::c", task_class="tc_zero"),
        _ClusterRow(signature="execution::d", task_class="tc_calibrated_out"),
    ]
    curr = tmp_path / "curr"
    proposals = practice_from_fail_clusters(clusters, curriculum_dir=curr, episodic=store)
    assert [p.payload["task_class"] for p in proposals] == [
        "tc_four_solved",
        "tc_four_failed",
        "tc_zero",
    ]
    for p in proposals:
        body = json.loads(Path(p.payload["curriculum_path"]).read_text(encoding="utf-8"))
        assert body["uncalibrated"] is True
        assert body["predicted_success"] == 0.5


def test_dw3_practice_falls_back_to_one_offs_when_all_clusters_dropped(tmp_path: Path) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    _plant_task_class(episodic, "tc_hard_1", solved=0, failed=8, make_eligible_cluster=True)
    _plant_task_class(episodic, "tc_hard_2", solved=0, failed=8, make_eligible_cluster=True)
    assert len(episodic.clusters.eligible()) == 2

    result = _run_job(tmp_path, "practice", dry_run=False)
    assert result.job == "practice"
    assert result.proposals
    assert all(p.kind == "practice" and p.payload.get("source") != "fail_cluster" for p in result.proposals)

    sel_path = tmp_path / "practice-curriculum" / SELECTION_FILE
    assert sel_path.exists()
    sel = json.loads(sel_path.read_text(encoding="utf-8"))
    assert sel["selection_reason"] == "band_dropped_all_clusters"
    assert sel["dropped_count"] == 2
    assert sel["estimator_version"] == ESTIMATOR_VERSION


def test_dw4_fail_cluster_emits_nothing_when_all_clusters_dropped(tmp_path: Path) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    _plant_task_class(episodic, "tc_hard_1", solved=0, failed=8, make_eligible_cluster=True)
    _plant_task_class(episodic, "tc_hard_2", solved=0, failed=8, make_eligible_cluster=True)
    assert len(episodic.clusters.eligible()) == 2

    result = _run_job(tmp_path, "fail_cluster", dry_run=False)
    assert result.proposals == []

    curr_dir = tmp_path / "practice-curriculum"
    item_files = [p.name for p in curr_dir.iterdir() if p.name != SELECTION_FILE]
    assert item_files == []

    sel = json.loads((curr_dir / SELECTION_FILE).read_text(encoding="utf-8"))
    assert sel["selection_reason"] == "band_dropped_all_clusters"
    assert sel["dropped_count"] == 2
    assert sel["estimator_version"] == ESTIMATOR_VERSION


def test_dw5_one_off_output_unchanged_and_curriculum_bodies_have_no_selection_fields(
    tmp_path: Path,
) -> None:
    one_off_dir = tmp_path / "oneoff"
    practice_from_one_offs(["some reason"], curriculum_dir=one_off_dir)
    one_off_body = json.loads((one_off_dir / "practice-0.json").read_text(encoding="utf-8"))
    assert set(one_off_body) == {
        "skill_id",
        "predicted_success",
        "attempts",
        "solved",
        "uncalibrated",
        "estimator_version",
        "band",
        "reason",
    }

    # Normal-band cluster run
    normal_root = tmp_path / "normal"
    episodic_n = EpisodicStore(normal_root / "episodic")
    _plant_task_class(episodic_n, "tc_mid", solved=4, failed=4, make_eligible_cluster=True)
    _plant_task_class(episodic_n, "tc_low", solved=0, failed=8, make_eligible_cluster=True)
    res_n = _run_job(normal_root, "practice", dry_run=False)
    assert len(res_n.proposals) == 1
    # B4 (Q9): cluster files are named by content, not position.
    cluster_files = sorted((normal_root / "practice-curriculum").glob("practice-cluster-*.json"))
    assert len(cluster_files) == 1
    cluster_body = json.loads(cluster_files[0].read_text(encoding="utf-8"))
    assert "selection_reason" not in cluster_body
    assert "dropped_count" not in cluster_body

    # All-dropped fallback run: one-off file body also has no selection fields
    fallback_root = tmp_path / "fallback"
    episodic_f = EpisodicStore(fallback_root / "episodic")
    _plant_task_class(episodic_f, "tc_low", solved=0, failed=8, make_eligible_cluster=True)
    res_f = _run_job(fallback_root, "practice", dry_run=False)
    assert res_f.proposals
    fb_body = json.loads(
        (fallback_root / "practice-curriculum" / "practice-0.json").read_text(encoding="utf-8")
    )
    assert "selection_reason" not in fb_body
    assert "dropped_count" not in fb_body


def test_dw6_selection_json_exists_in_normal_and_all_dropped_cases(tmp_path: Path) -> None:
    # Normal-band case (1 kept, 1 dropped) for both practice and fail_cluster
    for job_name in ("practice", "fail_cluster"):
        root = tmp_path / f"normal-{job_name}"
        ep = EpisodicStore(root / "episodic")
        _plant_task_class(ep, "tc_mid", solved=4, failed=4, make_eligible_cluster=True)
        _plant_task_class(ep, "tc_low", solved=0, failed=8, make_eligible_cluster=True)
        res = _run_job(root, job_name, dry_run=False)
        assert len(res.proposals) == 1
        sel = json.loads((root / "practice-curriculum" / SELECTION_FILE).read_text(encoding="utf-8"))
        # B4 adds ordering, files and items to the same record; the B3 fields stay exact.
        assert {k: sel[k] for k in ("selection_reason", "dropped_count", "estimator_version")} == {
            "selection_reason": "fail_cluster_band",
            "dropped_count": 1,
            "estimator_version": ESTIMATOR_VERSION,
        }

    # All-dropped case (0 kept, 2 dropped) for both practice and fail_cluster
    for job_name in ("practice", "fail_cluster"):
        root = tmp_path / f"dropped-{job_name}"
        ep = EpisodicStore(root / "episodic")
        _plant_task_class(ep, "tc_low_1", solved=0, failed=8, make_eligible_cluster=True)
        _plant_task_class(ep, "tc_low_2", solved=0, failed=8, make_eligible_cluster=True)
        res = _run_job(root, job_name, dry_run=False)
        if job_name == "fail_cluster":
            assert res.proposals == []
            curr_files = [p.name for p in (root / "practice-curriculum").iterdir()]
            assert curr_files == [SELECTION_FILE]
        else:
            assert res.proposals
        sel = json.loads((root / "practice-curriculum" / SELECTION_FILE).read_text(encoding="utf-8"))
        # B4 adds ordering, files and items to the same record; the B3 fields stay exact.
        assert {k: sel[k] for k in ("selection_reason", "dropped_count", "estimator_version")} == {
            "selection_reason": "band_dropped_all_clusters",
            "dropped_count": 2,
            "estimator_version": ESTIMATOR_VERSION,
        }


@pytest.mark.parametrize("job_name", ["practice", "fail_cluster"])
@pytest.mark.parametrize("all_dropped", [False, True])
def test_dw7_dry_run_writes_no_files_and_populates_job_result(
    tmp_path: Path, job_name: str, all_dropped: bool
) -> None:
    ep = EpisodicStore(tmp_path / "episodic")
    _plant_task_class(ep, "tc_low_1", solved=0, failed=8, make_eligible_cluster=True)
    if all_dropped:
        _plant_task_class(ep, "tc_low_2", solved=0, failed=8, make_eligible_cluster=True)
        expected_reason = "band_dropped_all_clusters"
        expected_dropped = 2
    else:
        _plant_task_class(ep, "tc_mid", solved=4, failed=4, make_eligible_cluster=True)
        expected_reason = "fail_cluster_band"
        expected_dropped = 1

    result = _run_job(tmp_path, job_name, dry_run=True)

    assert not (tmp_path / "practice-curriculum").exists()
    assert result.selection_reason == expected_reason
    assert result.dropped_count == expected_dropped
    assert result.estimator_version == ESTIMATOR_VERSION
