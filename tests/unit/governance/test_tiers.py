"""Longest-prefix matching for ADR-0005 module tiers."""

from __future__ import annotations

import pytest

from recertia.governance import (
    T3_FORBIDDEN_FOR_RUNS_AND_JOBS,
    TIER_BY_MODULE_PREFIX,
    tier_of,
)


def test_exact_registry_keys_and_one_child_match_their_tier() -> None:
    for prefix, tier in TIER_BY_MODULE_PREFIX.items():
        assert tier_of(prefix) == tier
        assert tier_of(f"{prefix}.child") == tier


def test_untiered_modules_are_none() -> None:
    assert tier_of("") is None
    assert tier_of("recertia") is None
    assert tier_of("recertia.cli") is None
    assert tier_of("recertia.memory") is None
    assert tier_of("recertia.evals") is None
    assert tier_of("recertia.evals.golden") is None


def test_prefix_boundary_does_not_match_a_longer_sibling() -> None:
    """Naive ``startswith(prefix)`` would mis-tier these real or plausible siblings."""

    assert tier_of("recertia.workspace") == "T0"
    assert tier_of("recertia.workspace.snapshot") == "T0"
    assert tier_of("recertia.workspaces") is None
    assert tier_of("recertia.workspaces.registry") is None
    assert tier_of("recertia.jobs") == "T1"
    assert tier_of("recertia.jobs.workers") == "T1"
    assert tier_of("recertia.job") is None
    assert tier_of("recertia.store") == "T0"
    assert tier_of("recertia.stats") is None


def test_memory_children_are_split_across_t0_and_t1() -> None:
    assert tier_of("recertia.memory.episodic") == "T0"
    assert tier_of("recertia.memory.episodic.store") == "T0"
    assert tier_of("recertia.memory.procedural") == "T1"
    assert tier_of("recertia.memory.procedural.store") == "T1"


def test_t3_forbidden_prefixes_are_t3_and_fake_edges_is_not_forbidden() -> None:
    for prefix in T3_FORBIDDEN_FOR_RUNS_AND_JOBS:
        assert tier_of(prefix) == "T3"
    assert tier_of("recertia.evals.fake_edges") == "T3"
    assert "recertia.evals.fake_edges" not in T3_FORBIDDEN_FOR_RUNS_AND_JOBS


def test_longest_prefix_wins_when_prefixes_nest(monkeypatch: pytest.MonkeyPatch) -> None:
    table = {**TIER_BY_MODULE_PREFIX, "recertia.evals": "T2"}
    monkeypatch.setattr("recertia.governance.tiers.TIER_BY_MODULE_PREFIX", table)
    assert tier_of("recertia.evals") == "T2"
    assert tier_of("recertia.evals.golden") == "T2"
    assert tier_of("recertia.evals.ablation") == "T3"
    assert tier_of("recertia.evals.ablation.sampler") == "T3"
