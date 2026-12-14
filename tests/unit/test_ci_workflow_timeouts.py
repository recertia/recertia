"""REC-036: every job in the GitHub workflows sets ``timeout-minutes``.

Without it GitHub's default is 360 minutes, so a hang in a job (for example a
test process that cannot exit) holds a runner for six hours. A line scan, not
a YAML parser: these workflow files keep jobs at two spaces and job keys at four.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
CI_YML = WORKFLOWS / "ci.yml"
MAX_MINUTES = 60


def _job_timeouts(path: Path = CI_YML) -> dict[str, int | None]:
    jobs: dict[str, int | None] = {}
    in_jobs = False
    current: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\S", line):
            in_jobs = line.rstrip() == "jobs:"
            current = None
            continue
        if not in_jobs:
            continue
        job = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if job:
            current = job.group(1)
            jobs[current] = None
            continue
        timeout = re.match(r"^    timeout-minutes:\s*(\d+)\s*(#.*)?$", line)
        if timeout and current is not None:
            jobs[current] = int(timeout.group(1))
    return jobs


def test_ci_yml_has_jobs() -> None:
    assert set(_job_timeouts()) == {
        "ci",
        "commit-emails",
        "package-smoke",
        "container-smoke",
        "windows-root-lock",
        "image-build",
    }


def test_every_ci_job_has_a_bounded_timeout() -> None:
    timeouts = _job_timeouts()
    missing = sorted(name for name, minutes in timeouts.items() if minutes is None)
    assert missing == [], f"ci.yml jobs without timeout-minutes: {missing}"
    too_long = {name: m for name, m in timeouts.items() if m is not None and not 0 < m <= MAX_MINUTES}
    assert too_long == {}, f"timeout-minutes outside 1..{MAX_MINUTES}: {too_long}"


def test_every_workflow_job_has_a_bounded_timeout() -> None:
    files = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))
    assert files, "no workflow files found"
    for path in files:
        timeouts = _job_timeouts(path)
        missing = sorted(name for name, minutes in timeouts.items() if minutes is None)
        assert missing == [], f"{path.name} jobs without timeout-minutes: {missing}"
        too_long = {
            name: m for name, m in timeouts.items() if m is not None and not 0 < m <= MAX_MINUTES
        }
        assert too_long == {}, f"{path.name} timeout-minutes outside 1..{MAX_MINUTES}: {too_long}"


def test_ruff_preview_step_writes_the_uploaded_file() -> None:
    text = CI_YML.read_text(encoding="utf-8")
    assert "tee ruff-preview.txt" in text
    assert "path: ruff-preview.txt" in text
    assert "if-no-files-found: error" in text


def test_every_ci_checkout_drops_the_job_token() -> None:
    """REC-057: persist-credentials false so GITHUB_TOKEN is not left in .git/config."""

    doc = yaml.safe_load(CI_YML.read_text(encoding="utf-8"))
    checkouts = [
        step
        for job in doc["jobs"].values()
        for step in job.get("steps") or []
        if isinstance(step, dict) and str(step.get("uses", "")).startswith("actions/checkout@")
    ]
    assert checkouts
    missing = [
        step["uses"]
        for step in checkouts
        if (step.get("with") or {}).get("persist-credentials") is not False
    ]
    assert missing == [], missing
