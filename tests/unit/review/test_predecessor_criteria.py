"""Predecessor criteria in the regression gate and review queue (specs §15.3)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from contracts.criteria import SkillCertificationCriterion, mint_rejecting_proof
from contracts.skill import FailureMode, Hygiene, Provenance, SkillVersion, Step
from recertia.memory.procedural.store import SkillStore
from recertia.review import ReviewService
from recertia.review.promotion import (
    REFUSAL_PREDECESSOR_CRITERIA_MISSING,
    PromotionError,
    criteria_weakened,
    promote_to_approved,
)
from recertia.review.promotion_audit import OperatorAuditStore

_NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
_WRITE = "python3 -c \"open('MUST_EXIST.txt','w').write('ok')\""


def _criterion(
    cid: str, run: str, *, weight: float = 1.0, fingerprint: str = "pc"
) -> SkillCertificationCriterion:
    base = SkillCertificationCriterion(id=cid, kind="command", run=run, weight=weight, preregistered=True)
    proof = mint_rejecting_proof(base, fingerprint=f"{fingerprint}-{cid}")
    return base.model_copy(update={"sensitivity_proof": proof})


def _skill(
    version: int,
    criteria: list[SkillCertificationCriterion],
    *,
    supersedes: int | None = None,
    command: str = _WRITE,
) -> SkillVersion:
    return SkillVersion(
        skill_id="evolving",
        version=version,
        supersedes=supersedes,
        title=f"Title for evolving v{version}",
        intent="Intent text long enough for the evolving predecessor fixture version.",
        task_class="repo-chore",
        steps=[
            Step(
                id="step_1",
                tool="shell",
                intent="Run the fixture command for this skill version",
                inputs={"command": command},
            )
        ],
        certification_criteria=criteria,
        failure_modes=[
            FailureMode(
                symptom="Fixture command exits non-zero on a dirty workspace",
                response="Restore the snapshot and re-run the fixture command",
            )
        ],
        provenance=Provenance(
            distilled_from_run="predecessor-criteria",
            distilled_at=_NOW,
            curation="human_authored",
            authoring_prior_version="ap-test",
        ),
        hygiene=Hygiene(secret_scan="passed", scanned_at=_NOW),
    )


def _golden(path: Path, *, workspace_file: str | None = None) -> Path:
    (path / "workspace").mkdir(parents=True)
    if workspace_file:
        (path / "workspace" / workspace_file).write_text("x\n", encoding="utf-8")
    task = {"request": "write the marker file", "expected_skill_id": "evolving"}
    (path / "task.json").write_text(json.dumps(task) + "\n", encoding="utf-8")
    (path / "expect.json").write_text('{"terminal": "solved"}\n', encoding="utf-8")
    return path


def _promote(store: SkillStore, tmp: Path, version: int, golden_dir: Path, runs: str) -> Any:
    return promote_to_approved(
        store,
        "evolving",
        version,
        golden_dir=golden_dir,
        runs_root=tmp / runs,
        log_dir=tmp / "logs",
        audit=OperatorAuditStore(tmp / "operator-audit"),
    )


_EXISTS = _criterion("exists", "test -f MUST_EXIST.txt")


def test_predecessor_fixture_is_judged_by_predecessor_criteria(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS]))
    assert _promote(store, tmp_path, 1, _golden(tmp_path / "golden" / "v1"), "runs1").lifecycle == "approved"

    store.write_candidate(_skill(2, [_EXISTS, _criterion("marker", "test -f MARK.txt")], supersedes=1))
    own = _golden(tmp_path / "golden" / "v2", workspace_file="MARK.txt")
    assert _promote(store, tmp_path, 2, own, "runs2").lifecycle == "approved"


def test_criteria_weakened_when_a_required_criterion_is_removed_lowered_or_changed() -> None:
    pred = _skill(1, [_EXISTS, _criterion("other", "test -f OTHER.txt")])
    removed = _skill(2, [_EXISTS], supersedes=1)
    lowered = _skill(2, [_EXISTS, _criterion("other", "test -f OTHER.txt", weight=0.5)], supersedes=1)
    changed = _skill(2, [_EXISTS, _criterion("other", "true")], supersedes=1)
    renamed = _skill(2, [_EXISTS, _criterion("other-2", "test -f OTHER.txt")], supersedes=1)
    for candidate in (removed, lowered, changed, renamed):
        assert criteria_weakened(pred, candidate)


def test_criteria_not_weakened_when_required_criteria_are_kept() -> None:
    pred = _skill(1, [_EXISTS])
    same = _skill(2, [_EXISTS], supersedes=1)
    added = _skill(2, [_EXISTS, _criterion("marker", "test -f MARK.txt")], supersedes=1)
    reproven = _skill(2, [_criterion("exists", "test -f MUST_EXIST.txt", fingerprint="re")], supersedes=1)
    for candidate in (same, added, reproven):
        assert not criteria_weakened(pred, candidate)


def test_weakened_successor_must_pass_predecessor_criteria(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS, _criterion("marker", "test -f MARK.txt")]))
    first = _golden(tmp_path / "golden" / "v1", workspace_file="MARK.txt")
    assert _promote(store, tmp_path, 1, first, "runs1").lifecycle == "approved"

    store.write_candidate(_skill(2, [_EXISTS], supersedes=1))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 2, _golden(tmp_path / "golden" / "v2"), "runs2")
    assert exc.value.refusal_kind == "predecessor_non_regression"
    assert store.get_status("evolving", 2).lifecycle == "candidate"


@pytest.mark.parametrize("damage", ["deleted", "no_required_criterion"])
def test_missing_predecessor_criteria_fail_closed(tmp_path: Path, damage: str) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS]))
    pred_file = tmp_path / "skills" / "evolving" / "v1" / "version.json"
    if damage == "deleted":
        pred_file.unlink()
    else:
        payload = json.loads(pred_file.read_text(encoding="utf-8"))
        for criterion in payload["certification_criteria"]:
            criterion["weight"] = 0.5
        pred_file.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    store.write_candidate(_skill(2, [_EXISTS], supersedes=1))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 2, _golden(tmp_path / "golden" / "v2"), "runs2")
    assert exc.value.refusal_kind == REFUSAL_PREDECESSOR_CRITERIA_MISSING
    assert exc.value.audit_ref
    assert store.get_status("evolving", 2).lifecycle == "candidate"


class _PassingReport:
    results = [object()]
    all_passed = True

    def write(self, path: Path) -> None:
        Path(path).write_text("{}\n", encoding="utf-8")


class _PassingGate:
    def __init__(self) -> None:
        self.judged: list[Any] = []

    def run(self, version: object, **_: Any) -> _PassingReport:
        assert isinstance(version, SkillVersion)
        self.judged.append(version.certification_criteria)
        return _PassingReport()


def _review(tmp: Path, store: SkillStore | None, gate: _PassingGate) -> ReviewService:
    return ReviewService(
        tmp / "review", golden_root=tmp / "goldens", runs_root=tmp / "runs", gate=gate, store=store
    )


def test_review_refuses_auto_approve_for_weakened_candidate(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    pred = _skill(1, [_EXISTS, _criterion("other", "test -f OTHER.txt")])
    store.write_candidate(pred)
    gate = _PassingGate()
    decision = _review(tmp_path, store, gate).decide(_skill(2, [_EXISTS], supersedes=1), run_id="r")
    assert decision.outcome == "rejected"
    assert decision.note is not None and "criteria_weakened" in decision.note
    assert pred.certification_criteria in gate.judged


def test_review_auto_approves_candidate_with_equal_criteria(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS]))
    decision = _review(tmp_path, store, _PassingGate()).decide(
        _skill(2, [_EXISTS], supersedes=1), run_id="r"
    )
    assert decision.outcome == "approved"


def test_review_refuses_when_predecessor_criteria_are_missing(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    gate = _PassingGate()
    candidate = _skill(2, [_EXISTS], supersedes=1)
    for reviewer_store in (store, None):
        decision = _review(tmp_path, reviewer_store, gate).decide(candidate, run_id="r")
        assert decision.outcome == "rejected"
        assert decision.note is not None and "predecessor criteria unavailable" in decision.note
    assert gate.judged == []
