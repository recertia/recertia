"""S1: step edges are declared only by typed output bindings."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from contracts.criteria import SkillCertificationCriterion
from contracts.examples import bump_python_dep_version
from contracts.skill import (
    Hygiene,
    InputBinding,
    Provenance,
    SkillVersion,
    Step,
    StepOutput,
    step_dependencies,
)

_NOW = datetime(2026, 7, 30, tzinfo=timezone.utc)


def _version(*steps: Step) -> SkillVersion:
    """Minimal SkillVersion so DAG validators can be exercised without the canonical example."""

    return SkillVersion(
        skill_id="dag-probe",
        version=1,
        title="DAG probe skill",
        intent="Minimal skill used only to exercise step-DAG validators.",
        task_class="repo-chore",
        steps=list(steps),
        certification_criteria=[
            SkillCertificationCriterion(id="ok", kind="command", run="true"),
        ],
        provenance=Provenance(distilled_from_run="run-1", distilled_at=_NOW),
        hygiene=Hygiene(secret_scan="skipped"),
    )


def test_canonical_step_edges_are_derived_from_input_bindings() -> None:
    version = bump_python_dep_version()
    steps = {step.id: step for step in version.steps}

    assert step_dependencies(steps["edit"]) == {"locate"}
    assert step_dependencies(steps["repair"]) == {"sync", "changelog"}


def test_free_floating_depends_on_is_rejected() -> None:
    with pytest.raises(ValidationError, match="depends_on"):
        Step(id="consumer", intent="Consume a producer output.", depends_on=["producer"])  # type: ignore[call-arg]


def test_binding_must_reference_a_declared_source_output() -> None:
    data = bump_python_dep_version().model_dump(mode="json")
    data["steps"][2]["input_bindings"][0]["output"] = "not_declared"

    with pytest.raises(ValidationError, match="unknown output"):
        type(bump_python_dep_version()).model_validate(data)


def test_duplicate_step_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="step ids must be unique"):
        _version(
            Step(id="same", intent="First same-id step."),
            Step(id="same", intent="Second same-id step."),
        )


def test_step_cannot_bind_its_own_output() -> None:
    with pytest.raises(ValidationError, match="cannot bind its own"):
        _version(
            Step(
                id="loop",
                intent="Binds its own output.",
                outputs=[StepOutput(name="out", type="string")],
                input_bindings=[InputBinding(input="x", source_step="loop", output="out")],
            )
        )


def test_cyclic_input_bindings_are_rejected() -> None:
    with pytest.raises(ValidationError, match="contains a cycle"):
        _version(
            Step(
                id="a",
                intent="Produces a for b.",
                outputs=[StepOutput(name="out_a", type="string")],
                input_bindings=[InputBinding(input="from_b", source_step="b", output="out_b")],
            ),
            Step(
                id="b",
                intent="Produces b for a.",
                outputs=[StepOutput(name="out_b", type="string")],
                input_bindings=[InputBinding(input="from_a", source_step="a", output="out_a")],
            ),
        )


def test_binding_must_reference_a_declared_source_step() -> None:
    with pytest.raises(ValidationError, match="unknown source step"):
        _version(
            Step(
                id="consumer",
                intent="Binds a missing producer.",
                input_bindings=[
                    InputBinding(input="x", source_step="missing", output="out"),
                ],
            )
        )
