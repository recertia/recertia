from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pytest

from contracts.failure import FailureVerdict
from contracts.run import RunState, SkillCandidateRef, Task, WorkspaceSnapshot
from recertia.distill.failure_clusters import author_pitfall_skill, cluster_dead_ends
from recertia.graph.ops import OperationLedger
from recertia.jobs.workers import practice_from_fail_clusters
from recertia.ledger import HashChainLedger
from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore
from recertia.memory.episodic.clusters import ClusterStore, normalize_signature
from recertia.nodes.context import NodeContext
from recertia.nodes.evolve import evolve
from recertia.nodes.record_dead_end import record_dead_end
from recertia.workspace import WorkspaceManager

_NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
_WHY = "step exited 1"


def _dead_end(store: EpisodicStore, failure_class: str, n: int) -> None:
    store.write(
        CaseRecord(
            case_id=f"{failure_class}-{n}",
            run_id=f"{failure_class}-run-{n}",
            attempt_no=1,
            task_class="repo-chore",
            outcome="failed",
            failure_class=failure_class,
            dead_end=DeadEnd(approach="skill:s@v1", why_failed=_WHY),
            session_id=f"session-{n % 2}",
        )
    )


def _ctx(tmp_path: Path, ops: OperationLedger, episodic: EpisodicStore, node: str) -> NodeContext:
    workdir = tmp_path / "work"
    workdir.mkdir(exist_ok=True)
    return NodeContext(
        run_id="r",
        attempt_no=1,
        node=node,
        workdir=workdir,
        workspaces=WorkspaceManager(tmp_path / "snaps"),
        ledger=HashChainLedger(tmp_path / "ledger.jsonl"),
        ops=ops,
        episodic=episodic,
    )


def test_excluded_classes_are_recorded_but_never_cluster_or_reach_practice(tmp_path: Path) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    for n in range(3):
        for failure_class in ("tool", "environment", "execution"):
            _dead_end(episodic, failure_class, n)

    recorded = [row["failure_class"] for row in episodic.list_index() if row["has_dead_end"]]
    assert sorted(recorded) == sorted(["tool", "environment", "execution"] * 3)

    rows = episodic.clusters.eligible()
    assert [row.signature for row in rows] == [normalize_signature(_WHY, "execution")]
    clusters = cluster_dead_ends(episodic, task_class="repo-chore", min_runs=3)
    assert [sig for sig, _ in clusters] == [normalize_signature(_WHY, "execution")]

    curriculum = tmp_path / "curriculum"
    proposals = practice_from_fail_clusters(rows, curriculum_dir=curriculum)
    assert [p.payload["cluster_signature"] for p in proposals] == [
        normalize_signature(_WHY, "execution")
    ]
    assert len(list(curriculum.iterdir())) == 1


def test_rebuild_scan_skips_excluded_classes(tmp_path: Path) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    for n in range(3):
        _dead_end(episodic, "tool", n)
        _dead_end(episodic, "environment", n)

    assert episodic.clusters.eligible() == []
    assert cluster_dead_ends(episodic, task_class="repo-chore", min_runs=3) == []
    assert practice_from_fail_clusters(episodic.clusters.eligible()) == []


def _evolve_after_dead_end(tmp_path: Path, dead_end_class: str) -> RunState:
    episodic = EpisodicStore(tmp_path / "episodic")
    episodic.write(
        CaseRecord(
            case_id="prior-1",
            run_id="prior",
            attempt_no=1,
            task_class="repo-chore",
            outcome="failed",
            failure_class=dead_end_class,
            approach="skill:chosen-skill@v1",
            dead_end=DeadEnd(approach="skill:chosen-skill@v1", why_failed=_WHY),
        )
    )
    workspaces = WorkspaceManager(tmp_path / "snaps")
    (tmp_path / "work").mkdir()
    ref = workspaces.snapshot(tmp_path / "work", "r", 0)
    chosen = SkillCandidateRef(skill_id="chosen-skill", version=1, score=0.9)
    state = RunState(
        run_id="r",
        task=Task(task_id="t", request="x", task_class="repo-chore", submitted_at=_NOW),
        strategy="apply",
        chosen=chosen,
        failure=FailureVerdict(failure_class="execution", counts_against_trust=True),
        workspace_snapshots=[WorkspaceSnapshot(attempt_no=0, snapshot_ref=ref)],
    )
    with closing(OperationLedger(tmp_path / "ops.db")) as ops:
        return evolve(state, _ctx(tmp_path, ops, episodic, "evolve")).state


@pytest.mark.parametrize("dead_end_class", ["tool", "environment"])
def test_evolve_keeps_chosen_skill_after_excluded_class_dead_end(
    tmp_path: Path, dead_end_class: str
) -> None:
    after = _evolve_after_dead_end(tmp_path, dead_end_class)
    assert after.chosen is not None
    assert after.chosen.skill_id == "chosen-skill"
    assert after.strategy == "apply"


def test_evolve_still_drops_chosen_skill_after_trust_counting_dead_end(tmp_path: Path) -> None:
    after = _evolve_after_dead_end(tmp_path, "execution")
    assert after.chosen is None
    assert after.strategy == "scratch"


@pytest.mark.parametrize("failure_class", ["tool", "environment", "budget", "merge"])
def test_author_pitfall_skill_rejects_excluded_class(tmp_path: Path, failure_class: str) -> None:
    cluster = [
        CaseRecord(
            case_id="c0",
            run_id="run-0",
            attempt_no=1,
            task_class="repo-chore",
            outcome="failed",
            failure_class=failure_class,
            dead_end=DeadEnd(approach="scratch", why_failed=_WHY),
        )
    ]
    with pytest.raises(ValueError):
        author_pitfall_skill(
            task_class="repo-chore",
            signature=normalize_signature(_WHY, failure_class),
            cluster=cluster,
            negative_workdir=tmp_path,
        )
    assert not (tmp_path / ".recertia-failure-marker").exists()


def _record(tmp_path: Path, failure: FailureVerdict | None) -> list[CaseRecord]:
    episodic = EpisodicStore(tmp_path / "episodic")
    state = RunState(
        run_id="r",
        task=Task(task_id="t", request="x", task_class="repo-chore", submitted_at=_NOW),
        failure=failure,
    )
    with closing(OperationLedger(tmp_path / "ops.db")) as ops:
        try:
            record_dead_end(state, _ctx(tmp_path, ops, episodic, "record_dead_end"))
        finally:
            recorded = episodic.cases_for_run("r")
    return recorded


def test_record_dead_end_parses_failure_class(tmp_path: Path) -> None:
    [case] = _record(
        tmp_path / "valid", FailureVerdict(failure_class="tool", counts_against_trust=False)
    )
    assert case.failure_class == "tool"
    assert case.dead_end is not None

    [case] = _record(tmp_path / "none", None)
    assert case.failure_class is None


def test_record_dead_end_rejects_unknown_failure_class(tmp_path: Path) -> None:
    unknown = FailureVerdict.model_construct(
        failure_class="not-a-class",
        evidence=[],
        implicated_skill=None,
        counts_against_trust=True,
        escalate_to_human=False,
    )
    episodic = EpisodicStore(tmp_path / "episodic")
    state = RunState(
        run_id="r",
        task=Task(task_id="t", request="x", task_class="repo-chore", submitted_at=_NOW),
        failure=unknown,
    )
    with closing(OperationLedger(tmp_path / "ops.db")) as ops:
        with pytest.raises(ValueError, match="not-a-class"):
            record_dead_end(state, _ctx(tmp_path, ops, episodic, "record_dead_end"))
    assert episodic.list_index() == []


def test_eligible_drops_excluded_rows_written_before_the_write_time_filter(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    legacy = ClusterStore(root / "clusters.json")
    for failure_class in ("tool", "environment", "execution"):
        for n in range(3):
            legacy.upsert(
                task_class="repo-chore",
                signature=normalize_signature(_WHY, failure_class),
                run_id=f"{failure_class}-run-{n}",
                session_id=f"session-{n % 2}",
                case_hash=None,
            )

    episodic = EpisodicStore(root)
    execution = normalize_signature(_WHY, "execution")
    rows = episodic.clusters.eligible()
    assert [row.signature for row in rows] == [execution]
    assert [sig for sig, _ in cluster_dead_ends(episodic, task_class="repo-chore")] == [execution]
    proposals = practice_from_fail_clusters(rows)
    assert [p.payload["cluster_signature"] for p in proposals] == [execution]


def test_evolve_drops_chosen_skill_when_newer_excluded_dead_ends_would_crowd_the_window(
    tmp_path: Path,
) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    for n, failure_class in enumerate(["execution"] + ["tool"] * 5):
        episodic.write(
            CaseRecord(
                case_id=f"prior-{n}",
                run_id=f"prior-{n}",
                attempt_no=1,
                task_class="repo-chore",
                outcome="failed",
                failure_class=failure_class,
                approach="skill:chosen-skill@v1",
                dead_end=DeadEnd(approach="skill:chosen-skill@v1", why_failed=_WHY),
            )
        )
    workspaces = WorkspaceManager(tmp_path / "snaps")
    (tmp_path / "work").mkdir()
    ref = workspaces.snapshot(tmp_path / "work", "r", 0)
    state = RunState(
        run_id="r",
        task=Task(task_id="t", request="x", task_class="repo-chore", submitted_at=_NOW),
        strategy="apply",
        chosen=SkillCandidateRef(skill_id="chosen-skill", version=1, score=0.9),
        failure=FailureVerdict(failure_class="execution", counts_against_trust=True),
        workspace_snapshots=[WorkspaceSnapshot(attempt_no=0, snapshot_ref=ref)],
    )
    with closing(OperationLedger(tmp_path / "ops.db")) as ops:
        after = evolve(state, _ctx(tmp_path, ops, episodic, "evolve")).state
    assert after.chosen is None
    assert after.strategy == "scratch"
