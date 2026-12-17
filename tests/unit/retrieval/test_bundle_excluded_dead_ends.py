"""Retrieval bundle dead ends skip transient failure classes."""

from __future__ import annotations

from pathlib import Path

from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore
from recertia.retrieval.bundle import assemble_bundle
from recertia.retrieval.config import RetrievalConfig


def _dead_end(store: EpisodicStore, failure_class: str, n: int) -> str:
    case_id = f"{failure_class}-{n}"
    store.write(
        CaseRecord(
            case_id=case_id,
            run_id=f"{failure_class}-run-{n}",
            attempt_no=1,
            task_class="repo-chore",
            outcome="failed",
            failure_class=failure_class,
            dead_end=DeadEnd(approach="skill:s@v1", why_failed="step exited 1"),
        )
    )
    return case_id


def test_bundle_dead_ends_skip_newer_excluded_classes(tmp_path: Path) -> None:
    episodic = EpisodicStore(tmp_path / "episodic")
    written = [_dead_end(episodic, "execution", 0)]
    for n, failure_class in enumerate(("environment", "tool", "budget"), start=1):
        written.append(_dead_end(episodic, failure_class, n))

    bundle = assemble_bundle(
        skills=[],
        query="repo chore",
        task_class="repo-chore",
        episodic=episodic,
        facts=None,
        affordances=None,
        config=RetrievalConfig(),
    )

    assert [item.ref for item in bundle.dead_ends] == ["execution-0"]
    recorded = {row["case_id"] for row in episodic.list_index()}
    assert recorded == set(written)
    assert len(episodic.dead_ends_for(task_class="repo-chore", limit=10)) == 4
