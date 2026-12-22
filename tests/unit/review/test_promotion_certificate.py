"""Edge tests for the flag-gated sealed promotion certificate writer (#407 / ADR-0025)."""

from __future__ import annotations

import hashlib
import json
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest

from contracts.criteria import SensitivityProof, SkillCertificationCriterion
from contracts.skill import Hygiene, Provenance, SkillVersion, Step
from recertia.review.promotion_certificate import (
    PromotionCertificate,
    criteria_hash,
    sealed_promotion_enabled,
    verify_certificate,
    write_certificate,
)

_NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def _criterion(*, proof: SensitivityProof | None = None) -> SkillCertificationCriterion:
    return SkillCertificationCriterion(
        id="ok",
        kind="command",
        run="true",
        preregistered=True,
        sensitivity_proof=proof
        or SensitivityProof(
            criterion_id="ok",
            negative_fixture="empty",
            rejected=True,
            checked_at=_NOW,
            evidence_hash="abc",
        ),
    )


def _skill(*, criterion: SkillCertificationCriterion | None = None) -> SkillVersion:
    return SkillVersion(
        skill_id="cert-demo",
        version=1,
        title="Title for sealed certificate demo",
        intent="Intent text long enough for the sealed promotion certificate fixture.",
        task_class="repo-chore",
        steps=[
            Step(
                id="step_1",
                tool="shell",
                intent="Run a trivial shell step for the certificate fixture",
                inputs={"command": "true"},
            )
        ],
        certification_criteria=[criterion or _criterion()],
        provenance=Provenance(
            distilled_from_run="unit",
            distilled_at=_NOW,
            curation="human_authored",
            authoring_prior_version="ap-test",
        ),
        hygiene=Hygiene(secret_scan="passed", scanned_at=_NOW),
    )


def _cert(**overrides: object) -> PromotionCertificate:
    fields: dict[str, object] = {
        "skill_id": "cert-demo",
        "version": 1,
        "criteria_hash": "a" * 64,
        "policy_version": "t2-default",
        "confirming_runs": 1,
        "variance_floor_status": "ok",
        "treatment_summary": {"n": 3, "lift": 0.1},
        "control_summary": {"n": 3, "lift": 0.0},
        "lineage": ["cert-demo-v1"],
        "decided_at": _NOW,
    }
    fields.update(overrides)
    return PromotionCertificate(**fields)  # type: ignore[arg-type]


def test_flag_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RECERTIA_SEALED_PROMOTION", raising=False)
    assert sealed_promotion_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "yes", "TRUE", "Yes"])
def test_flag_accepts_documented_truthy_values(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("RECERTIA_SEALED_PROMOTION", value)
    assert sealed_promotion_enabled() is True


@pytest.mark.parametrize("value", ["", "0", "false", "no", "off", "on", "2", " 1 "])
def test_flag_rejects_other_values(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("RECERTIA_SEALED_PROMOTION", value)
    assert sealed_promotion_enabled() is False


def test_certificate_hash_is_stable_for_identical_fields() -> None:
    a = _cert()
    b = _cert()
    assert a.cert_hash == b.cert_hash
    assert len(a.cert_hash) == 64


def test_certificate_hash_changes_when_a_sealed_field_changes() -> None:
    base = _cert().cert_hash
    assert _cert(skill_id="other-demo").cert_hash != base
    assert _cert(version=2).cert_hash != base
    assert _cert(criteria_hash="b" * 64).cert_hash != base
    assert _cert(policy_version="other").cert_hash != base
    assert _cert(confirming_runs=2).cert_hash != base
    assert _cert(lineage=["cert-demo-v1", "cert-demo-v2"]).cert_hash != base
    assert _cert(decided_at=datetime(2026, 1, 1, tzinfo=timezone.utc)).cert_hash != base


def test_certificate_hash_is_not_a_hashed_field() -> None:
    cert = _cert()
    dumped = cert.to_dict()
    assert dumped["cert_hash"] == cert.cert_hash
    payload = {k: v for k, v in dumped.items() if k != "cert_hash"}
    recomputed = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    assert recomputed == cert.cert_hash


def test_defaults_empty_summaries_and_lineage() -> None:
    cert = PromotionCertificate(
        skill_id="cert-demo",
        version=1,
        criteria_hash="a" * 64,
        policy_version="t2-default",
        decided_at=_NOW,
    )
    assert cert.treatment_summary == {}
    assert cert.control_summary == {}
    assert cert.lineage == []
    assert cert.confirming_runs is None
    assert cert.variance_floor_status is None


def test_criteria_hash_ignores_sensitivity_proof() -> None:
    proof_a = SensitivityProof(
        criterion_id="ok",
        negative_fixture="empty",
        rejected=True,
        checked_at=_NOW,
        evidence_hash="aaa",
    )
    proof_b = proof_a.model_copy(update={"evidence_hash": "bbb"})
    assert criteria_hash(_skill(criterion=_criterion(proof=proof_a))) == criteria_hash(
        _skill(criterion=_criterion(proof=proof_b))
    )


def test_criteria_hash_changes_when_locked_fields_change() -> None:
    other = _criterion().model_copy(update={"run": "false"})
    assert criteria_hash(_skill()) != criteria_hash(_skill(criterion=other))


def test_write_and_verify_round_trip(tmp_path: Path) -> None:
    cert = _cert()
    path = write_certificate(cert, cert_dir=tmp_path)
    assert path == tmp_path / "cert-demo-v1.json"
    assert path.exists()
    assert not path.with_suffix(".tmp").exists()
    assert stat.S_IMODE(path.stat().st_mode) == 0o444
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["cert_hash"] == cert.cert_hash
    assert stored["skill_id"] == "cert-demo"
    assert stored["version"] == 1
    assert verify_certificate(path, cert) is True


def test_verify_missing_file_is_false(tmp_path: Path) -> None:
    assert verify_certificate(tmp_path / "missing.json", _cert()) is False


def test_verify_rejects_a_different_certificate(tmp_path: Path) -> None:
    path = write_certificate(_cert(), cert_dir=tmp_path)
    assert verify_certificate(path, _cert(version=2)) is False


def test_write_fails_closed_when_cert_dir_is_a_file(tmp_path: Path) -> None:
    blocker = tmp_path / "certs"
    blocker.write_text("not a directory\n", encoding="utf-8")
    with pytest.raises(OSError):
        write_certificate(_cert(), cert_dir=blocker)
    assert not (tmp_path / "cert-demo-v1.json").exists()
