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


if __name__ == "__main__":
    unittest.main()
