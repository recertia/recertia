"""Practice curriculum predicted_success estimator (WO-rec-20261216-02, P2-B1)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import pytest

from recertia.jobs.workers import practice_from_fail_clusters, practice_from_one_offs
from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore

TASK = "repo-chore"
FIELDS = ("predicted_success", "attempts", "solved", "uncalibrated", "estimator_version")


class _Row:
    signature = "execution::step exited 1"
    task_class = TASK


def _write(
    store: EpisodicStore,
    case_id: str,
    *,
    outcome: str = "failed",
    failure_class: str | None = "execution",
    approach: str | None = "strategy:scratch",
    task_class: str | None = TASK,
    dead_end: bool = False,
) -> None:
    store.write(
        CaseRecord(
            case_id=case_id,
            run_id=f"run-{case_id}",
            attempt_no=1,
            task_class=task_class,
            outcome=outcome,  # type: ignore[arg-type]
            failure_class=failure_class,
            approach=approach,
            dead_end=DeadEnd(approach=approach or "x", why_failed="step exited 1") if dead_end else None,
        )
    )


def _legacy_row(store: EpisodicStore, case_id: str, **fields: Any) -> None:
    """Append an index row written before REC-154 (raw hygiene reason as failure_class)."""
    row = {
        "case_id": case_id,
        "hash": "0" * 64,
        "run_id": f"run-{case_id}",
        "attempt_no": 0,
        "outcome": "failed",
        "failure_class": None,
        "task_class": TASK,
        "approach": "strategy:scratch",
        "has_dead_end": True,
    }
    row.update(fields)
    store.list_index()
    with store.index_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _cluster_file(tmp_path: Path, store: EpisodicStore, name: str = "curr") -> dict[str, Any]:
    curriculum = tmp_path / name
    kwargs: dict[str, Any] = {}
    params = inspect.signature(practice_from_fail_clusters).parameters
    if "episodic" in params or any(p.kind is p.VAR_KEYWORD for p in params.values()):
        kwargs["episodic"] = store
    practice_from_fail_clusters([_Row()], curriculum_dir=curriculum, **kwargs)
    # B4 (Q9): cluster files are named by content, practice-cluster-<sha256(...)[:12]>.json.
    written = sorted(curriculum.glob("practice-cluster-*.json"))
    assert len(written) == 1
    return json.loads(written[0].read_text(encoding="utf-8"))


def _counted_fixture(store: EpisodicStore, solved: int, failed: int) -> None:
    for i in range(solved):
        _write(store, f"solved-{i}", outcome="solved", failure_class=None)
    for i in range(failed):
        _write(store, f"failed-{i}", outcome="failed", failure_class="execution", dead_end=True)


def test_dw1_five_or_more_counted_attempts_give_laplace_estimate(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _counted_fixture(store, solved=4, failed=2)  # 6 attempts
    body = _cluster_file(tmp_path, store)
    assert body["attempts"] == 6
    assert body["solved"] == 4
    assert body["predicted_success"] == pytest.approx((4 + 1) / (6 + 2))
    assert body["uncalibrated"] is False


def test_dw2_non_attempts_change_neither_attempts_nor_solved(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _counted_fixture(store, solved=3, failed=2)
    before = _cluster_file(tmp_path, store, "before")

    for i, cls in enumerate(("environment", "tool", "budget", "merge")):
        _write(store, f"excluded-{i}", failure_class=cls, dead_end=True)
    _write(store, "abandoned", outcome="abandoned", failure_class=None)
    _write(store, "abandoned-marker", outcome="abandoned", failure_class=None, approach='{"k": 1}')
    _write(store, "duplicate", failure_class=None, approach="rsi-hygiene")
    _write(store, "hygiene-solved", outcome="solved", failure_class=None, approach="rsi-hygiene")
    _write(store, "hygiene-failed", failure_class="execution", approach="rsi-hygiene", dead_end=True)
    _write(
        store,
        "imported-solved",
        outcome="solved",
        failure_class=None,
        approach="external:trajectory",
    )
    _write(store, "imported-failed", failure_class="plan", approach="external:trajectory")
    _write(store, "other-class", outcome="solved", failure_class=None, task_class="other")

    after = _cluster_file(tmp_path, store, "after")
    assert (before["attempts"], before["solved"]) == (5, 3)
    assert (after["attempts"], after["solved"]) == (5, 3)
    assert after["predicted_success"] == before["predicted_success"]


def test_dw3_failed_row_without_class_and_not_hygiene_is_not_an_attempt(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _counted_fixture(store, solved=3, failed=2)
    _write(store, "no-verdict", failure_class=None, approach="strategy:scratch", dead_end=True)
    _write(store, "no-class-no-dead-end", failure_class=None, approach="skill:s@v1")
    body = _cluster_file(tmp_path, store)
    assert (body["attempts"], body["solved"]) == (5, 3)


@pytest.mark.parametrize(
    ("reason", "counted"),
    [
        ("verifier_fail", True),  # -> execution
        ("leakage", True),  # -> criteria
        ("criteria_mismatch", True),  # -> criteria
        ("timeout", False),  # -> environment
        ("sandbox_error", False),  # -> environment
        ("payload_too_large", False),  # -> budget
        ("duplicate", False),
        ("ok", False),
    ],
)
def test_dw4_legacy_raw_reasons_count_as_their_mapped_class(
    tmp_path: Path, reason: str, counted: bool
) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _counted_fixture(store, solved=3, failed=2)
    _legacy_row(store, f"legacy-{reason}", failure_class=reason)
    body = _cluster_file(tmp_path, store)
    assert body["attempts"] == (6 if counted else 5)
    assert body["solved"] == 3


def test_dw5_below_five_attempts_is_uncalibrated_half(tmp_path: Path) -> None:
    four = EpisodicStore(tmp_path / "four")
    _counted_fixture(four, solved=4, failed=0)
    body4 = _cluster_file(tmp_path, four, "c4")
    assert (body4["attempts"], body4["solved"]) == (4, 4)
    assert body4["predicted_success"] == 0.5
    assert body4["uncalibrated"] is True

    five = EpisodicStore(tmp_path / "five")
    _counted_fixture(five, solved=4, failed=1)
    body5 = _cluster_file(tmp_path, five, "c5")
    assert (body5["attempts"], body5["solved"]) == (5, 4)
    assert body5["predicted_success"] == pytest.approx(5 / 7, abs=1e-4)
    assert body5["uncalibrated"] is False


def test_dw6_estimate_reads_index_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _counted_fixture(store, solved=4, failed=2)

    def _boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("case-blob read during curriculum estimate")

    for name in ("get", "get_by_case_id", "cases_for_run"):
        if hasattr(EpisodicStore, name):
            monkeypatch.setattr(EpisodicStore, name, _boom)
    body = _cluster_file(tmp_path, store)
    assert body["attempts"] == 6
    assert body["predicted_success"] == pytest.approx(5 / 8)


def test_dw7_cluster_json_records_five_fields_and_one_offs_stay_half(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    _counted_fixture(store, solved=2, failed=5)  # 7 attempts
    body = _cluster_file(tmp_path, store)
    assert set(FIELDS) <= set(body)
    assert body["attempts"] == 7
    assert body["solved"] == 2
    assert body["predicted_success"] == pytest.approx(3 / 9, abs=1e-4)
    assert body["uncalibrated"] is False
    assert isinstance(body["estimator_version"], str) and body["estimator_version"]
    assert body["signature"] == _Row.signature and body["task_class"] == TASK

    one_off_dir = tmp_path / "oneoff"
    practice_from_one_offs(["some one-off reason"], curriculum_dir=one_off_dir)
    one_off = json.loads((one_off_dir / "practice-0.json").read_text(encoding="utf-8"))
    assert one_off["predicted_success"] == 0.5
    assert one_off["uncalibrated"] is True
