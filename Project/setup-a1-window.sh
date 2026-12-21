#!/usr/bin/env bash
# setup-a1-window.sh
# Bootstrap a host for the a1 causal_lift live window.
# Run from the root of a recertia/recertia checkout.
#
# Usage:
#   chmod +x setup-a1-window.sh
#   ./setup-a1-window.sh
#
# What it does:
#   1. Checks required environment
#   2. Creates local state directories
#   3. Runs a non-counting smoke test of the probe + metrics path
#   4. Prints the exact commands to start collecting live (non-fixture) traffic
#      and to inspect the lift interval

set -euo pipefail

echo "=== a1 causal_lift window setup ==="

# --- Environment checks ---
if [[ -z "${RECERTIA_EXECUTION_BACKEND:-}" ]]; then
  echo "WARNING: RECERTIA_EXECUTION_BACKEND is not set. Recommended: export RECERTIA_EXECUTION_BACKEND=container"
fi

if [[ "${RECERTIA_EXECUTION_BACKEND:-}" == "stub" ]]; then
  echo "ERROR: stub backend will not produce valid live observations. Set a real backend."
  exit 1
fi

# --- Local state ---
mkdir -p .recertia
mkdir -p .recertia/goals
echo "Local state directory ready: .recertia/"

# --- Smoke test (does NOT count toward the window) ---
echo ""
echo "--- Smoke test (fixtures/probes only; will not enter the lift sample) ---"
if command -v recertia >/dev/null 2>&1; then
  recertia probes run --probes evals/probes/repo-chore.json || echo "(probes smoke finished with non-zero; inspect above)"
else
  echo "recertia CLI not on PATH. Install the package or use python -m."
fi

if [[ -f scripts/weekly_metrics_report.py ]]; then
  python3 scripts/weekly_metrics_report.py \
    --eval-db .recertia/evals.db \
    --task-class repo-chore \
    --output .recertia/smoke-report.json || true
  echo "Smoke report written to .recertia/smoke-report.json (expect not established / insufficient data)"
fi

# --- Write pre-registration note ---
cat > .recertia/a1_window_pre_registration.md << EOF
# a1 confirmatory window — pre-registration
- Opened: $(date -u +%Y-%m-%dT%H:%M:%SZ)
- Task class: repo-chore
- Primary metric: first_attempt_success (treatment − control)
- Control: retrieval-suppressed ablation arm (rate from policy/default.json = 0.1)
- Interval: Newcombe–Wilson difference, level 0.95
- min_independent_runs: 5 (policy default)
- Noise band ε: 0.05 (adjust to measured baseline half-width if preferred)
- Decision: established_positive only if lower bound > 0 and runs ≥ floor; else not_established / low_run_count
- Integrity: fixtures, external effects, and explicit skills excluded
- Window voids if control rate leaves baseline ± ε
EOF
echo "Pre-registration note written to .recertia/a1_window_pre_registration.md"

# --- Instructions for the live window ---
cat <<'EOF'

=== Next steps (live traffic — these rows CAN enter the lift sample) ===

1. Review and lock the pre-registration note above before the first real observation.
   Adjust the noise band or window rule if needed, then do not change them.

2. Drive real repo-chore tasks (non-fixture).
   Use the golden/probe request texts as ordinary Goals against a real or realistic workspace.
   Do NOT mark them as eval fixtures.

   Example:
   recertia run --goal path/to/goal.json   # or your normal intake path
   # Repeat until both arms have trials.

3. Inspect the interval at any time:

   recertia lift --task-class repo-chore --eval-db .recertia/evals.db

   # or full weekly report:
   python3 scripts/weekly_metrics_report.py \
     --eval-db .recertia/evals.db \
     --task-class repo-chore \
     --output .recertia/weekly-report.json

4. When the pre-registered window closes, capture the printed interval,
   trial counts, and status, then update docs/assumptions.md.

Reminder:
- Live ablation_rate is 0.1 (policy). Code fallback is 0.05.
- Fixtures and probes do not count toward a1.
- Control arm is assigned automatically on eligible production runs.
- Empty or synthetic eval DBs are refused by the report path.
- A "not established" result is a valid, reportable outcome.
- Default backend is already container.

EOF

echo "Setup complete. Live collection has not started."
