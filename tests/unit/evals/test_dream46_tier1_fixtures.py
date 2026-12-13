"""Dream-46 Tier 1 fixtures are Goal-shaped observation inputs, not promotion evidence."""

from __future__ import annotations

from pathlib import Path

import pytest

from contracts.goal import Goal, compile_goal

REPO = Path(__file__).resolve().parents[3]
ROOT = REPO / "evals" / "dream46-tier1"
CASES = ("add-pytest-workflow", "brief-from-notes", "repair-off-by-one")


def test_fixture_case_set_is_exact() -> None:
    found = sorted(p.name for p in ROOT.iterdir() if p.is_dir())
    assert found == sorted(CASES)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "candidate" in readme
    assert "promotion evidence" in readme.lower()


@pytest.mark.parametrize("case", CASES)
def test_task_json_is_a_goal_and_workspace_exists(case: str) -> None:
    path = ROOT / case / "task.json"
    goal = Goal.model_validate_json(path.read_text(encoding="utf-8"))
    assert goal.goal_id
    assert goal.task_class
    assert compile_goal(goal)
    workspace = ROOT / case / "workspace"
    assert workspace.is_dir()
    assert any(p.is_file() for p in workspace.rglob("*"))


def test_fixtures_are_not_promotion_evidence() -> None:
    assert list(ROOT.rglob("expect.json")) == []
    assert list(ROOT.rglob("*promotion*")) == []
    assert list(ROOT.rglob("goal.json")) == []


def test_no_printenv_criterion_is_not_a_tautology() -> None:
    goal = Goal.model_validate_json(
        (ROOT / "add-pytest-workflow" / "task.json").read_text(encoding="utf-8")
    )
    crit = next(d for d in goal.desired if d.id == "no_printenv")
    assert crit.kind == "command" and crit.run
    assert "|| true" not in crit.run
    assert "printenv" in crit.run
