"""One-shot migration for pre-REC-154 episodic cases with raw hygiene reasons (P2-B5).

Dry run by default. Rewrites content-addressed case blobs, ``index.jsonl`` rows, and
rebuilds ``clusters.json`` when ``apply=True``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from contracts.cluster import FailureClusterRow
from contracts.failure import CLASSES_EXCLUDED_FROM_TRUST
from recertia.memory.episodic import CaseRecord
from recertia.memory.episodic.clusters import ClusterStore, normalize_signature
from recertia.rsi.models import HYGIENE_REASON_FAILURE_CLASSES


@dataclass(frozen=True)
class EpisodicMigrationReport:
    """Counts and flags from a legacy hygiene failure-class migration run."""

    dry_run: bool
    cases_scanned: int
    mapped_counts: dict[str, int]
    duplicates_migrated: int
    ok_checked: int
    ok_with_dead_end: int
    cases_updated: int
    index_rows_updated: int
    clusters_rebuilt: bool
    clusters_before: int
    clusters_after: int


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    tmp = dest.with_name(f"{dest.name}.tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)


def _atomic_write_text(dest: Path, text: str) -> None:
    tmp = dest.with_name(f"{dest.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(dest)


def _ensure_duplicate_in_excerpt(excerpt: str) -> str:
    if "duplicate" in excerpt.lower():
        return excerpt
    return f"duplicate:{excerpt}" if excerpt else "duplicate"


def migrate_legacy_hygiene_failure_classes(
    episodic_root: Path | str,
    *,
    apply: bool = False,
    min_runs: int = 3,
    min_sessions: int = 2,
) -> EpisodicMigrationReport:
    """Migrate legacy episodic cases whose ``failure_class`` holds a raw hygiene reason.

    Dry run by default (``apply=False``): reads files only and makes no filesystem writes.
    When ``apply=True``:
    - Maps legacy raw hygiene reasons in ``HYGIENE_REASON_FAILURE_CLASSES`` to their
      canonical ``FailureClass``, preserving the raw reason in ``dead_end.why_failed``.
    - Converts legacy ``"duplicate"`` cases to ``outcome="abandoned"``,
      ``failure_class=None``, ``dead_end=None`` (``has_dead_end=False``), keeping
      ``"duplicate"`` in ``request_excerpt``.
    - Checks and reports legacy ``"ok"`` cases; leaves normal ``"ok"`` cases without a
      dead end unchanged, and clears any unexpected dead end on an ``"ok"`` case.
    - Updates content-addressed case files and ``index.jsonl`` hashes, cleans up
      unreferenced old case files, and rebuilds ``clusters.json``.
    """

    root = Path(episodic_root)
    cases_dir = root / "cases"
    index_path = root / "index.jsonl"
    clusters_path = root / "clusters.json"

    rows: list[dict] = []
    if index_path.exists():
        with index_path.open(encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    rows.append(json.loads(stripped))

    loaded_cases: dict[str, CaseRecord] = {}
    mapped_counts: dict[str, int] = {}
    duplicates_migrated = 0
    ok_checked = 0
    ok_with_dead_end = 0
    cases_updated = 0
    index_rows_updated = 0

    new_rows: list[dict] = []
    migrated_pairs: list[tuple[dict, CaseRecord]] = []
    cases_to_write: dict[str, bytes] = {}
    old_hashes_replaced: set[str] = set()

    for row in rows:
        old_hash = str(row["hash"])
        case = loaded_cases.get(old_hash)
        if case is None:
            case = CaseRecord.model_validate_json(
                (cases_dir / f"{old_hash}.json").read_text(encoding="utf-8")
            )
            loaded_cases[old_hash] = case

        raw_fc = case.failure_class if case.failure_class is not None else row.get("failure_class")
        new_case = case
        changed = False

        if isinstance(raw_fc, str) and raw_fc in HYGIENE_REASON_FAILURE_CLASSES:
            mapped_fc = HYGIENE_REASON_FAILURE_CLASSES[raw_fc]
            new_case = case.model_copy(update={"failure_class": mapped_fc})
            mapped_counts[raw_fc] = mapped_counts.get(raw_fc, 0) + 1
            changed = True
        elif raw_fc == "duplicate":
            new_case = case.model_copy(
                update={
                    "outcome": "abandoned",
                    "failure_class": None,
                    "dead_end": None,
                    "request_excerpt": _ensure_duplicate_in_excerpt(case.request_excerpt),
                }
            )
            duplicates_migrated += 1
            changed = True
        elif raw_fc == "ok" or (
            raw_fc is None and case.approach == "rsi-hygiene" and case.outcome == "solved"
        ):
            ok_checked += 1
            if case.dead_end is not None or bool(row.get("has_dead_end")):
                ok_with_dead_end += 1
                new_case = case.model_copy(
                    update={"failure_class": None, "dead_end": None}
                )
                changed = True

        if changed:
            new_blob = new_case.model_dump_json().encode()
            new_hash = hashlib.sha256(new_blob).hexdigest()
            new_row = {
                **row,
                "hash": new_hash,
                "outcome": new_case.outcome,
                "failure_class": new_case.failure_class,
                "has_dead_end": new_case.dead_end is not None,
            }
            cases_updated += 1
            if new_row != row:
                index_rows_updated += 1
            if new_hash != old_hash:
                old_hashes_replaced.add(old_hash)
            cases_to_write[new_hash] = new_blob
            new_rows.append(new_row)
            migrated_pairs.append((new_row, new_case))
        else:
            new_rows.append(row)
            migrated_pairs.append((row, case))

    rebuilt_clusters: dict[str, FailureClusterRow] = {}
    for row, case in migrated_pairs:
        if (
            case.dead_end is not None
            and case.task_class
            and case.failure_class not in CLASSES_EXCLUDED_FROM_TRUST
        ):
            sig = normalize_signature(case.dead_end.why_failed, case.failure_class)
            key = ClusterStore.key(case.task_class, sig)
            current = rebuilt_clusters.get(key) or FailureClusterRow(
                task_class=case.task_class,
                signature=sig,
                min_runs=min_runs,
                min_sessions=min_sessions,
            )
            rebuilt_clusters[key] = current.note(
                run_id=case.run_id,
                session_id=case.session_id or case.run_id,
                case_hash=str(row["hash"]),
                at=case.recorded_at,
            )

    rebuilt_payload = {
        key: cluster_row.model_dump(mode="json")
        for key, cluster_row in rebuilt_clusters.items()
    }
    rebuilt_text = json.dumps(rebuilt_payload, indent=2) + "\n"

    existing_clusters_text: str | None = None
    clusters_before = 0
    if clusters_path.exists():
        existing_clusters_text = clusters_path.read_text(encoding="utf-8")
        clusters_before = len(json.loads(existing_clusters_text))

    clusters_changed = (
        (existing_clusters_text is None and bool(rebuilt_payload))
        or (existing_clusters_text is not None and existing_clusters_text != rebuilt_text)
    )

    if apply:
        if cases_to_write:
            cases_dir.mkdir(parents=True, exist_ok=True)
            for new_hash, blob in cases_to_write.items():
                dest = cases_dir / f"{new_hash}.json"
                if not dest.exists() or dest.read_bytes() != blob:
                    _atomic_write_bytes(dest, blob)

        if index_rows_updated > 0:
            index_text = "".join(json.dumps(r) + "\n" for r in new_rows)
            _atomic_write_text(index_path, index_text)

        if clusters_changed:
            clusters_path.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(clusters_path, rebuilt_text)

        if old_hashes_replaced:
            referenced = {str(r["hash"]) for r in new_rows}
            for old_hash in old_hashes_replaced:
                if old_hash not in referenced:
                    old_file = cases_dir / f"{old_hash}.json"
                    if old_file.exists():
                        old_file.unlink()

    return EpisodicMigrationReport(
        dry_run=not apply,
        cases_scanned=len(rows),
        mapped_counts=mapped_counts,
        duplicates_migrated=duplicates_migrated,
        ok_checked=ok_checked,
        ok_with_dead_end=ok_with_dead_end,
        cases_updated=cases_updated,
        index_rows_updated=index_rows_updated,
        clusters_rebuilt=clusters_changed,
        clusters_before=clusters_before,
        clusters_after=len(rebuilt_clusters),
    )
