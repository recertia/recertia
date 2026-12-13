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
    REFUSAL_PREDECESSOR,
    REFUSAL_PREDECESSOR_CRITERIA_MISSING,
    REFUSAL_SUPERSEDES_FORWARD,
    REFUSAL_SUPERSEDES_SELF,
    PromotionError,
    criteria_weakened,
    predecessor_versions,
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
        assert decision.note is not None and REFUSAL_PREDECESSOR_CRITERIA_MISSING in decision.note
    assert gate.judged == []


_MARKER = _criterion("marker", "test -f MARK.txt")


def _approved_v1(store: SkillStore, tmp: Path) -> None:
    store.write_candidate(_skill(1, [_EXISTS, _MARKER]))
    first = _golden(tmp / "golden" / "v1", workspace_file="MARK.txt")
    assert _promote(store, tmp, 1, first, "runs1").lifecycle == "approved"


def test_baseline_is_latest_approved_version_not_a_declared_unapproved_one(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    store.write_candidate(_skill(2, [_EXISTS], supersedes=1))
    store.write_candidate(_skill(3, [_EXISTS], supersedes=2))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 3, _golden(tmp_path / "golden" / "v3"), "runs3")
    assert exc.value.refusal_kind == REFUSAL_PREDECESSOR
    assert store.get_status("evolving", 3).lifecycle == "candidate"


def test_review_flags_candidate_declaring_an_unapproved_weak_predecessor(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    store.write_candidate(_skill(2, [_EXISTS], supersedes=1))
    gate = _PassingGate()
    decision = _review(tmp_path, store, gate).decide(_skill(3, [_EXISTS], supersedes=2), run_id="r")
    assert decision.outcome == "rejected"
    assert decision.note is not None and "criteria_weakened" in decision.note


def test_declared_older_approved_version_is_checked_alongside_the_latest(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    store.write_candidate(_skill(2, [_EXISTS, _MARKER], supersedes=1))
    second = _golden(tmp_path / "golden" / "v2", workspace_file="MARK.txt")
    assert _promote(store, tmp_path, 2, second, "runs2").lifecycle == "approved"
    candidate = _skill(3, [_EXISTS, _MARKER])
    assert [v.version for v in predecessor_versions(store, candidate)] == [2]
    for declared, expected in ((2, [2]), (1, [2, 1])):
        declaring = candidate.model_copy(update={"supersedes": declared})
        assert [v.version for v in predecessor_versions(store, declaring)] == expected


def test_first_version_has_no_predecessor(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    assert predecessor_versions(store, _skill(1, [_EXISTS])) == []
    store.write_candidate(_skill(1, [_EXISTS]))
    assert predecessor_versions(store, _skill(2, [_EXISTS])) == []


def test_declared_unapproved_predecessor_is_held_to_when_nothing_is_approved(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS]))
    assert [v.version for v in predecessor_versions(store, _skill(2, [_EXISTS], supersedes=1))] == [1]


@pytest.mark.parametrize(
    ("declared", "kind"),
    [(2, REFUSAL_SUPERSEDES_SELF), (3, REFUSAL_SUPERSEDES_FORWARD)],
)
def test_self_and_forward_supersedes_are_refused_with_distinct_kinds(
    tmp_path: Path, declared: int, kind: str
) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    store.write_candidate(_skill(2, [_EXISTS, _MARKER], supersedes=declared))
    with pytest.raises(PromotionError) as exc:
        golden = _golden(tmp_path / "golden" / "v2", workspace_file="MARK.txt")
        _promote(store, tmp_path, 2, golden, "runs2")
    assert exc.value.refusal_kind == kind
    assert exc.value.audit_ref
    assert store.get_status("evolving", 2).lifecycle == "candidate"
    decision = _review(tmp_path, store, _PassingGate()).decide(
        _skill(2, [_EXISTS, _MARKER], supersedes=declared), run_id="r"
    )
    assert decision.outcome == "rejected"
    assert decision.note is not None and kind in decision.note


def test_supersedes_reference_kinds_are_distinct() -> None:
    kinds = {REFUSAL_SUPERSEDES_SELF, REFUSAL_SUPERSEDES_FORWARD, REFUSAL_PREDECESSOR_CRITERIA_MISSING}
    assert len(kinds) == 3


_LEFT_APPROVED = ("benched", "quarantined", "needs_recert", "deprecated")


def _move(store: SkillStore, version: int, lifecycle: str) -> None:
    status = store.get_status("evolving", version)
    store.write_status(
        status.model_copy(update={"lifecycle": lifecycle, "active": False}),
        expected_lifecycle=status.lifecycle,
    )


def _approved_weak_then_strong(store: SkillStore, tmp: Path) -> None:
    store.write_candidate(_skill(1, [_EXISTS]))
    assert _promote(store, tmp, 1, _golden(tmp / "golden" / "v1"), "runs1").lifecycle == "approved"
    store.write_candidate(_skill(2, [_EXISTS, _MARKER], supersedes=1))
    second = _golden(tmp / "golden" / "v2", workspace_file="MARK.txt")
    assert _promote(store, tmp, 2, second, "runs2").lifecycle == "approved"


@pytest.mark.parametrize("state", _LEFT_APPROVED)
def test_latest_version_that_left_approved_is_still_the_baseline(tmp_path: Path, state: str) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_weak_then_strong(store, tmp_path)
    _move(store, 2, state)
    for declared in (None, 1):
        candidate = _skill(3, [_EXISTS], supersedes=declared)
        assert [v.version for v in predecessor_versions(store, candidate)][0] == 2
    store.write_candidate(_skill(3, [_EXISTS]))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 3, _golden(tmp_path / "golden" / "v3"), "runs3")
    assert exc.value.refusal_kind == REFUSAL_PREDECESSOR
    assert store.get_status("evolving", 3).lifecycle == "candidate"


@pytest.mark.parametrize("state", _LEFT_APPROVED)
def test_only_prior_version_that_left_approved_is_still_the_baseline(tmp_path: Path, state: str) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    _move(store, 1, state)
    assert [v.version for v in predecessor_versions(store, _skill(2, [_EXISTS]))] == [1]
    store.write_candidate(_skill(2, [_EXISTS]))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 2, _golden(tmp_path / "golden" / "v2"), "runs2")
    assert exc.value.refusal_kind == REFUSAL_PREDECESSOR


@pytest.mark.parametrize("state", _LEFT_APPROVED)
def test_review_flags_candidate_after_baseline_left_approved(tmp_path: Path, state: str) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    _move(store, 1, state)
    decision = _review(tmp_path, store, _PassingGate()).decide(_skill(2, [_EXISTS]), run_id="r")
    assert decision.outcome == "rejected"
    assert decision.note is not None and "criteria_weakened" in decision.note


@pytest.mark.parametrize("state", ["needs_recert", "quarantined"])
def test_version_never_approved_is_not_a_baseline_in_any_state(tmp_path: Path, state: str) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS, _MARKER]))
    _move(store, 1, state)
    assert predecessor_versions(store, _skill(2, [_EXISTS])) == []


def test_restored_version_keeps_its_approval_history(tmp_path: Path) -> None:
    from recertia.review.lifecycle import restore_benched

    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    _move(store, 1, "benched")
    restore_benched(store, "evolving", 1)
    assert store.get_status("evolving", 1).lifecycle == "candidate"
    assert [v.version for v in predecessor_versions(store, _skill(2, [_EXISTS]))] == [1]


def _approved_strong_weak(store: SkillStore, tmp: Path) -> None:
    _approved_v1(store, tmp)
    store.write_candidate(_skill(2, [_EXISTS], supersedes=1))
    second = _golden(tmp / "golden" / "v2", workspace_file="MARK.txt")
    assert _promote(store, tmp, 2, second, "runs2").lifecycle == "approved"


def test_candidate_declaring_the_older_version_must_pass_its_criteria(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_strong_weak(store, tmp_path)
    store.write_candidate(_skill(3, [_EXISTS], supersedes=1))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 3, _golden(tmp_path / "golden" / "v3"), "runs3")
    assert exc.value.refusal_kind == REFUSAL_PREDECESSOR
    assert store.get_status("evolving", 3).lifecycle == "candidate"


def test_review_checks_the_declared_older_version_as_well(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_strong_weak(store, tmp_path)
    gate = _PassingGate()
    decision = _review(tmp_path, store, gate).decide(_skill(3, [_EXISTS], supersedes=1), run_id="r")
    assert decision.outcome == "rejected"
    assert decision.note is not None and "criteria_weakened" in decision.note


def test_review_gate_runs_under_each_distinct_predecessor_criteria(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_strong_weak(store, tmp_path)
    gate = _PassingGate()
    candidate = _skill(3, [_EXISTS, _criterion("other", "test -f OTHER.txt")], supersedes=1)
    _review(tmp_path, store, gate).decide(candidate, run_id="r")
    seen = [[c.id for c in criteria] for criteria in gate.judged]
    assert seen == [["exists", "other"], ["exists"], ["exists", "marker"]]


def _bench_and_restore(store: SkillStore) -> None:
    from recertia.review.lifecycle import restore_benched

    _move(store, 1, "benched")
    restore_benched(store, "evolving", 1)


def test_resaving_a_restored_version_keeps_it_as_the_baseline(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    _bench_and_restore(store)
    store.write_candidate(_skill(1, [_EXISTS, _MARKER]))
    restored = store.get_status("evolving", 1)
    assert restored.lifecycle == "candidate"
    assert restored.certification.last_recertified_at is not None
    assert [v.version for v in predecessor_versions(store, _skill(2, [_EXISTS]))] == [1]
    store.write_candidate(_skill(2, [_EXISTS]))
    with pytest.raises(PromotionError) as exc:
        _promote(store, tmp_path, 2, _golden(tmp_path / "golden" / "v2"), "runs2")
    assert exc.value.refusal_kind == REFUSAL_PREDECESSOR
    assert store.get_status("evolving", 2).lifecycle == "candidate"


def test_review_flags_candidate_after_restored_baseline_is_resaved(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    _bench_and_restore(store)
    store.write_candidate(_skill(1, [_EXISTS, _MARKER]))
    decision = _review(tmp_path, store, _PassingGate()).decide(_skill(2, [_EXISTS]), run_id="r")
    assert decision.outcome == "rejected"
    assert decision.note is not None and "criteria_weakened" in decision.note


def test_write_candidate_on_a_new_version_leaves_no_certification_stamp(tmp_path: Path) -> None:
    store = SkillStore(tmp_path / "skills")
    store.write_candidate(_skill(1, [_EXISTS]))
    assert store.get_status("evolving", 1).certification.last_recertified_at is None


def test_store_refuses_to_set_the_certification_stamp_on_a_never_approved_version(
    tmp_path: Path,
) -> None:
    from recertia.memory.procedural.store import ApprovedLifecycleError

    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    store.write_candidate(_skill(2, [_EXISTS]))
    status = store.get_status("evolving", 2)
    stamped = status.model_copy(
        update={"certification": status.certification.model_copy(update={"last_recertified_at": _NOW})}
    )
    with pytest.raises(ApprovedLifecycleError):
        store.write_status(stamped)
    assert store.get_status("evolving", 2).certification.last_recertified_at is None
    assert [v.version for v in predecessor_versions(store, _skill(3, [_EXISTS]))] == [1]


def test_store_refuses_to_clear_or_change_the_certification_stamp(tmp_path: Path) -> None:
    from recertia.memory.procedural.store import ApprovedLifecycleError

    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    status = store.get_status("evolving", 1)
    for changed in (None, _NOW.replace(year=2025)):
        update = status.certification.model_copy(update={"last_recertified_at": changed})
        with pytest.raises(ApprovedLifecycleError):
            store.write_status(status.model_copy(update={"certification": update}))
    assert store.get_status("evolving", 1).certification == status.certification


def test_lifecycle_transitions_keep_working_with_the_stamp_guard(tmp_path: Path) -> None:
    from recertia.review.shadow import enter_shadow

    store = SkillStore(tmp_path / "skills")
    _approved_v1(store, tmp_path)
    stamp = store.get_status("evolving", 1).certification.last_recertified_at
    for state in _LEFT_APPROVED:
        _move(store, 1, state)
        assert store.get_status("evolving", 1).certification.last_recertified_at == stamp
    _bench_and_restore(store)
    enter_shadow(store, "evolving", 1)
    assert store.get_status("evolving", 1).certification.last_recertified_at == stamp
