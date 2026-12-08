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


@needs_bash
def test_guard_new_branch_push_checks_the_head_commit(repo: Path) -> None:
    head = _commit(repo, ["foo/.env"], "add env")
    assert _run_guard(repo, ZERO, head).returncode != 0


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
