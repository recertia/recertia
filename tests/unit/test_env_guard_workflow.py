"""env-guard.yml: the guard really blocks commits that add env files.

The guard test runs the workflow's own ``run:`` block against throwaway git repos, so the
shell the CI executes is the shell under test. Contents of the dummy files are never secrets.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/env-guard.yml"
ZERO = "0" * 40

needs_bash = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None or shutil.which("git") is None,
    reason="the guard is a bash step; needs bash and git",
)


def _doc() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(doc, dict)
    return doc


def _steps(job: str) -> list[dict]:
    return _doc()["jobs"][job]["steps"]


def _guard_script() -> str:
    step = next(s for s in _steps("env-file-guard") if "run" in s)
    return str(step["run"])


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def _commit(repo: Path, paths: list[str], message: str) -> str:
    for rel in paths:
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("PLACEHOLDER=1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _run_guard(repo: Path, base: str, head: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", _guard_script()],
        cwd=repo,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin", "BASE": base, "HEAD_SHA": head, "HOME": str(repo)},
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, ["README.md"], "base")
    return tmp_path


@needs_bash
@pytest.mark.parametrize(
    "path",
    [".env", "foo/.env", "a/b/.env", "docker/app.env", "prod.env", ".env.local", "svc/.env.production"],
)
def test_guard_fails_when_a_commit_adds_an_env_file(repo: Path, path: str) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, [path], "add env")
    result = _run_guard(repo, base, head)
    assert result.returncode != 0
    assert path in result.stdout
    assert "PLACEHOLDER" not in result.stdout + result.stderr


@needs_bash
@pytest.mark.parametrize(
    "path",
    ["src/app.py", "docker/app.env.example", ".env.example", "x/.env.sample", ".envrc", "environment.txt"],
)
def test_guard_passes_on_clean_and_template_files(repo: Path, path: str) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, [path], "clean")
    result = _run_guard(repo, base, head)
    assert result.returncode == 0, result.stdout + result.stderr


@needs_bash
def test_guard_still_fails_when_a_later_commit_deletes_the_env_file(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [".env"], "add env")
    _git(repo, "rm", "-q", ".env")
    _git(repo, "commit", "-q", "-m", "remove env")
    head = _git(repo, "rev-parse", "HEAD")
    assert _run_guard(repo, base, head).returncode != 0


MISSING = "f" * 40  # a well-formed SHA that no throwaway repo contains


@needs_bash
@pytest.mark.parametrize(
    ("base_kind", "head_kind"),
    [
        ("missing", "head"),  # unresolvable BASE
        ("base", "missing"),  # unresolvable HEAD
        ("empty", "head"),  # empty BASE
        ("base", "empty"),  # empty HEAD
        ("zero", "head"),  # all-zero BASE (github.event.before for a new branch / first push)
    ],
    ids=["unresolvable-base", "unresolvable-head", "empty-base", "empty-head", "zero-base"],
)
def test_guard_fails_closed_when_base_or_head_is_missing(repo: Path, base_kind: str, head_kind: str) -> None:
    """M1: an unknown range must fail the step, not report "no env file added"."""

    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, ["src/app.py"], "clean")
    kinds = {"base": base, "head": head, "missing": MISSING, "empty": "", "zero": ZERO}
    result = _run_guard(repo, kinds[base_kind], kinds[head_kind])
    assert result.returncode != 0, result.stdout + result.stderr
    assert "::error::env guard:" in result.stdout
    # The explicit rev-parse check must be what rejects it (not a later git failure).
    assert "does not resolve to a commit" in result.stdout or "is empty" in result.stdout
    assert "no env file added" not in result.stdout


@needs_bash
def test_guard_happy_path_passes_with_resolvable_base_and_head(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, ["src/app.py"], "clean")
    result = _run_guard(repo, base, head)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "no env file added" in result.stdout


def test_read_only_and_bounded() -> None:
    doc = _doc()
    assert doc["permissions"] == {"contents": "read"}
    assert sorted(doc["jobs"]) == ["env-file-guard"]
    for name, job in doc["jobs"].items():
        assert job.get("permissions") == {"contents": "read"}, name
        assert 0 < job["timeout-minutes"] <= 60, name
        assert job["steps"][0]["with"]["fetch-depth"] == 0, name


def test_triggers_are_push_to_main_and_pull_request_only() -> None:
    triggers = _doc()[True]  # PyYAML parses the bare key ``on`` as boolean True
    assert triggers == {"push": {"branches": ["main"]}, "pull_request": None}


def test_actions_are_sha_pinned() -> None:
    uses = [s["uses"] for job in _doc()["jobs"].values() for s in job["steps"] if "uses" in s]
    assert uses
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), ref


def test_no_secrets_and_no_artifacts() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "secrets." not in text
    assert "upload-artifact" not in text
