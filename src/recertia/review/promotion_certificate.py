"""Sealed promotion certificates (ADR-0025 / #407).

Flag-gated (RECERTIA_SEALED_PROMOTION, default off). On successful promotion writes an immutable
certificate recording criteria hash, treatment/control (or variance floor), confirming runs,
lineage, policy version, and timestamp. Later verification uses the certificate rather than
a status flag. Does not alter promotion eligibility, golden gate, or control-arm computation.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contracts.skill import SkillVersion


def sealed_promotion_enabled() -> bool:
    """Feature flag, default off."""
    return os.environ.get("RECERTIA_SEALED_PROMOTION", "").lower() in ("1", "true", "yes")


class PromotionCertificate:
    """Immutable record of a successful promotion."""

    def __init__(
        self,
        skill_id: str,
        version: int,
        criteria_hash: str,
        policy_version: str,
        confirming_runs: int | None = None,
        variance_floor_status: str | None = None,
        treatment_summary: dict[str, Any] | None = None,
        control_summary: dict[str, Any] | None = None,
        lineage: list[str] | None = None,
        decided_at: datetime | None = None,
    ) -> None:
        self.skill_id = skill_id
        self.version = version
        self.criteria_hash = criteria_hash
        self.policy_version = policy_version
        self.confirming_runs = confirming_runs
        self.variance_floor_status = variance_floor_status
        self.treatment_summary = treatment_summary or {}
        self.control_summary = control_summary or {}
        self.lineage = lineage or []
        self.decided_at = decided_at or datetime.now(timezone.utc)
        self.cert_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        payload = {
            "skill_id": self.skill_id,
            "version": self.version,
            "criteria_hash": self.criteria_hash,
            "policy_version": self.policy_version,
            "confirming_runs": self.confirming_runs,
            "variance_floor_status": self.variance_floor_status,
            "treatment_summary": self.treatment_summary,
            "control_summary": self.control_summary,
            "lineage": self.lineage,
            "decided_at": self.decided_at.isoformat(),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "skill_id": self.skill_id,
            "version": self.version,
            "criteria_hash": self.criteria_hash,
            "policy_version": self.policy_version,
            "confirming_runs": self.confirming_runs,
            "variance_floor_status": self.variance_floor_status,
            "treatment_summary": self.treatment_summary,
            "control_summary": self.control_summary,
            "lineage": self.lineage,
            "decided_at": self.decided_at.isoformat(),
            "cert_hash": self.cert_hash,
        }


def criteria_hash(version: SkillVersion) -> str:
    """Stable hash of locked certification criteria."""
    dumped = [
        c.model_dump(exclude={"sensitivity_proof"}) for c in version.certification_criteria
    ]
    return hashlib.sha256(json.dumps(dumped, sort_keys=True).encode()).hexdigest()


def write_certificate(
    cert: PromotionCertificate,
    *,
    cert_dir: Path,
) -> Path:
    """Write immutable certificate file. Fail closed on error."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    path = cert_dir / f"{cert.skill_id}-v{cert.version}.json"
    # Atomic write
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cert.to_dict(), indent=2), encoding="utf-8")
    tmp.replace(path)
    # Make read-only after write (best-effort)
    try:
        path.chmod(0o444)
    except OSError:
        pass
    return path


def verify_certificate(path: Path, expected: PromotionCertificate) -> bool:
    """Verify a stored certificate matches the expected one (by hash)."""
    if not path.exists():
        return False
    stored = json.loads(path.read_text(encoding="utf-8"))
    return stored.get("cert_hash") == expected.cert_hash
