"""Tests for OPUS database diagnostics and verified backups."""

from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from opus.maintenance import create_backup, inspect_database, main
from opus.store import OPUSStore


class OPUSMaintenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = self.root / "opus.sqlite3"
        self.store = OPUSStore(self.database)
        self.store.initialize()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def create_records(self) -> None:
        self.store.create_incident(
            kind="Synthetic event",
            severity="medium",
            description="Generated maintenance test record.",
            location="TEST-SECTOR-01",
        )
        self.store.create_unit(name="TEST-UNIT-01", unit_type="support")

    def test_inspection_reports_schema_integrity_and_counts(self) -> None:
        self.create_records()

        report = inspect_database(self.database)

        self.assertTrue(report["ok"])
        self.assertTrue(report["integrity_ok"])
        self.assertTrue(report["foreign_keys_ok"])
        self.assertTrue(report["schema_ok"])
        self.assertTrue(report["active_unit_unique_constraint_ok"])
        self.assertEqual(report["row_counts"]["incidents"], 1)
        self.assertEqual(report["row_counts"]["units"], 1)
        self.assertEqual(report["row_counts"]["dispatches"], 0)
        self.assertEqual(report["row_counts"]["audit_events"], 2)

    def test_inspection_does_not_create_a_missing_database(self) -> None:
        missing = self.root / "missing.sqlite3"
        with self.assertRaises(FileNotFoundError):
            inspect_database(missing)
        self.assertFalse(missing.exists())

    def test_inspection_requires_a_filesystem_path(self) -> None:
        with self.assertRaises(ValueError):
            inspect_database(":memory:")

    def test_backup_is_verified_and_preserves_records(self) -> None:
        self.create_records()
        destination = self.root / "backups" / "opus-backup.sqlite3"

        result = create_backup(self.database, destination)

        self.assertTrue(result["ok"])
        self.assertTrue(destination.is_file())
        self.assertGreater(result["bytes"], 0)
        backup_report = inspect_database(destination)
        self.assertTrue(backup_report["ok"])
        self.assertEqual(
            backup_report["row_counts"],
            inspect_database(self.database)["row_counts"],
        )

    def test_backup_refuses_to_overwrite_without_explicit_flag(self) -> None:
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"existing content")

        with self.assertRaises(FileExistsError):
            create_backup(self.database, destination)

        self.assertEqual(destination.read_bytes(), b"existing content")

    def test_backup_overwrite_replaces_destination_after_verification(self) -> None:
        self.create_records()
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"not a database")

        result = create_backup(self.database, destination, overwrite=True)

        self.assertTrue(result["ok"])
        self.assertTrue(inspect_database(destination)["ok"])

    def test_backup_rejects_source_as_destination(self) -> None:
        with self.assertRaises(ValueError):
            create_backup(self.database, self.database)

    def test_backup_refuses_a_database_with_an_invalid_schema(self) -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute("DROP INDEX idx_dispatches_one_active_per_unit")

        with self.assertRaises(RuntimeError):
            create_backup(self.database, self.root / "invalid-backup.sqlite3")

    def test_cli_check_emits_machine_readable_success(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            result = main(["--db", str(self.database), "check"])

        self.assertEqual(result, 0)
        self.assertTrue(json.loads(stdout.getvalue())["ok"])

    def test_cli_returns_nonzero_for_missing_database(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            result = main(["--db", str(self.root / "absent.sqlite3"), "check"])

        self.assertEqual(result, 2)
        self.assertFalse(json.loads(stderr.getvalue())["ok"])

    def test_inspection_detects_missing_required_severity_index(self) -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute("DROP INDEX idx_incidents_severity_created")

        report = inspect_database(self.database)

        self.assertFalse(report["ok"])
        self.assertFalse(report["schema_ok"])
        self.assertIn("idx_incidents_severity_created", report["missing_indexes"])


if __name__ == "__main__":
    unittest.main()
