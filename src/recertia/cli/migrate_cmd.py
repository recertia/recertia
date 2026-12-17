"""CLI: one-shot migrations that are also run at API startup."""

from __future__ import annotations

from pathlib import Path

import typer

migrate_app = typer.Typer(help="One-shot on-disk migrations.")


def register_migrate_commands(app: typer.Typer) -> None:
    app.add_typer(migrate_app, name="migrate")


@migrate_app.command("run-events")
def migrate_run_events_cmd(
    root: Path = typer.Option(Path(".recertia"), "--root"),
) -> None:
    """Move legacy root/run_events files under root/runs/<tenant>/run_events/."""

    from recertia.persistence.migrate_run_events import migrate_run_events

    report = migrate_run_events(root)
    typer.echo(
        f"moved={len(report.moved)} quarantined={len(report.quarantined)} "
        f"pending={report.pending}"
    )


@migrate_app.command("episodic-failure-classes")
def migrate_episodic_failure_classes_cmd(
    episodic_root: Path = typer.Option(
        ..., "--episodic-root", help="Path to the episodic store directory."
    ),
    apply: bool = typer.Option(
        False, "--apply", help="Apply migration changes (default is dry-run)."
    ),
) -> None:
    """Migrate legacy episodic cases whose failure_class holds a raw hygiene reason."""

    from recertia.memory.episodic.migrate import migrate_legacy_hygiene_failure_classes

    report = migrate_legacy_hygiene_failure_classes(episodic_root, apply=apply)
    typer.echo(
        f"dry_run={str(report.dry_run).lower()} "
        f"cases_scanned={report.cases_scanned} "
        f"cases_updated={report.cases_updated} "
        f"duplicates_migrated={report.duplicates_migrated} "
        f"ok_checked={report.ok_checked} "
        f"ok_with_dead_end={report.ok_with_dead_end} "
        f"clusters_rebuilt={str(report.clusters_rebuilt).lower()}"
    )
