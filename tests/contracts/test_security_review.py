"""Static Python security-review script (scripts/security_review.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.security_review import review  # noqa: E402


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "security_review.py"), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )


def test_security_review_script_passes_on_repo() -> None:
    result = _run("--check")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Result: PASS" in result.stdout


def test_json_report_round_trip(tmp_path: Path) -> None:
    out = tmp_path / "report.json"
    result = _run("--check", "--json", str(out))
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["ok"] is True
    assert payload["summary"]["high"] == 0
    assert payload["summary"]["controls_failed"] == 0
    assert payload["summary"]["controls_total"] == 20
    assert {c["id"] for c in payload["controls"]} == {
        "container-no-new-privileges",
        "container-cap-drop-all",
        "container-network-none",
        "container-no-root",
        "local-exec-capability",
        "api-local-fail-closed",
        "assertion-sandbox",
        "api-key-pbkdf2",
        "hygiene-refuse-store",
        "t3-import-boundary",
        "console-auth-default-off",
        "fetch-https-no-redirect",
        "no-legacy-key-scan",
        "promote-requires-scope",
        "no-execution-backend-env-write",
        "run-event-log-tenant-path",
        "policy-decision-point-referenced",
        "api-umask-077",
        "cookie-post-origin-check",
        "oidc-authorize-nonce",
    }


def test_flags_eval_and_pickle(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text(
        "import pickle\n\ndef run(blob):\n    return eval(blob) or pickle.loads(blob)\n",
        encoding="utf-8",
    )
    report = review(tmp_path, profile="python")
    rules = {f.rule for f in report.findings}
    assert "dynamic-eval" in rules
    assert "pickle-deserialize" in rules
    assert not report.ok()


def test_does_not_flag_method_eval_or_json_loads(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text(
        "import json\n\nclass Safe:\n    def eval(self, node):\n        return node\n\n"
        "def load(raw, workdir):\n    return Safe().eval(raw) or json.loads(raw)\n",
        encoding="utf-8",
    )
    report = review(tmp_path, profile="python")
    assert report.findings == []
    assert report.ok()


def test_flags_shell_true_and_dict_form(tmp_path: Path) -> None:
    (tmp_path / "shell.py").write_text(
        "import subprocess\n"
        "subprocess.run('true', shell=True)\n"
        "kwargs = {'shell': True}\n",
        encoding="utf-8",
    )
    report = review(tmp_path, profile="python")
    assert sum(1 for f in report.findings if f.rule == "subprocess-shell") >= 2


def test_suppression_comment_skips_finding(tmp_path: Path) -> None:
    (tmp_path / "gated.py").write_text(
        "import subprocess\n"
        "subprocess.run('true', shell=True)  # recertia-security-ok: capability-gated\n",
        encoding="utf-8",
    )
    report = review(tmp_path, profile="python")
    assert report.findings == []


def test_flags_planted_secret(tmp_path: Path) -> None:
    (tmp_path / "leak.py").write_text(
        "token = 'ghp_123456789012345678901234567890123456'\n",
        encoding="utf-8",
    )
    report = review(tmp_path, profile="python")
    assert any(f.rule == "secret-github_pat" for f in report.findings)


def test_recertia_controls_fail_when_hardening_removed(tmp_path: Path) -> None:
    (tmp_path / "contracts").mkdir()
    solver = tmp_path / "src" / "recertia" / "solver"
    solver.mkdir(parents=True)
    (solver / "container.py").write_text("# empty sandbox\n", encoding="utf-8")
    report = review(tmp_path, profile="recertia")
    failed = {c.id for c in report.failed_controls()}
    assert "container-no-new-privileges" in failed
    assert "local-exec-capability" in failed
    assert not report.ok()


def test_ast_controls_flag_an_execution_backend_write(tmp_path: Path) -> None:
    pkg = tmp_path / "src" / "recertia"
    pkg.mkdir(parents=True)
    (pkg / "bad.py").write_text(
        'import os\nos.environ["RECERTIA_EXECUTION_BACKEND"] = "local"\n',
        encoding="utf-8",
    )
    from scripts.security_review import check_ast_controls

    results = {item.id: item.ok for item in check_ast_controls(tmp_path)}
    assert results["no-execution-backend-env-write"] is False
    assert results["run-event-log-tenant-path"] is False
    assert results["policy-decision-point-referenced"] is False


def test_ast_controls_flag_missing_umask_and_origin(tmp_path: Path) -> None:
    api = tmp_path / "src" / "recertia" / "api"
    api.mkdir(parents=True)
    (api / "__init__.py").write_text("def create_app():\n    return None\n", encoding="utf-8")
    # cookie-post-origin-check reads routes/auth.py (console_session_routes.py is gone).
    routes = api / "routes"
    routes.mkdir()
    (routes / "auth.py").write_text(
        "def _reject_foreign_origin(request):\n    return None\n"
        "def dev_login():\n    return None\n"
        "def logout():\n    return None\n"
        "def switch_tenant():\n    return None\n",
        encoding="utf-8",
    )
    from scripts.security_review import check_ast_controls

    results = {item.id: item.ok for item in check_ast_controls(tmp_path)}
    assert results["api-umask-077"] is False
    assert results["cookie-post-origin-check"] is False
    assert results["oidc-authorize-nonce"] is False
    live = {item.id: item.ok for item in check_ast_controls(REPO_ROOT)}
    assert live["api-umask-077"] is True
    assert live["cookie-post-origin-check"] is True
    assert live["oidc-authorize-nonce"] is True


def test_cookie_origin_control_requires_every_cookie_post(tmp_path: Path) -> None:
    """A retired console_session_routes.py plant would not be read; all three POSTs must call."""

    auth = tmp_path / "src" / "recertia" / "api" / "routes" / "auth.py"
    auth.parent.mkdir(parents=True)
    from scripts.security_review import check_ast_controls

    auth.write_text(
        "def _reject_foreign_origin(request):\n    return None\n"
        "def dev_login():\n    _reject_foreign_origin(None)\n"
        "def logout():\n    _reject_foreign_origin(None)\n"
        "def switch_tenant():\n    _reject_foreign_origin(None)\n",
        encoding="utf-8",
    )
    assert {c.id: c.ok for c in check_ast_controls(tmp_path)}["cookie-post-origin-check"] is True

    auth.write_text(
        "def _reject_foreign_origin(request):\n    return None\n"
        "def dev_login():\n    return None\n"
        "def logout():\n    _reject_foreign_origin(None)\n"
        "def switch_tenant():\n    _reject_foreign_origin(None)\n",
        encoding="utf-8",
    )
    assert {c.id: c.ok for c in check_ast_controls(tmp_path)}["cookie-post-origin-check"] is False


def test_subprocess_list_form_is_clean(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text(
        "import subprocess\nsubprocess.run(['git', 'status'], check=False)\n",
        encoding="utf-8",
    )
    report = review(tmp_path, profile="python")
    assert report.findings == []

def test_json_authoring_prior_paths_are_scanned_for_secrets(tmp_path: Path) -> None:
    """Old and new prior JSON paths are selected via production review dispatch."""

    from scripts.security_review import iter_files, review

    (tmp_path / "contracts").mkdir()
    pkg = tmp_path / "src" / "recertia"
    pkg.mkdir(parents=True)
    old_path = tmp_path / "policy" / "authoring-prior.json"
    new_path = pkg / "authoring-prior.json"
    old_path.parent.mkdir(parents=True)
    clean = {"schema_version": "1.0", "version": "ap-test", "notes": ["clean control"]}
    # Synthetic marker matched by existing github_pat rule. Not a real credential.
    marker = "ghp_" + ("A" * 36)
    planted = {"schema_version": "1.0", "version": "ap-test", "notes": [f"marker {marker}"]}

    import json as _json

    for path in (old_path, new_path):
        path.write_text(_json.dumps(clean) + "\n", encoding="utf-8")

    selected = iter_files(tmp_path, include_tests=False, scan_all=False)
    rels = {p.relative_to(tmp_path).as_posix() for p in selected}
    assert "policy/authoring-prior.json" in rels, rels
    assert "src/recertia/authoring-prior.json" in rels, rels

    clean_report = review(tmp_path, profile="python", scan_all=False, include_tests=False)
    clean_secrets = [
        f
        for f in clean_report.findings
        if f.rule.startswith("secret-")
        and f.path.replace("\\", "/").endswith("authoring-prior.json")
    ]
    assert clean_secrets == [], clean_secrets

    for path in (old_path, new_path):
        path.write_text(_json.dumps(planted) + "\n", encoding="utf-8")

    planted_report = review(tmp_path, profile="python", scan_all=False, include_tests=False)
    hits = [
        f
        for f in planted_report.findings
        if f.rule.startswith("secret-")
        and f.path.replace("\\", "/").endswith("authoring-prior.json")
    ]
    paths = sorted({f.path.replace("\\", "/") for f in hits})
    assert paths == [
        "policy/authoring-prior.json",
        "src/recertia/authoring-prior.json",
    ], (paths, hits)
    rules = {f.rule for f in hits}
    severities = {f.severity for f in hits}
    assert rules == {"secret-github_pat"}, rules
    assert severities == {"high"}, severities
    assert len(hits) == 2, hits
