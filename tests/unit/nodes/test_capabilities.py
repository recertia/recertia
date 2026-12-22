"""Warn-mode grants name fields a node is not supposed to see."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from recertia.nodes.capabilities import undeclared_capabilities
from recertia.nodes.context import NodeContext

# Locked copy of ``_UNDECLARED``. A row change is an explicit grant-table edit.
_GRANT_ROWS: dict[str, frozenset[str]] = {
    "intake": frozenset({"tools", "model", "applicator", "index", "reviewer"}),
    "retrieve": frozenset({"tools", "reviewer", "index"}),
    "plan": frozenset({"index", "tools"}),
    "fan_out": frozenset({"tools", "reviewer", "index"}),
    "join": frozenset({"tools", "reviewer", "index"}),
    "solve": frozenset({"reviewer", "index"}),
    "validate": frozenset({"model", "index", "reviewer"}),
    "classify_failure": frozenset({"tools", "index"}),
    "evolve": frozenset({"tools", "index"}),
    "distill": frozenset({"tools", "index"}),
    "review": frozenset({"tools", "index"}),
    "store": frozenset({"tools", "model"}),
    "record_dead_end": frozenset({"tools", "index", "reviewer"}),
    "reject_draft": frozenset({"tools", "index"}),
    "finalize": frozenset({"tools", "model", "index"}),
}


def _ctx(**extra: object) -> NodeContext:
    return NodeContext(
        run_id="r",
        attempt_no=0,
        node="retrieve",
        workdir=Path("."),
        workspaces=object(),  # type: ignore[arg-type]
        ledger=object(),  # type: ignore[arg-type]
        ops=object(),  # type: ignore[arg-type]
        **extra,  # type: ignore[arg-type]
    )


def test_retrieve_context_has_no_index_maintenance() -> None:
    gaps = undeclared_capabilities("retrieve", _ctx(index=object(), retriever=object()))
    assert "index" in gaps
    assert "retriever" not in gaps


def test_validate_context_has_no_solver_model() -> None:
    gaps = undeclared_capabilities(
        "validate",
        _ctx(model=object(), verifier_model=object(), reviewer=None, index=None),
    )
    assert gaps == ["model"]


def test_unknown_node_reports_nothing() -> None:
    ctx = _ctx(
        tools=object(),
        model=object(),
        applicator=object(),
        index=object(),
        reviewer=object(),
    )
    assert undeclared_capabilities("not-a-node", ctx) == []


def test_none_and_missing_attributes_are_not_undeclared() -> None:
    assert undeclared_capabilities("retrieve", _ctx()) == []
    assert undeclared_capabilities("retrieve", _ctx(index=None, tools=None, reviewer=None)) == []
    assert undeclared_capabilities("retrieve", SimpleNamespace()) == []


def test_multiple_gaps_are_sorted() -> None:
    gaps = undeclared_capabilities(
        "retrieve",
        _ctx(tools=object(), reviewer=object(), index=object()),
    )
    assert gaps == ["index", "reviewer", "tools"]


@pytest.mark.parametrize(
    "node,forbidden",
    [pytest.param(node, forbidden, id=node) for node, forbidden in sorted(_GRANT_ROWS.items())],
)
def test_each_grant_row_reports_exactly_its_forbidden_fields(
    node: str, forbidden: frozenset[str]
) -> None:
    present = {name: object() for name in forbidden}
    assert undeclared_capabilities(node, _ctx(**present)) == sorted(forbidden)
