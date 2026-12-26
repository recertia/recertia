"""ARCH-5 A2 CLI exits."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import typer
from typer.testing import CliRunner

from recertia.cli.exit import exit_code_for, principal_from_ctx, raise_exit
from recertia.cli.main import app
from recertia.errors import (
    Busy,
    ConfigError,
    Conflict,
    ExecutionUnavailable,
    Forbidden,
    NotFound,
    QuotaExceeded,
    Unauthorized,
)
from recertia.persistence.root_lock import RootBusy
from recertia.ports.identity import Principal

runner = CliRunner()


def test_not_found_is_1_invalid_is_2_ledger_verify_is_2(tmp_path: Path) -> None:
    assert exit_code_for(NotFound("missing")) == 1
    assert exit_code_for(ConfigError("bad")) == 2
    assert exit_code_for(Unauthorized("no")) == 3
    assert exit_code_for(Forbidden("no")) == 3
    assert exit_code_for(QuotaExceeded("cap")) == 4
    assert exit_code_for(Conflict("exists")) == 5
    assert exit_code_for(Busy("wait")) == 6
    assert exit_code_for(ExecutionUnavailable("down")) == 7

    # typer.Exit, not typer.exceptions.Exit: that module first ships in typer 0.27.2 and
    # the floor is 0.13. raise_exit raises typer.Exit, whose class differs by typer version.
    with pytest.raises(typer.Exit) as ty:
        raise_exit(NotFound("gone"))
    assert type(ty.value) is typer.Exit
    assert ty.value.exit_code == 1

    with pytest.raises(typer.Exit) as ty:
        raise_exit(ConfigError("bad"))
    assert type(ty.value) is typer.Exit
    assert ty.value.exit_code == 2

    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("{not json\n", encoding="utf-8")
    result = runner.invoke(app, ["ledger", "verify", "--runs-root", str(tmp_path)])
    assert result.exit_code == 2, result.stderr
    assert "LEDGER INVALID:" in result.stderr
    assert "LEDGER INVALID:" not in result.stdout


def test_principal_from_ctx_defaults_to_local_operator() -> None:
    local = Principal.local_operator()
    for ctx in (
        None,
        SimpleNamespace(obj=None),
        SimpleNamespace(obj="not-a-dict"),
        SimpleNamespace(obj={}),
        SimpleNamespace(obj={"principal": None}),
    ):
        got = principal_from_ctx(ctx)
        assert got.kind == "local_operator"
        assert got.subject == local.subject
        assert "platform_admin" in got.roles


def test_principal_from_ctx_returns_the_bound_principal() -> None:
    bound = Principal.from_api_key(
        key_id="k1", tenant_id="acme", scopes=frozenset({"runs"})
    )
    got = principal_from_ctx(SimpleNamespace(obj={"principal": bound}))
    assert got is bound


def test_root_busy_is_6() -> None:
    # ``root_busy`` is not in the A2 table: the code comes from ``RecertiaError.exit_code``.
    assert exit_code_for(RootBusy("root in use")) == 6

    with pytest.raises(typer.Exit) as ty:
        raise_exit(RootBusy("root in use"))
    assert type(ty.value) is typer.Exit
    assert ty.value.exit_code == 6
