#!/usr/bin/env python3
"""Orchestrate real measurement runs for Tier 1 Dream-46 candidates.

Does not promote skills or change SkillStatus.
Uses --ablation for control runs (matches current recertia run CLI).
"""
import argparse
import json
import subprocess
from pathlib import Path

TIER1 = [
    "add-pytest-workflow",
    "add-py-typed",
    "pin-dockerfile-base",
    "add-devcontainer",
    "redact-env-example",
    "brief-from-notes",
    "quote-span-exactly",
    "reject-uncited-link",
    "no-source-outside-notes",
    "repair-off-by-one",
    "fix-empty-slice",
    "stop-swallowing-exception",
]

def run_trials(skill_id: str, trials: int, fixture_dir: Path, ablation: bool = False) -> dict:
    goal = fixture_dir / "task.json"
    results = []
    for i in range(trials):
        cmd = [
            "recertia", "run",
            "--goal", str(goal.resolve()),
            "--runs-root", str(Path(".recertia").resolve()),
        ]
        if ablation:
            cmd.append("--ablation")
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=fixture_dir / "workspace" if (fixture_dir / "workspace").exists() else None,
        )
        results.append({
            "trial": i,
            "returncode": proc.returncode,
            "stdout_tail": (proc.stdout or "")[-400:],
            "stderr_tail": (proc.stderr or "")[-400:],
        })
    return {"skill": skill_id, "ablation": ablation, "trials": results}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("dream46-tier1-metrics.json"))
    parser.add_argument("--skill", default="add-pytest-workflow", help="Single skill for quick test")
    args = parser.parse_args()

    summary = []
    base = Path("evals/dream46-tier1")
    skills = [args.skill] if args.skill else TIER1
    for skill in skills:
        fixture = base / skill
        if not (fixture / "task.json").exists():
            print(f"skipping {skill}: no task.json")
            continue
        print(f"treatment trials for {skill}")
        summary.append(run_trials(skill, args.trials, fixture, ablation=False))
        print(f"control (ablation) trials for {skill}")
        summary.append(run_trials(skill, args.trials, fixture, ablation=True))

    payload = {
        "note": "Measurement-only. Candidates remain candidates. Feed observations into weekly metrics / soak record.",
        "results": summary,
    }
    args.output.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {args.output}")

if __name__ == "__main__":
    main()
