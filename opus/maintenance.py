"""Local SQLite diagnostics and verified backup/recovery utilities."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any, TextIO

from .store import SCHEMA_VERSION

REQUIRED_TABLES = ("incidents", "units", "dispatches", "audit_events")

# Identifiers cannot be bound as SQLite query parameters. Keep diagnostic SQL
# literals in a fixed allowlist rather than interpolating table names.
ROW_COUNT_QUERIES = {
    "incidents": "SELECT COUNT(*) FROM incidents",
    "units": "SELECT COUNT(*) FROM units",
    "dispatches": "SELECT COUNT(*) FROM dispatches",
    "audit_events": "SELECT COUNT(*) FROM audit_events",
}
INDEX_LIST_QUERIES = {
    "incidents": "PRAGMA index_list('incidents')",
    "dispatches": "PRAGMA index_list('dispatches')",
    "audit_events": "PRAGMA index_list('audit_events')",
}

REQUIRED_INDEXES = {
    "incidents": ("idx_incidents_status_created", "idx_incidents_severity_created"),
    "dispatches": ("idx_dispatches_incident_created", "idx_dispatches_created", "idx_dispatches_status_created", "idx_dispatches_one_active_per_unit"),
    "audit_events": ("idx_audit_created",),
}
REQUIRED_TRIGGERS = ("audit_events_no_update", "audit_events_no_delete")


def _existing_database(value: str | Path) -> Path:
    raw = str(value)
    if raw == ":memory:":
        raise ValueError("A filesystem database path is required.")
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {path}")
    return path


def _connect_read_only(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=5.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _inspect_connection(connection: sqlite3.Connection, path: Path) -> dict[str, Any]:
    integrity_messages = [
        str(row[0]) for row in connection.execute("PRAGMA integrity_check").fetchall()
    ]
    foreign_key_violations = [
        dict(row) for row in connection.execute("PRAGMA foreign_key_check").fetchall()
    ]
    schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    table_names = {
        str(row["name"])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    missing_tables = sorted(set(REQUIRED_TABLES) - table_names)
    row_counts: dict[str, int] = {}
    for table in REQUIRED_TABLES:
        if table in table_names:
            row_counts[table] = int(
                connection.execute(ROW_COUNT_QUERIES[table]).fetchone()[0]
            )

    index_details: dict[str, dict[str, bool]] = {}
    for table, query in INDEX_LIST_QUERIES.items():
        if table not in table_names:
            continue
        for row in connection.execute(query).fetchall():
            index_details[str(row["name"])] = {
                "unique": bool(row["unique"]),
                "partial": bool(row["partial"]),
            }
    missing_indexes = sorted(
        name
        for names in REQUIRED_INDEXES.values()
        for name in names
        if name not in index_details
    )
    active_unit_index = index_details.get("idx_dispatches_one_active_per_unit", {})
    active_unit_constraint_ok = (
        active_unit_index.get("unique") is True
        and active_unit_index.get("partial") is True
    )
    trigger_names = {
        str(row["name"])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'trigger'"
        ).fetchall()
    }
    missing_triggers = sorted(set(REQUIRED_TRIGGERS) - trigger_names)
    integrity_ok = integrity_messages == ["ok"]
    foreign_keys_ok = not foreign_key_violations
    schema_ok = (
        schema_version == SCHEMA_VERSION
        and not missing_tables
        and not missing_indexes
        and not missing_triggers
        and active_unit_constraint_ok
    )
    return {
        "database": str(path),
        "sqlite_version": sqlite3.sqlite_version,
        "schema_version": schema_version,
        "supported_schema_version": SCHEMA_VERSION,
        "integrity_check": integrity_messages,
        "foreign_key_violations": foreign_key_violations,
        "row_counts": row_counts,
        "missing_tables": missing_tables,
        "missing_indexes": missing_indexes,
        "missing_triggers": missing_triggers,
        "active_unit_unique_constraint_ok": active_unit_constraint_ok,
        "integrity_ok": integrity_ok,
        "foreign_keys_ok": foreign_keys_ok,
        "schema_ok": schema_ok,
        "ok": integrity_ok and foreign_keys_ok and schema_ok,
    }


def inspect_database(database_path: str | Path) -> dict[str, Any]:
    """Run read-only SQLite integrity and schema checks."""
    path = _existing_database(database_path)
    connection = _connect_read_only(path)
    try:
        return _inspect_connection(connection, path)
    finally:
        connection.close()


def _sha256_file(path: Path) -> str:
    """Return a streaming SHA-256 digest for a completed database artifact."""
    digest = hashlib.sha256()
    with path.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _publish_verified_database(
    source: Path,
    destination_path: str | Path,
    *,
    overwrite: bool,
    operation: str,
) -> dict[str, Any]:
    """Copy a verified SQLite database and atomically publish the checked copy."""
    destination_input = Path(destination_path).expanduser()
    if destination_input.is_symlink():
        raise ValueError(f"{operation} destination must not be a symbolic link.")
    destination = destination_input.resolve()
    if source == destination:
        raise ValueError(f"{operation} destination must differ from the source database.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not overwrite:
        raise FileExistsError(f"Destination already exists: {destination}")

    source_report = inspect_database(source)
    if not source_report["ok"]:
        raise RuntimeError(
            f"Refusing to {operation} from a database that failed integrity or schema checks."
        )

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    reserved_destination = False
    try:
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        source_connection = _connect_read_only(source)
        target_connection = sqlite3.connect(str(temporary), timeout=5.0)
        try:
            source_connection.backup(target_connection, pages=256, sleep=0.01)
        finally:
            target_connection.close()
            source_connection.close()

        copied_report = inspect_database(temporary)
        if not copied_report["ok"]:
            raise RuntimeError(f"The generated {operation} copy did not pass verification.")
        if copied_report["row_counts"] != source_report["row_counts"]:
            raise RuntimeError(f"{operation.capitalize()} verification found a row-count mismatch.")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        if not overwrite:
            descriptor = os.open(
                destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
            )
            os.close(descriptor)
            reserved_destination = True
        os.replace(temporary, destination)
        reserved_destination = False
        return {
            "ok": True,
            "source": str(source),
            "destination": str(destination),
            "bytes": destination.stat().st_size,
            "sha256": _sha256_file(destination),
            "schema_version": copied_report["schema_version"],
            "row_counts": copied_report["row_counts"],
            "integrity_check": copied_report["integrity_check"],
            "foreign_keys_ok": copied_report["foreign_keys_ok"],
        }
    except Exception:
        temporary.unlink(missing_ok=True)
        if reserved_destination:
            destination.unlink(missing_ok=True)
        raise


def create_backup(
    database_path: str | Path,
    destination_path: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create and verify an online SQLite backup before publishing it."""
    source = _existing_database(database_path)
    result = _publish_verified_database(
        source, destination_path, overwrite=overwrite, operation="back up"
    )
    result["backup"] = result.pop("destination")
    return result


def restore_backup(
    backup_path: str | Path,
    destination_path: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Restore a verified backup to a separate database path.

    The source backup is opened read-only and is never modified. The destination
    is published only after integrity, schema, foreign-key, and row-count checks.
    """
    source = _existing_database(backup_path)
    result = _publish_verified_database(
        source, destination_path, overwrite=overwrite, operation="restore"
    )
    result["restored_to"] = result.pop("destination")
    return result


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run local OPUS SQLite diagnostics, backup, and recovery verification."
    )
    parser.add_argument(
        "--db",
        default=os.environ.get("OPUS_DB_PATH", "data/opus.sqlite3"),
        help="SQLite database path (default: OPUS_DB_PATH or data/opus.sqlite3).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Run read-only database integrity checks.")
    backup_parser = commands.add_parser("backup", help="Create a verified SQLite backup.")
    backup_parser.add_argument("destination", help="Backup destination path.")
    backup_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing destination after successful verification.",
    )
    restore_parser = commands.add_parser(
        "restore", help="Restore a verified backup to a separate database path."
    )
    restore_parser.add_argument("destination", help="Restore destination database path.")
    restore_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing destination after successful verification.",
    )
    return parser


def main(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Command-line entry point with injectable text streams for callers/tests."""
    args = _build_parser().parse_args(argv)
    output_stream = stdout if stdout is not None else sys.stdout
    error_stream = stderr if stderr is not None else sys.stderr
    try:
        if args.command == "check":
            result = inspect_database(args.db)
        elif args.command == "backup":
            result = create_backup(args.db, args.destination, overwrite=args.overwrite)
        else:
            result = restore_backup(args.db, args.destination, overwrite=args.overwrite)
        print(json.dumps(result, indent=2, sort_keys=True), file=output_stream)
        return 0 if result["ok"] else 2
    except (OSError, sqlite3.DatabaseError, RuntimeError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, indent=2), file=error_stream)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
