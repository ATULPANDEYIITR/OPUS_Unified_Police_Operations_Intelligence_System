"""Domain and persistence tests for the OPUS store."""

from __future__ import annotations

import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from opus.errors import ConflictError, NotFoundError, ValidationError
from opus.store import OPUSStore


class OPUSStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = OPUSStore(Path(self.temp_dir.name) / "opus.sqlite3")
        self.store.initialize()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def create_incident(self, **overrides):
        values = {"kind":"Traffic collision","severity":"medium",
                  "description":"Synthetic multi-vehicle collision report.","location":"DEMO-SECTOR-04"}
        values.update(overrides)
        return self.store.create_incident(**values)

    def create_unit(self, **overrides):
        values = {"name":"PATROL-01","unit_type":"patrol"}
        values.update(overrides)
        return self.store.create_unit(**values)

    def test_create_records_and_summary(self):
        incident, unit = self.create_incident(), self.create_unit()
        self.assertEqual(self.store.get_incident(incident["id"])["status"], "reported")
        self.assertEqual(self.store.get_unit(unit["id"])["status"], "available")
        summary = self.store.summary()
        self.assertEqual(summary["incidents"]["reported"], 1)
        self.assertEqual(summary["units"]["available"], 1)
        self.assertEqual(summary["dispatches"]["assigned"], 0)
        self.assertEqual(summary["dispatches"]["completed"], 0)

    def test_input_validation_rejects_invalid_values(self):
        with self.assertRaises(ValidationError): self.create_incident(severity="urgent")
        with self.assertRaises(ValidationError): self.create_incident(kind="   ")
        with self.assertRaises(ValidationError): self.create_unit(unit_type="surveillance")
        with self.assertRaises(ValidationError): self.create_unit(name="UNIT-01\u0085BAD")
        self.create_incident(description="First line\nSecond line")

    def test_incident_workflow_requires_valid_transition(self):
        incident = self.create_incident()
        with self.assertRaises(ConflictError): self.store.update_incident_status(incident["id"], "resolved")
        acknowledged = self.store.update_incident_status(incident["id"], "acknowledged")
        self.assertEqual(acknowledged["status"], "acknowledged")
        with self.assertRaises(ConflictError): self.store.update_incident_status(incident["id"], "reported")

    def test_summary_counts_every_dispatch_lifecycle_state(self):
        first = self.create_dispatch(1)
        second = self.create_dispatch(2)
        third = self.create_dispatch(3)
        self.store.update_dispatch_status(first["id"], "en_route")
        self.store.update_dispatch_status(second["id"], "en_route")
        self.store.update_dispatch_status(second["id"], "on_scene")
        self.store.update_dispatch_status(second["id"], "completed")
        self.store.update_dispatch_status(third["id"], "cancelled")

        summary = self.store.summary()
        self.assertEqual(summary["dispatches"], {
            "assigned": 0, "en_route": 1, "on_scene": 0, "completed": 1, "cancelled": 1,
        })

    def test_dispatch_lifecycle_releases_unit(self):
        incident, unit = self.create_incident(), self.create_unit()
        with self.assertRaises(ConflictError): self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
        self.store.update_incident_status(incident["id"], "acknowledged")
        dispatch = self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
        self.assertEqual(dispatch["status"], "assigned")
        self.assertEqual(self.store.get_unit(unit["id"])["status"], "assigned")
        with self.assertRaises(ConflictError): self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
        for status in ("en_route", "on_scene", "completed"):
            dispatch = self.store.update_dispatch_status(dispatch["id"], status)
        self.assertEqual(dispatch["status"], "completed")
        self.assertEqual(self.store.get_unit(unit["id"])["status"], "available")

    def test_cancelled_dispatch_releases_unit(self):
        incident = self.create_incident()
        self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit()
        dispatch = self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
        self.store.update_dispatch_status(dispatch["id"], "cancelled")
        self.assertEqual(self.store.get_unit(unit["id"])["status"], "available")

    def test_duplicate_unit_identifier_is_case_insensitive(self):
        self.create_unit(name="PATROL-01")
        with self.assertRaises(ConflictError): self.create_unit(name="patrol-01")

    def test_in_memory_database_is_rejected_explicitly(self):
        with self.assertRaises(ValueError): OPUSStore(":memory:")

    def test_schema_v1_is_migrated_with_active_unit_unique_index(self):
        with sqlite3.connect(self.store.database_path) as connection:
            connection.execute("DROP INDEX idx_dispatches_one_active_per_unit")
            connection.execute("PRAGMA user_version = 1")

        self.store.initialize()

        with sqlite3.connect(self.store.database_path) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            dispatch_indexes = connection.execute("PRAGMA index_list(dispatches)").fetchall()
            incident_indexes = connection.execute("PRAGMA index_list(incidents)").fetchall()
        active_index = next(index for index in dispatch_indexes if index[1] == "idx_dispatches_one_active_per_unit")
        self.assertEqual(version, 4)
        self.assertEqual(active_index[2], 1, "active-unit index must be unique")
        self.assertEqual(active_index[4], 1, "active-unit index must be partial")
        self.assertIn("idx_incidents_severity_created", [index[1] for index in incident_indexes])

    def test_database_index_blocks_a_unit_from_two_active_dispatches(self):
        first_incident = self.create_incident(kind="First event")
        second_incident = self.create_incident(kind="Second event")
        for incident in (first_incident, second_incident):
            self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit()
        first_dispatch = self.store.create_dispatch(
            incident_id=first_incident["id"], unit_id=unit["id"]
        )

        # Simulate stale/corrupt unit availability to prove the database index
        # independently protects the one-active-assignment invariant.
        with sqlite3.connect(self.store.database_path) as connection:
            connection.execute("UPDATE units SET status = 'available' WHERE id = ?", (unit["id"],))

        with self.assertRaises(ConflictError):
            self.store.create_dispatch(incident_id=second_incident["id"], unit_id=unit["id"])

        with sqlite3.connect(self.store.database_path) as connection:
            active_count = connection.execute(
                "SELECT COUNT(*) FROM dispatches WHERE unit_id = ? AND status IN ('assigned', 'en_route', 'on_scene')",
                (unit["id"],),
            ).fetchone()[0]
        self.assertEqual(active_count, 1)
        self.assertEqual(self.store.get_dispatch(first_dispatch["id"])["status"], "assigned")

    def test_out_of_service_unit_cannot_be_dispatched(self):
        incident = self.create_incident()
        self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit()
        self.store.set_unit_status(unit["id"], "out_of_service")
        with self.assertRaises(ConflictError): self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])

    def test_assigned_unit_cannot_be_taken_out_of_service(self):
        incident = self.create_incident()
        self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit()
        self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
        with self.assertRaises(ConflictError): self.store.set_unit_status(unit["id"], "out_of_service")

    def test_sql_like_input_is_stored_as_data(self):
        payload = "DEMO'; DROP TABLE units; --"
        incident = self.create_incident(location=payload)
        self.assertEqual(self.store.get_incident(incident["id"])["location"], payload)
        self.assertEqual(len(self.store.list_units()), 0)

    def test_audit_is_append_only(self):
        incident = self.create_incident()
        self.assertEqual(self.store.list_audit_events()[0]["action"], "incident.created")
        with sqlite3.connect(self.store.database_path) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE audit_events SET action = 'changed' WHERE entity_id = ?", (incident["id"],))

    def test_unknown_record_is_not_found(self):
        with self.assertRaises(NotFoundError):
            self.store.get_incident("00000000-0000-4000-8000-000000000000")
        with self.assertRaises(ValidationError): self.store.get_incident("not-a-uuid")

    def test_incident_cannot_be_resolved_while_dispatch_is_active(self):
        incident = self.create_incident()
        self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit()
        dispatch = self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
        with self.assertRaises(ConflictError):
            self.store.update_incident_status(incident["id"], "resolved")
        self.store.update_dispatch_status(dispatch["id"], "cancelled")
        resolved = self.store.update_incident_status(incident["id"], "resolved")
        self.assertEqual(resolved["status"], "resolved")

    def test_incident_waits_for_all_active_dispatches_before_resolution(self):
        incident = self.create_incident()
        self.store.update_incident_status(incident["id"], "acknowledged")
        first_unit = self.create_unit(name="PATROL-01")
        second_unit = self.create_unit(name="PATROL-02")
        first = self.store.create_dispatch(incident_id=incident["id"], unit_id=first_unit["id"])
        second = self.store.create_dispatch(incident_id=incident["id"], unit_id=second_unit["id"])

        for status in ("en_route", "on_scene", "completed"):
            self.store.update_dispatch_status(first["id"], status)
        with self.assertRaises(ConflictError):
            self.store.update_incident_status(incident["id"], "resolved")

        self.store.update_dispatch_status(second["id"], "cancelled")
        self.assertEqual(self.store.update_incident_status(incident["id"], "resolved")["status"], "resolved")

    def test_dispatch_assignment_and_resolution_race_preserves_consistency(self):
        incident = self.create_incident()
        self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit()
        barrier = threading.Barrier(2)
        outcomes = []
        unexpected_errors = []

        def assign():
            barrier.wait()
            try:
                self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])
                outcomes.append("assigned")
            except ConflictError:
                outcomes.append("assignment_blocked")
            except Exception as exc:
                unexpected_errors.append(repr(exc))

        def resolve():
            barrier.wait()
            try:
                self.store.update_incident_status(incident["id"], "resolved")
                outcomes.append("resolved")
            except ConflictError:
                outcomes.append("resolution_blocked")
            except Exception as exc:
                unexpected_errors.append(repr(exc))

        threads = [threading.Thread(target=assign), threading.Thread(target=resolve)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        self.assertFalse(any(thread.is_alive() for thread in threads), "race test threads did not finish")
        self.assertEqual(unexpected_errors, [])
        if self.store.get_incident(incident["id"])["status"] == "dispatched":
            self.assertCountEqual(outcomes, ["assigned", "resolution_blocked"])
        else:
            self.assertCountEqual(outcomes, ["assignment_blocked", "resolved"])

        active = [
            dispatch for dispatch in self.store.list_dispatches()
            if dispatch["incident_id"] == incident["id"]
            and dispatch["status"] in {"assigned", "en_route", "on_scene"}
        ]
        current_incident = self.store.get_incident(incident["id"])
        current_unit = self.store.get_unit(unit["id"])
        if current_incident["status"] == "resolved":
            self.assertEqual(active, [])
            self.assertEqual(current_unit["status"], "available")
        else:
            self.assertEqual(current_incident["status"], "dispatched")
            self.assertEqual(len(active), 1)
            self.assertEqual(current_unit["status"], "assigned")

    def test_two_concurrent_assignments_cannot_double_book_a_unit(self):
        unit = self.create_unit()
        incidents = [self.create_incident(kind=f"Event {index}") for index in range(2)]
        for incident in incidents: self.store.update_incident_status(incident["id"], "acknowledged")
        outcomes, barrier = [], threading.Barrier(2)
        def assign(incident_id):
            barrier.wait()
            try:
                self.store.create_dispatch(incident_id=incident_id, unit_id=unit["id"])
                outcomes.append("assigned")
            except ConflictError:
                outcomes.append("conflict")
        threads = [threading.Thread(target=assign, args=(incident["id"],)) for incident in incidents]
        for thread in threads: thread.start()
        for thread in threads: thread.join(timeout=10)
        self.assertCountEqual(outcomes, ["assigned", "conflict"])
        self.assertEqual(self.store.get_unit(unit["id"])["status"], "assigned")


    def test_incident_cursor_pages_are_stable_and_non_overlapping(self):
        for index in range(7):
            self.create_incident(kind=f"Synthetic event {index}")

        expected = [item["id"] for item in self.store.list_incidents()]
        collected = []
        cursor = None
        while True:
            page = self.store.list_incidents_page(limit=2, cursor=cursor)
            collected.extend(item["id"] for item in page["items"])
            cursor = page["page"]["next_cursor"]
            if cursor is None:
                break

        self.assertEqual(collected, expected)
        self.assertEqual(len(collected), len(set(collected)))

    def test_incident_pages_support_status_and_severity_filters(self):
        high = self.create_incident(kind="High severity", severity="high")
        self.create_incident(kind="Low severity", severity="low")
        self.store.update_incident_status(high["id"], "acknowledged")

        page = self.store.list_incidents_page(
            status="acknowledged", severity="high", limit=10
        )

        self.assertEqual([item["id"] for item in page["items"]], [high["id"]])
        self.assertFalse(page["page"]["has_more"])

    def test_incident_page_rejects_invalid_limits_and_cursors(self):
        for invalid_limit in (0, 101, True, "25"):
            with self.subTest(limit=invalid_limit):
                with self.assertRaises(ValidationError):
                    self.store.list_incidents_page(limit=invalid_limit)
        with self.assertRaises(ValidationError):
            self.store.list_incidents_page(cursor="not-a-valid-cursor")

    def test_schema_v2_is_migrated_with_severity_index(self):
        with sqlite3.connect(self.store.database_path) as connection:
            connection.execute("DROP INDEX idx_incidents_severity_created")
            connection.execute("PRAGMA user_version = 2")

        self.store.initialize()

        with sqlite3.connect(self.store.database_path) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            indexes = connection.execute("PRAGMA index_list(incidents)").fetchall()
        self.assertEqual(version, 4)
        self.assertIn("idx_incidents_severity_created", [index[1] for index in indexes])


    def test_audit_pages_are_stable_and_non_overlapping(self):
        for index in range(7):
            self.create_incident(kind=f"Audit page event {index}")

        expected = [event["id"] for event in self.store.list_audit_events(limit=100)]
        collected = []
        cursor = None
        while True:
            page = self.store.list_audit_events_page(limit=2, cursor=cursor)
            collected.extend(event["id"] for event in page["items"])
            cursor = page["page"]["next_cursor"]
            if cursor is None:
                break

        self.assertEqual(collected, expected)
        self.assertEqual(len(collected), len(set(collected)))

    def test_audit_pages_filter_by_entity_type_and_id(self):
        incident = self.create_incident()
        self.create_unit()
        page = self.store.list_incident_audit_events(incident["id"], limit=10)
        self.assertGreaterEqual(len(page["items"]), 1)
        self.assertTrue(all(event["entity_type"] == "incident" for event in page["items"]))
        self.assertTrue(all(event["entity_id"] == incident["id"] for event in page["items"]))

    def test_incident_audit_history_requires_existing_incident(self):
        with self.assertRaises(NotFoundError):
            self.store.list_incident_audit_events("00000000-0000-4000-8000-000000000000")

    def test_audit_page_rejects_invalid_filters_and_cursors(self):
        for invalid_limit in (0, 101, True, "25"):
            with self.subTest(limit=invalid_limit):
                with self.assertRaises(ValidationError):
                    self.store.list_audit_events_page(limit=invalid_limit)
        with self.assertRaises(ValidationError):
            self.store.list_audit_events_page(cursor="invalid")
        with self.assertRaises(ValidationError):
            self.store.list_audit_events_page(
                entity_id="00000000-0000-4000-8000-000000000000"
            )


    def create_dispatch(self, index: int):
        incident = self.create_incident(kind=f"Dispatch page event {index}")
        self.store.update_incident_status(incident["id"], "acknowledged")
        unit = self.create_unit(name=f"DISPATCH-PAGE-{index:02d}")
        return self.store.create_dispatch(incident_id=incident["id"], unit_id=unit["id"])

    def test_dispatch_cursor_pages_are_stable_and_non_overlapping(self):
        for index in range(7):
            self.create_dispatch(index)

        expected = [item["id"] for item in self.store.list_dispatches()]
        collected = []
        cursor = None
        while True:
            page = self.store.list_dispatches_page(limit=2, cursor=cursor)
            collected.extend(item["id"] for item in page["items"])
            cursor = page["page"]["next_cursor"]
            if cursor is None:
                break

        self.assertEqual(collected, expected)
        self.assertEqual(len(collected), len(set(collected)))

    def test_dispatch_pages_support_status_filter_and_cursor(self):
        self.create_dispatch(1)
        self.create_dispatch(2)
        self.create_dispatch(3)
        all_dispatches = self.store.list_dispatches()
        for dispatch in all_dispatches[:2]:
            self.store.update_dispatch_status(dispatch["id"], "en_route")

        expected = [
            dispatch["id"] for dispatch in self.store.list_dispatches()
            if dispatch["status"] == "en_route"
        ]
        first_page = self.store.list_dispatches_page(status="en_route", limit=1)
        second_page = self.store.list_dispatches_page(
            status="en_route", limit=1, cursor=first_page["page"]["next_cursor"]
        )

        self.assertEqual([first_page["items"][0]["id"]], expected[:1])
        self.assertEqual([second_page["items"][0]["id"]], expected[1:])
        self.assertTrue(first_page["page"]["has_more"])
        self.assertFalse(second_page["page"]["has_more"])

    def test_dispatch_page_rejects_invalid_limits_status_and_cursor(self):
        for invalid_limit in (0, 101, True, "25"):
            with self.subTest(limit=invalid_limit), self.assertRaises(ValidationError):
                self.store.list_dispatches_page(limit=invalid_limit)
        with self.assertRaises(ValidationError):
            self.store.list_dispatches_page(status="active")
        with self.assertRaises(ValidationError):
            self.store.list_dispatches_page(cursor="not-a-valid-cursor")

    def test_dispatch_unfiltered_pagination_uses_its_created_index(self):
        with sqlite3.connect(self.store.database_path) as connection:
            plan = connection.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM dispatches "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                (26,),
            ).fetchall()
        details = [str(row[3]) for row in plan]
        self.assertTrue(
            any("idx_dispatches_created" in detail for detail in details),
            details,
        )

    def test_dispatch_status_pagination_uses_its_composite_index(self):
        with sqlite3.connect(self.store.database_path) as connection:
            plan = connection.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM dispatches "
                "WHERE status = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                ("assigned", 26),
            ).fetchall()
        details = [str(row[3]) for row in plan]
        self.assertTrue(
            any("idx_dispatches_status_created" in detail for detail in details),
            details,
        )

    def test_schema_v3_is_migrated_with_dispatch_pagination_indexes(self):
        with sqlite3.connect(self.store.database_path) as connection:
            connection.execute("DROP INDEX idx_dispatches_created")
            connection.execute("DROP INDEX idx_dispatches_status_created")
            connection.execute("PRAGMA user_version = 3")

        self.store.initialize()

        with sqlite3.connect(self.store.database_path) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            indexes = {
                row[1] for row in connection.execute("PRAGMA index_list(dispatches)").fetchall()
            }
        self.assertEqual(version, 4)
        self.assertIn("idx_dispatches_created", indexes)
        self.assertIn("idx_dispatches_status_created", indexes)

    def test_severity_filtered_pagination_uses_the_severity_index(self):
        with sqlite3.connect(self.store.database_path) as connection:
            plan = connection.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM incidents "
                "WHERE severity = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                ("high", 26),
            ).fetchall()

        details = [str(row[3]) for row in plan]
        self.assertTrue(
            any("idx_incidents_severity_created" in detail for detail in details),
            details,
        )


if __name__ == "__main__":
    unittest.main()
