"""Generated schema/*.schema.json must be valid Draft 2020-12 and accept the canonical example."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_CANONICAL = REPO_ROOT / "skills" / "bump-python-dep" / "v3"


def _load(path: Path) -> dict[str, Any]:
    loaded = json.loads(path.read_text())
    assert isinstance(loaded, dict)
    return loaded


def _validate(filename: str, instance: dict[str, Any]) -> None:
    schema = _load(REPO_ROOT / "schema" / filename)
    jsonschema.Draft202012Validator(schema).validate(instance)


def test_every_generated_schema_is_itself_valid() -> None:
    schema_dir = REPO_ROOT / "schema"
    for path in schema_dir.glob("*.schema.json"):
        schema = _load(path)
        jsonschema.Draft202012Validator.check_schema(schema)


def test_every_generated_schema_forbids_additional_properties() -> None:
    schema_dir = REPO_ROOT / "schema"
    for path in schema_dir.glob("*.schema.json"):
        schema = _load(path)
        assert schema.get("additionalProperties") is False, path.name


def test_canonical_skill_version_validates_against_generated_schema() -> None:
    _validate("skill_version.schema.json", _load(_CANONICAL / "version.json"))


def test_canonical_skill_status_validates_against_generated_schema() -> None:
    _validate("skill_status.schema.json", _load(_CANONICAL / "status.json"))


def test_canonical_skill_stats_validates_against_generated_schema() -> None:
    _validate("skill_stats.schema.json", _load(_CANONICAL / "stats.json"))


@pytest.mark.parametrize(
    ("filename", "example_name"),
    [
        ("skill_version.schema.json", "version.json"),
        ("skill_status.schema.json", "status.json"),
        ("skill_stats.schema.json", "stats.json"),
    ],
)
def test_canonical_examples_reject_unknown_properties(filename: str, example_name: str) -> None:
    example = _load(_CANONICAL / example_name)
    example["not_a_field"] = True
    with pytest.raises(jsonschema.ValidationError, match="not_a_field"):
        _validate(filename, example)


def test_skill_version_schema_rejects_lifecycle_status_field() -> None:
    """ADR-0007: lifecycle lives on SkillStatus, not SkillVersion."""
    example = _load(_CANONICAL / "version.json")
    example["lifecycle"] = "approved"
    with pytest.raises(jsonschema.ValidationError, match="lifecycle"):
        _validate("skill_version.schema.json", example)


def test_skill_status_schema_rejects_unknown_lifecycle() -> None:
    example = _load(_CANONICAL / "status.json")
    example["lifecycle"] = "live"
    with pytest.raises(jsonschema.ValidationError, match="live"):
        _validate("skill_status.schema.json", example)


def test_skill_status_schema_rejects_missing_skill_id() -> None:
    example = _load(_CANONICAL / "status.json")
    del example["skill_id"]
    with pytest.raises(jsonschema.ValidationError, match="skill_id"):
        _validate("skill_status.schema.json", example)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({"hex_share": 1.5}, "1.5"),
        ({"hex_share": -0.1}, "-0.1"),
        ({"max_status_writes_per_tick": 0}, "minimum"),
        ({"weekly_token_cap": -1}, "minimum"),
        ({"unknown": 1}, "unknown"),
    ],
)
def test_job_quota_schema_rejects_invalid_payloads(
    payload: dict[str, Any], needle: str
) -> None:
    with pytest.raises(jsonschema.ValidationError, match=needle):
        _validate("job_quota.schema.json", payload)
