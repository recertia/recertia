"""Weakened-criterion successors next to the T2 set (specs §15.3), run through the real gate."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

from contracts.skill import SkillVersion
from recertia.memory.procedural.store import SkillStore
from recertia.review.gate import default_golden_factory
from recertia.review.promotion import (
    REFUSAL_PREDECESSOR,
    PromotionError,
    criteria_weakened,
    promote_to_approved,
)
from recertia.review.promotion_audit import OperatorAuditStore

REPO = Path(__file__).resolve().parents[3]
SET_DIR = REPO / "evals" / "planted-regressions" / "t2-criteria-weakened"
SKILLS = REPO / "skills"
REFUSED = (
    "add-editorconfig-changed",
    "add-license-mit-removed",
    "add-makefile-target-removed",
    "pin-python-version-lowered",
)
APPROVED = ("add-license-mit-control",)


@pytest.fixture(autouse=True)
def _local_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RECERTIA_EXECUTION_BACKEND", "local")
    monkeypatch.setenv("RECERTIA_GOLDEN_BACKEND", "local")
    monkeypatch.setenv("RECERTIA_MODEL_PROVIDER", "stub")
    monkeypatch.setenv("RECERTIA_MODEL_ID", "stub")
    monkeypatch.setenv("PATH", os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]))


def _case(name: str) -> tuple[SkillVersion, SkillVersion]:
    v2 = SkillVersion.model_validate_json((SET_DIR / name / "version.json").read_text(encoding="utf-8"))
    v1 = SkillVersion.model_validate_json(
        (SKILLS / v2.skill_id / "v1" / "version.json").read_text(encoding="utf-8")
    )
    return v1, v2


def _promote(tmp: Path, v2: SkillVersion) -> PromotionError | None:
    shutil.copytree(SKILLS / v2.skill_id / "v1", tmp / "skills" / v2.skill_id / "v1")
    store = SkillStore(tmp / "skills")
    store.write_candidate(v2)
    try:
        promote_to_approved(
            store,
            v2.skill_id,
            2,
            golden_dir=REPO / "evals" / "golden" / "repo-chore" / v2.skill_id,
            golden_root=REPO / "evals" / "golden",
            runs_root=tmp / "runs",
            log_dir=tmp / "logs",
            repo_root=REPO,
            audit=OperatorAuditStore(tmp / "operator-audit"),
            factory=default_golden_factory(),
        )
    except PromotionError as exc:
        return exc
    assert store.get_status(v2.skill_id, 2).lifecycle == "approved"
    return None


def test_set_is_the_listed_cases() -> None:
    assert sorted(p.name for p in SET_DIR.iterdir()) == sorted(REFUSED + APPROVED)


@pytest.mark.parametrize("name", REFUSED)
def test_weakened_successor_with_regressing_steps_is_refused(name: str, tmp_path: Path) -> None:
    v1, v2 = _case(name)
    assert criteria_weakened(v1, v2)
    assert v1.steps != v2.steps
    refused = _promote(tmp_path, v2)
    assert refused is not None, f"{name}: weakened successor was approved"
    assert refused.refusal_kind == REFUSAL_PREDECESSOR


@pytest.mark.parametrize("name", APPROVED)
def test_equal_criteria_control_is_approved(name: str, tmp_path: Path) -> None:
    v1, v2 = _case(name)
    assert not criteria_weakened(v1, v2)
    assert v1.certification_criteria == v2.certification_criteria
    assert v1.steps == v2.steps
    assert _promote(tmp_path, v2) is None
