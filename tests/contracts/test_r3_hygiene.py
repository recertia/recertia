"""R3 contract-CI checks: cross-refs, milestone deps, assumptions hygiene."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.check_assumptions_hygiene import ASSUMPTION_REF_RE, parse_statuses  # noqa: E402
from scripts.check_assumptions_hygiene import check as check_assumptions  # noqa: E402
from scripts.check_cross_refs import check as check_cross_refs  # noqa: E402
from scripts.check_milestone_deps import check as check_milestone_deps  # noqa: E402


def _run(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / script), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )


def test_cross_refs_script_passes() -> None:
    result = _run("check_cross_refs.py")
    assert result.returncode == 0, result.stderr or result.stdout


def test_milestone_deps_script_passes() -> None:
    result = _run("check_milestone_deps.py")
    assert result.returncode == 0, result.stderr or result.stdout


def test_assumptions_hygiene_script_passes() -> None:
    result = _run("check_assumptions_hygiene.py")
    assert result.returncode == 0, result.stderr or result.stdout


def test_assumptions_hygiene_flags_unmarked_gate(tmp_path: Path) -> None:
    assumptions = tmp_path / "assumptions.md"
    assumptions.write_text(
        "## a1. Claim\n\n- **Status:** `untested` — no evidence\n",
        encoding="utf-8",
    )
    plan = tmp_path / "plan.md"
    plan.write_text(
        "## M4 — x\n\n**Done when:** must achieve a1 positive lift on traffic.\n",
        encoding="utf-8",
    )
    errors = check_assumptions(plan, assumptions)
    assert errors and "a1" in errors[0]


def test_assumptions_hygiene_bare_ref_matches_every_register_id() -> None:
    """Bare aN must keep up with docs/assumptions.md (a[123] missed a4/a9/a10)."""

    statuses = parse_statuses()
    assert {"a1", "a2", "a3", "a4", "a9", "a10"} <= set(statuses)
    for claim_id in statuses:
        found = {
            match.group(1) or match.group(2)
            for match in ASSUMPTION_REF_RE.finditer(f"cite {claim_id} in the done-when")
        }
        assert found == {claim_id}, (claim_id, found)


def test_assumptions_hygiene_flags_ids_beyond_a1_a2_a3(tmp_path: Path) -> None:
    assumptions = tmp_path / "assumptions.md"
    assumptions.write_text(
        "## a4. Judge\n\n- **Status:** `untested` — none\n\n"
        "## a9. Condensed\n\n- **Status:** `under evaluation` — harness\n\n"
        "## a10. Recuris\n\n- **Status:** `untested` — none\n",
        encoding="utf-8",
    )
    for claim_id, phrase in (
        ("a4", "a4 false-pass"),
        ("a9", "a9 divergence"),
        ("a10", "a10 lift versus M0"),
    ):
        plan = tmp_path / f"{claim_id}.md"
        plan.write_text(
            f"## M4 — x\n\n**Done when:** must achieve {phrase} on traffic.\n",
            encoding="utf-8",
        )
        errors = check_assumptions(plan, assumptions)
        assert errors, claim_id
        assert claim_id in errors[0]


def test_assumptions_hygiene_allows_marked_research_outcome(tmp_path: Path) -> None:
    assumptions = tmp_path / "assumptions.md"
    assumptions.write_text(
        "## a10. Recuris\n\n- **Status:** `untested` — none\n",
        encoding="utf-8",
    )
    plan = tmp_path / "plan.md"
    plan.write_text(
        "## M4 — x\n\n**Done when:** a10 interval is a research outcome, not a merge gate.\n",
        encoding="utf-8",
    )
    assert check_assumptions(plan, assumptions) == []


def test_assumptions_hygiene_ignores_sha256_tokens(tmp_path: Path) -> None:
    assumptions = tmp_path / "assumptions.md"
    assumptions.write_text(
        "## a1. Claim\n\n- **Status:** `untested` — no evidence\n",
        encoding="utf-8",
    )
    plan = tmp_path / "plan.md"
    plan.write_text(
        "## M4 — x\n\n**Done when:** prefix_sha256 of the overlay matches.\n",
        encoding="utf-8",
    )
    assert check_assumptions(plan, assumptions) == []


def test_milestone_deps_flags_early_symbol(tmp_path: Path) -> None:
    plan = tmp_path / "plan.md"
    plan.write_text(
        "## M1 — memory\n\n**Done when:** JobRunner mines skills and mean_composition_depth rises.\n",
        encoding="utf-8",
    )
    errors = check_milestone_deps(plan)
    assert any("JobRunner" in e for e in errors)


def test_cross_refs_flags_dangling(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("[missing](nope.md#gone)\n", encoding="utf-8")
    errors = check_cross_refs(docs)
    assert errors


def test_cross_refs_flags_incomplete_split_index(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "architecture.md").write_text("# Architecture\n", encoding="utf-8")
    errors = check_cross_refs(docs)
    assert any("missing split-document topic" in error for error in errors)


def test_architecture2_compiles_every_adr() -> None:
    """A new ``docs/adr/*.md`` file must be listed in generate_architecture2 SECTIONS.

    Spec topic files are a sibling ratchet. Architecture remaining-work-sr
    and remaining-work-rc stay siblings until a fold PR, not guessed here.
    """

    from scripts.generate_architecture2 import SECTIONS

    listed = {rel for _part, files in SECTIONS for rel in files if rel.startswith("adr/")}
    on_disk = {f"adr/{path.name}" for path in (REPO_ROOT / "docs" / "adr").glob("*.md")}
    assert listed == on_disk, (
        "architecture2 SECTIONS drifted from docs/adr/: "
        f"missing={sorted(on_disk - listed)} extra={sorted(listed - on_disk)}"
    )
