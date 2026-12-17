"""Hygiene reasons map to failure classes; episodic writes validate failure_class."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from contracts.failure import FAILURE_CLASSES
from recertia.ledger.hashchain import HashChainLedger
from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore
from recertia.nodes.rsi_bridge import run_durable_hygiene
from recertia.rsi.models import (
    HYGIENE_REASON_FAILURE_CLASSES,
    HYGIENE_REASONS,
    HYGIENE_REASONS_UNMAPPED,
    ExecResult,
    HygieneRequest,
)


def _case(failure_class: str | None, *, case_id: str = "c1", why: str = "boom") -> CaseRecord:
    return CaseRecord(
        case_id=case_id,
        run_id="r1",
        attempt_no=1,
        task_class="repo-chore",
        outcome="failed",
        failure_class=failure_class,
        dead_end=DeadEnd(approach="scratch", why_failed=why),
    )


def test_every_hygiene_reason_is_mapped_or_unmapped_exactly_once() -> None:
    mapped = set(HYGIENE_REASON_FAILURE_CLASSES)
    assert len(set(HYGIENE_REASONS)) == len(HYGIENE_REASONS)
    assert mapped.isdisjoint(HYGIENE_REASONS_UNMAPPED)
    assert mapped | HYGIENE_REASONS_UNMAPPED == set(HYGIENE_REASONS)
    assert sorted(HYGIENE_REASONS_UNMAPPED) == ["duplicate", "ok"]
    assert set(HYGIENE_REASON_FAILURE_CLASSES.values()) <= set(FAILURE_CLASSES)


def test_hygiene_reason_classes() -> None:
    assert HYGIENE_REASON_FAILURE_CLASSES == {
        "verifier_fail": "execution",
        "leakage": "criteria",
        "timeout": "environment",
        "sandbox_error": "environment",
        "criteria_mismatch": "criteria",
        "payload_too_large": "budget",
    }


@pytest.mark.parametrize("failure_class", [*FAILURE_CLASSES, None])
def test_write_accepts_known_class_or_none(tmp_path: Path, failure_class: str | None) -> None:
    store = EpisodicStore(tmp_path)
    content_hash = store.write(_case(failure_class))
    assert store.get(content_hash).failure_class == failure_class
    assert [row["failure_class"] for row in store.list_index()] == [failure_class]


@pytest.mark.parametrize("failure_class", ["tool_error", "Execution", "", "unknown", "ok", "duplicate"])
def test_write_rejects_class_outside_failure_classes(tmp_path: Path, failure_class: str) -> None:
    store = EpisodicStore(tmp_path)
    with pytest.raises(ValueError, match="failure_class"):
        store.write(_case(failure_class))
    assert store.list_index() == []
    assert not list(store.cases_dir.glob("*.json"))
    assert store.clusters.eligible() == []


def test_stored_case_with_older_class_still_reads(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path)
    older = _case("timeout", why="timeout")
    blob = older.model_dump_json().encode()
    content_hash = hashlib.sha256(blob).hexdigest()
    (store.cases_dir / f"{content_hash}.json").write_bytes(blob)
    row = {
        "case_id": older.case_id,
        "hash": content_hash,
        "run_id": older.run_id,
        "attempt_no": older.attempt_no,
        "outcome": older.outcome,
        "failure_class": "timeout",
        "task_class": older.task_class,
        "approach": None,
        "has_dead_end": True,
    }
    store.index_path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    reopened = EpisodicStore(tmp_path)
    assert reopened.get(content_hash).failure_class == "timeout"
    assert reopened.get_by_case_id("c1") is not None
    assert [c.failure_class for c in reopened.dead_ends_for(task_class="repo-chore")] == ["timeout"]


def _executor(reason: str):
    def run(_public: dict) -> ExecResult:
        error = reason if reason in ("timeout", "sandbox_error") else None
        observations = ["PRIV_GUIDANCE: x"] if reason == "leakage" else ["ok"]
        return ExecResult(
            fresh_execution_id="fx-1",
            actions=["echo ok"],
            observations=observations,
            turns=[],
            checks_passed=0 if reason == "verifier_fail" else 1,
            checks_total=1,
            strict_success=reason == "ok",
            error=error,
        )

    return run


def _req(key: str) -> HygieneRequest:
    return HygieneRequest(
        criteria_hash="criteria-locked-1",
        task_class="repo-chore",
        sandbox_policy_id="sandbox-default",
        idempotency_key=key,
        import_payload={"cmd": "echo ok"},
    )


def _hygiene_cases(store: EpisodicStore) -> list[CaseRecord]:
    return [
        store.get(row["hash"])
        for row in store.list_index()
        if row["approach"] == "rsi-hygiene" and row["outcome"] == "failed"
    ]


@pytest.mark.parametrize("reason", ["verifier_fail", "leakage", "timeout", "sandbox_error"])
def test_hygiene_rejection_records_mapped_class_and_raw_reason(tmp_path: Path, reason: str) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    ledger = HashChainLedger(tmp_path / "ledger" / "ledger.jsonl")
    result = run_durable_hygiene(_req(reason), store=store, ledger=ledger, executor=_executor(reason))
    assert result.reason == reason
    (case,) = _hygiene_cases(store)
    assert case.failure_class == HYGIENE_REASON_FAILURE_CLASSES[reason]
    assert case.dead_end is not None
    assert case.dead_end.why_failed == reason


def test_duplicate_is_not_recorded_as_a_dead_end(tmp_path: Path) -> None:
    store = EpisodicStore(tmp_path / "episodic")
    ledger = HashChainLedger(tmp_path / "ledger" / "ledger.jsonl")
    first = run_durable_hygiene(_req("a"), store=store, ledger=ledger, executor=_executor("ok"))
    assert first.accepted
    second = run_durable_hygiene(_req("b"), store=store, ledger=ledger, executor=_executor("ok"))
    assert second.reason == "duplicate"
    (case,) = _hygiene_cases(store)
    assert case.dead_end is None
    assert case.failure_class is None
    assert not any(row["has_dead_end"] for row in store.list_index())
