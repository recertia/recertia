"""Fail-first tests for legacy raw hygiene-reason migration (P2-B5 / REC-159)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from typer.testing import CliRunner

from contracts.cluster import FailureClusterRow
from contracts.failure import CLASSES_EXCLUDED_FROM_TRUST, FAILURE_CLASSES
from recertia.cli.main import app
from recertia.memory.episodic import CaseRecord, DeadEnd, EpisodicStore
from recertia.memory.episodic.clusters import ClusterStore, normalize_signature
from recertia.memory.episodic.migrate import (
    EpisodicMigrationReport,
    migrate_legacy_hygiene_failure_classes,
)
from recertia.rsi.models import HYGIENE_REASON_FAILURE_CLASSES, HYGIENE_REASONS

ALL_MAPPED_REASONS = tuple(HYGIENE_REASON_FAILURE_CLASSES.keys())
EXCLUDED_RAW_REASONS = tuple(
    reason
    for reason, mapped in HYGIENE_REASON_FAILURE_CLASSES.items()
    if mapped in CLASSES_EXCLUDED_FROM_TRUST
)
TRUST_COUNTING_RAW_REASONS = tuple(
    reason
    for reason, mapped in HYGIENE_REASON_FAILURE_CLASSES.items()
    if mapped not in CLASSES_EXCLUDED_FROM_TRUST
)


def _write_raw_legacy_case(
    root: Path,
    case: CaseRecord,
    *,
    clusters: dict[str, FailureClusterRow] | None = None,
) -> tuple[str, dict]:
    """Write a pre-REC-154 case directly to disk, bypassing write validation."""

    cases_dir = root / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    blob = case.model_dump_json().encode()
    content_hash = hashlib.sha256(blob).hexdigest()
    (cases_dir / f"{content_hash}.json").write_bytes(blob)
    row = {
        "case_id": case.case_id,
        "hash": content_hash,
        "run_id": case.run_id,
        "attempt_no": case.attempt_no,
        "outcome": case.outcome,
        "failure_class": case.failure_class,
        "task_class": case.task_class,
        "approach": case.approach,
        "has_dead_end": case.dead_end is not None,
    }
    with (root / "index.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    if clusters is not None and case.dead_end is not None and case.task_class:
        sig = normalize_signature(case.dead_end.why_failed, case.failure_class)
        key = ClusterStore.key(case.task_class, sig)
        current = clusters.get(key) or FailureClusterRow(
            task_class=case.task_class,
            signature=sig,
        )
        clusters[key] = current.note(
            run_id=case.run_id,
            session_id=case.session_id or case.run_id,
            case_hash=content_hash,
            at=case.recorded_at,
        )
    return content_hash, row


def _flush_clusters(root: Path, clusters: dict[str, FailureClusterRow]) -> None:
    payload = {key: row.model_dump(mode="json") for key, row in clusters.items()}
    (root / "clusters.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _snapshot_tree(root: Path) -> dict[str, tuple[bytes, int]]:
    snap: dict[str, tuple[bytes, int]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            snap[rel] = (p.read_bytes(), p.stat().st_mtime_ns)
    return snap


def _build_legacy_fixture(root: Path) -> dict[str, list[str]]:
    """Create a temp fixture with every raw hygiene reason plus eligible legacy clusters."""

    base_time = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    clusters: dict[str, FailureClusterRow] = {}
    hashes_by_reason: dict[str, list[str]] = {r: [] for r in HYGIENE_REASONS}
    step = 0

    # Write 3 runs across 2 sessions for each mapped reason and for "duplicate" so
    # every raw-reason cluster reaches eligible=True before migration.
    for reason in (*ALL_MAPPED_REASONS, "duplicate"):
        for run_idx in range(3):
            step += 1
            case = CaseRecord(
                case_id=f"neg_{reason}_{run_idx}",
                run_id=f"run_{reason}_{run_idx}",
                session_id=f"sess_{reason}_{run_idx % 2}",
                attempt_no=0,
                task_class="repo-chore",
                request_excerpt=f"{reason}:abc123def456",
                outcome="failed",
                failure_class=reason,
                dead_end=DeadEnd(approach="rsi-hygiene", why_failed=reason),
                approach="rsi-hygiene",
                recorded_at=base_time + timedelta(minutes=step),
            )
            h, _ = _write_raw_legacy_case(root, case, clusters=clusters)
            hashes_by_reason[reason].append(h)

    # Normal legacy "ok" case: accepted hygiene artifact, solved, no dead end.
    step += 1
    ok_case = CaseRecord(
        case_id="art_ok_0",
        run_id="run_ok_0",
        session_id="sess_ok_0",
        attempt_no=0,
        task_class="repo-chore",
        request_excerpt="sha256:0123456789abcdef",
        outcome="solved",
        failure_class="ok",
        dead_end=None,
        transcript_ref="blobs/0123456789abcdef.json.gz",
        approach="rsi-hygiene",
        recorded_at=base_time + timedelta(minutes=step),
    )
    h_ok, _ = _write_raw_legacy_case(root, ok_case, clusters=clusters)
    hashes_by_reason["ok"].append(h_ok)

    # Also include a normal already-valid modern case that must stay untouched.
    step += 1
    valid_case = CaseRecord(
        case_id="modern_exec_0",
        run_id="run_modern_0",
        session_id="sess_modern_0",
        attempt_no=1,
        task_class="repo-chore",
        request_excerpt="fix lint",
        outcome="failed",
        failure_class="execution",
        dead_end=DeadEnd(approach="direct", why_failed="pytest failed"),
        approach="direct",
        recorded_at=base_time + timedelta(minutes=step),
    )
    h_modern, _ = _write_raw_legacy_case(root, valid_case, clusters=clusters)
    hashes_by_reason["modern"] = [h_modern]

    _flush_clusters(root, clusters)
    return hashes_by_reason


def test_dw1_dry_run_reports_counts_and_writes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    _build_legacy_fixture(root)
    before = _snapshot_tree(root)

    # Default call must be a dry run.
    report = migrate_legacy_hygiene_failure_classes(root)
    assert isinstance(report, EpisodicMigrationReport)
    assert report.dry_run is True
    assert report.mapped_counts == {reason: 3 for reason in ALL_MAPPED_REASONS}
    assert report.duplicates_migrated == 3
    assert report.ok_checked == 1
    assert report.ok_with_dead_end == 0
    assert report.cases_updated == 3 * len(ALL_MAPPED_REASONS) + 3
    assert report.index_rows_updated == 3 * len(ALL_MAPPED_REASONS) + 3
    assert report.clusters_rebuilt is True

    after = _snapshot_tree(root)
    assert after == before


def test_dw2_apply_maps_every_reason_keeps_why_failed_and_validates_hashes(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    old_hashes = _build_legacy_fixture(root)

    report = migrate_legacy_hygiene_failure_classes(root, apply=True)
    assert report.dry_run is False
    assert report.mapped_counts == {reason: 3 for reason in ALL_MAPPED_REASONS}

    store = EpisodicStore(root)
    rows = store.list_index()
    assert len(rows) == 3 * len(ALL_MAPPED_REASONS) + 3 + 1 + 1

    # Every index hash resolves to an existing case file whose sha256 matches.
    for row in rows:
        case_file = store.cases_dir / f"{row['hash']}.json"
        assert case_file.is_file(), f"missing case file for hash {row['hash']}"
        actual_sha = hashlib.sha256(case_file.read_bytes()).hexdigest()
        assert actual_sha == row["hash"]
        case = store.get(row["hash"])
        assert case.failure_class == row["failure_class"]
        assert case.outcome == row["outcome"]
        assert (case.dead_end is not None) == row["has_dead_end"]

    # Every mapped legacy reason has its mapped class and retains raw reason in why_failed.
    for reason, expected_class in HYGIENE_REASON_FAILURE_CLASSES.items():
        for run_idx in range(3):
            cid = f"neg_{reason}_{run_idx}"
            migrated = store.get_by_case_id(cid)
            assert migrated is not None
            assert migrated.failure_class == expected_class
            assert migrated.failure_class in FAILURE_CLASSES
            assert migrated.dead_end is not None
            assert migrated.dead_end.why_failed == reason
        # Old pre-migration hashes for replaced cases are no longer orphaned.
        for old_h in old_hashes[reason]:
            assert not (store.cases_dir / f"{old_h}.json").exists()


def test_dw3_duplicates_become_abandoned_and_ok_cases_reported_and_unchanged(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    old_hashes = _build_legacy_fixture(root)
    ok_hash_before = old_hashes["ok"][0]
    ok_bytes_before = (root / "cases" / f"{ok_hash_before}.json").read_bytes()

    report = migrate_legacy_hygiene_failure_classes(root, apply=True)
    assert report.duplicates_migrated == 3
    assert report.ok_checked == 1
    assert report.ok_with_dead_end == 0

    store = EpisodicStore(root)
    rows_by_id = {row["case_id"]: row for row in store.list_index()}

    for run_idx in range(3):
        cid = f"neg_duplicate_{run_idx}"
        row = rows_by_id[cid]
        case = store.get(row["hash"])
        assert case.outcome == "abandoned"
        assert case.failure_class is None
        assert case.dead_end is None
        assert "duplicate" in case.request_excerpt
        assert row["outcome"] == "abandoned"
        assert row["failure_class"] is None
        assert row["has_dead_end"] is False

    # Legacy "ok" case without dead end is reported and completely unchanged.
    ok_row = rows_by_id["art_ok_0"]
    assert ok_row["hash"] == ok_hash_before
    assert (store.cases_dir / f"{ok_hash_before}.json").read_bytes() == ok_bytes_before
    ok_case = store.get(ok_hash_before)
    assert ok_case.outcome == "solved"
    assert ok_case.dead_end is None


def test_dw3_q11_ok_case_with_unexpected_dead_end_is_reported_and_cleared(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    clusters: dict[str, FailureClusterRow] = {}
    bad_ok = CaseRecord(
        case_id="art_ok_bad",
        run_id="run_ok_bad",
        session_id="sess_ok_bad",
        attempt_no=0,
        task_class="repo-chore",
        request_excerpt="ok:deadend",
        outcome="solved",
        failure_class="ok",
        dead_end=DeadEnd(approach="rsi-hygiene", why_failed="ok"),
        approach="rsi-hygiene",
    )
    _write_raw_legacy_case(root, bad_ok, clusters=clusters)
    _flush_clusters(root, clusters)

    report = migrate_legacy_hygiene_failure_classes(root, apply=True)
    assert report.ok_checked == 1
    assert report.ok_with_dead_end == 1

    store = EpisodicStore(root)
    migrated = store.get_by_case_id("art_ok_bad")
    assert migrated is not None
    assert migrated.dead_end is None
    assert migrated.failure_class is None
    assert store.list_index()[0]["has_dead_end"] is False


def test_dw4_clusters_rebuilt_no_raw_prefixes_and_excluded_classes_not_eligible(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    _build_legacy_fixture(root)

    # Precondition: before migration, raw-reason clusters (including duplicate & timeout) are eligible.
    pre_store = EpisodicStore(root)
    pre_prefixes = {row.signature.split("::", 1)[0] for row in pre_store.clusters.eligible()}
    assert "duplicate" in pre_prefixes
    assert "timeout" in pre_prefixes
    assert "payload_too_large" in pre_prefixes

    migrate_legacy_hygiene_failure_classes(root, apply=True)

    raw_clusters = json.loads((root / "clusters.json").read_text(encoding="utf-8"))
    raw_reason_prefixes = set(HYGIENE_REASONS)
    for row_payload in raw_clusters.values():
        prefix = row_payload["signature"].split("::", 1)[0]
        assert prefix not in raw_reason_prefixes, f"raw reason prefix remained: {prefix}"
        assert prefix not in CLASSES_EXCLUDED_FROM_TRUST, f"excluded class remained: {prefix}"

    store = EpisodicStore(root)
    index_hashes = {row["hash"] for row in store.list_index()}
    eligible = store.clusters.eligible()
    eligible_sigs = {row.signature for row in eligible}

    # Trust-counting mapped reasons stay eligible with mapped class prefix and updated last_case_hash.
    for reason in TRUST_COUNTING_RAW_REASONS:
        expected_sig = normalize_signature(reason, HYGIENE_REASON_FAILURE_CLASSES[reason])
        assert expected_sig in eligible_sigs
        cluster = store.clusters.get("repo-chore", expected_sig)
        assert cluster is not None
        assert cluster.last_case_hash in index_hashes

    # Excluded mapped classes and duplicate never reach eligible().
    for row in eligible:
        prefix = row.signature.split("::", 1)[0]
        assert prefix not in CLASSES_EXCLUDED_FROM_TRUST
        assert prefix not in raw_reason_prefixes


def test_dw5_second_apply_is_idempotent_and_changes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    _build_legacy_fixture(root)

    first = migrate_legacy_hygiene_failure_classes(root, apply=True)
    assert first.cases_updated > 0
    assert first.clusters_rebuilt is True
    after_first = _snapshot_tree(root)

    second = migrate_legacy_hygiene_failure_classes(root, apply=True)
    assert second.dry_run is False
    assert second.mapped_counts == {}
    assert second.duplicates_migrated == 0
    assert second.ok_checked == 1
    assert second.ok_with_dead_end == 0
    assert second.cases_updated == 0
    assert second.index_rows_updated == 0
    assert second.clusters_rebuilt is False

    after_second = _snapshot_tree(root)
    assert after_second == after_first


def test_cli_migrate_episodic_failure_classes_defaults_to_dry_run(tmp_path: Path) -> None:
    root = tmp_path / "episodic"
    _build_legacy_fixture(root)
    before = _snapshot_tree(root)

    runner = CliRunner()
    dry = runner.invoke(app, ["migrate", "episodic-failure-classes", "--episodic-root", str(root)])
    assert dry.exit_code == 0, dry.output
    assert "dry_run=true" in dry.output.lower()
    assert _snapshot_tree(root) == before

    applied = runner.invoke(
        app, ["migrate", "episodic-failure-classes", "--episodic-root", str(root), "--apply"]
    )
    assert applied.exit_code == 0, applied.output
    assert "dry_run=false" in applied.output.lower()
    assert _snapshot_tree(root) != before
