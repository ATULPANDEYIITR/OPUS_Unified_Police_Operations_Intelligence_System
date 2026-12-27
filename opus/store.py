"""SQLite persistence layer with transactional dispatch and append-only audit."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .errors import ConflictError, NotFoundError, ValidationError
from .validation import (
    DISPATCH_STATUSES, DISPATCH_TRANSITIONS, INCIDENT_SEVERITIES, INCIDENT_STATUSES,
    INCIDENT_TRANSITIONS, UNIT_STATUSES, UNIT_TYPES, choice_value, record_id, text_value,
)

SCHEMA_VERSION = 2


def utc_now() -> str:
    """Return a sortable UTC timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class OPUSStore:
    """Store incidents and operational units in a local SQLite database."""

    def __init__(self, database_path: str | Path):
        raw_path = str(database_path)
        if raw_path == ":memory:":
            raise ValueError("OPUS requires a filesystem database path; in-memory SQLite is not supported.")
        self.database_path = str(Path(raw_path).expanduser().resolve())
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connection(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            if immediate:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
            if connection.in_transaction:
                connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the schema or reject a database from a newer application."""
        with self._connection() as connection:
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {version} is newer than supported version {SCHEMA_VERSION}."
                )
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK(length(kind) BETWEEN 1 AND 80),
                    severity TEXT NOT NULL CHECK(severity IN ('low', 'medium', 'high', 'critical')),
                    description TEXT NOT NULL CHECK(length(description) BETWEEN 1 AND 2000),
                    location TEXT NOT NULL CHECK(length(location) BETWEEN 1 AND 200),
                    status TEXT NOT NULL CHECK(status IN ('reported', 'acknowledged', 'dispatched', 'resolved', 'closed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS units (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK(length(name) BETWEEN 1 AND 80),
                    unit_type TEXT NOT NULL CHECK(unit_type IN ('patrol', 'traffic', 'investigation', 'command', 'support')),
                    status TEXT NOT NULL CHECK(status IN ('available', 'assigned', 'out_of_service')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dispatches (
                    id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL REFERENCES incidents(id),
                    unit_id TEXT NOT NULL REFERENCES units(id),
                    status TEXT NOT NULL CHECK(status IN ('assigned', 'en_route', 'on_scene', 'completed', 'cancelled')),
                    notes TEXT NOT NULL DEFAULT '' CHECK(length(notes) <= 500),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_incidents_status_created ON incidents(status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_dispatches_incident_created ON dispatches(incident_id, created_at DESC);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_dispatches_one_active_per_unit ON dispatches(unit_id)
                    WHERE status IN ('assigned', 'en_route', 'on_scene');
                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
                CREATE TRIGGER IF NOT EXISTS audit_events_no_update
                BEFORE UPDATE ON audit_events BEGIN
                    SELECT RAISE(ABORT, 'audit events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
                BEFORE DELETE ON audit_events BEGIN
                    SELECT RAISE(ABORT, 'audit events are append-only');
                END;
                """
            )
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @staticmethod
    def _audit(connection: sqlite3.Connection, action: str, entity_type: str,
               entity_id: str, metadata: dict[str, Any]) -> None:
        connection.execute(
            """INSERT INTO audit_events
               (actor, action, entity_type, entity_id, metadata_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("local-operator", action, entity_type, entity_id,
             json.dumps(metadata, sort_keys=True, separators=(",", ":")), utc_now()),
        )

    def create_incident(self, *, kind: object, severity: object,
                        description: object, location: object) -> dict[str, Any]:
        values = (
            text_value(kind, "kind", maximum=80),
            choice_value(severity, "severity", INCIDENT_SEVERITIES),
            text_value(description, "description", maximum=2000, allow_line_breaks=True),
            text_value(location, "location", maximum=200),
        )
        identifier, timestamp = str(uuid.uuid4()), utc_now()
        with self._connection(immediate=True) as connection:
            connection.execute(
                """INSERT INTO incidents
                   (id, kind, severity, description, location, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'reported', ?, ?)""",
                (identifier, *values, timestamp, timestamp),
            )
            self._audit(connection, "incident.created", "incident", identifier, {"severity": values[1]})
        return self.get_incident(identifier)

    def get_incident(self, identifier: object) -> dict[str, Any]:
        normalized = record_id(identifier)
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM incidents WHERE id = ?", (normalized,)).fetchone()
        if row is None:
            raise NotFoundError("Incident was not found.")
        return dict(row)

    def list_incidents(self, status: object | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM incidents ORDER BY created_at DESC, id DESC LIMIT 500"
        params: tuple[Any, ...] = ()
        if status is not None and status != "":
            query = "SELECT * FROM incidents WHERE status = ? ORDER BY created_at DESC, id DESC LIMIT 500"
            params = (choice_value(status, "status", INCIDENT_STATUSES),)
        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def update_incident_status(self, identifier: object, status: object) -> dict[str, Any]:
        normalized, new_status = record_id(identifier), choice_value(status, "status", INCIDENT_STATUSES)
        timestamp = utc_now()
        with self._connection(immediate=True) as connection:
            row = connection.execute("SELECT status FROM incidents WHERE id = ?", (normalized,)).fetchone()
            if row is None:
                raise NotFoundError("Incident was not found.")
            old_status = row["status"]
            if new_status not in INCIDENT_TRANSITIONS[old_status]:
                raise ConflictError(f"Incident cannot move from {old_status} to {new_status}.")
            if new_status in {"resolved", "closed"}:
                active_dispatch = connection.execute(
                    """SELECT 1 FROM dispatches
                       WHERE incident_id = ? AND status IN ('assigned', 'en_route', 'on_scene')
                       LIMIT 1""",
                    (normalized,),
                ).fetchone()
                if active_dispatch is not None:
                    raise ConflictError(
                        "Active dispatches must be completed or cancelled before resolving an incident."
                    )
            connection.execute("UPDATE incidents SET status = ?, updated_at = ? WHERE id = ?",
                               (new_status, timestamp, normalized))
            self._audit(connection, "incident.status_changed", "incident", normalized,
                        {"from": old_status, "to": new_status})
        return self.get_incident(normalized)

    def create_unit(self, *, name: object, unit_type: object) -> dict[str, Any]:
        unit_name = text_value(name, "name", maximum=80)
        normalized_type = choice_value(unit_type, "unit_type", UNIT_TYPES)
        identifier, timestamp = str(uuid.uuid4()), utc_now()
        try:
            with self._connection(immediate=True) as connection:
                connection.execute(
                    """INSERT INTO units (id, name, unit_type, status, created_at, updated_at)
                       VALUES (?, ?, ?, 'available', ?, ?)""",
                    (identifier, unit_name, normalized_type, timestamp, timestamp),
                )
                self._audit(connection, "unit.created", "unit", identifier, {"unit_type": normalized_type})
        except sqlite3.IntegrityError as exc:
            raise ConflictError("A unit with that name already exists.") from exc
        return self.get_unit(identifier)

    def get_unit(self, identifier: object) -> dict[str, Any]:
        normalized = record_id(identifier)
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM units WHERE id = ?", (normalized,)).fetchone()
        if row is None:
            raise NotFoundError("Unit was not found.")
        return dict(row)

    def list_units(self, status: object | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM units ORDER BY name COLLATE NOCASE LIMIT 500"
        params: tuple[Any, ...] = ()
        if status is not None and status != "":
            query = "SELECT * FROM units WHERE status = ? ORDER BY name COLLATE NOCASE LIMIT 500"
            params = (choice_value(status, "status", UNIT_STATUSES),)
        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def set_unit_status(self, identifier: object, status: object) -> dict[str, Any]:
        normalized = record_id(identifier)
        new_status = choice_value(status, "status", {"available", "out_of_service"})
        timestamp = utc_now()
        with self._connection(immediate=True) as connection:
            row = connection.execute("SELECT status FROM units WHERE id = ?", (normalized,)).fetchone()
            if row is None:
                raise NotFoundError("Unit was not found.")
            old_status = row["status"]
            if old_status == "assigned":
                raise ConflictError("An assigned unit cannot be changed until its dispatch is completed or cancelled.")
            connection.execute("UPDATE units SET status = ?, updated_at = ? WHERE id = ?",
                               (new_status, timestamp, normalized))
            self._audit(connection, "unit.status_changed", "unit", normalized,
                        {"from": old_status, "to": new_status})
        return self.get_unit(normalized)

    def create_dispatch(self, *, incident_id: object, unit_id: object,
                        notes: object = "") -> dict[str, Any]:
        incident_key, unit_key = record_id(incident_id), record_id(unit_id)
        dispatch_notes = "" if notes is None else text_value(notes, "notes", maximum=500, minimum=0)
        identifier, timestamp = str(uuid.uuid4()), utc_now()
        with self._connection(immediate=True) as connection:
            incident = connection.execute("SELECT status FROM incidents WHERE id = ?", (incident_key,)).fetchone()
            if incident is None:
                raise NotFoundError("Incident was not found.")
            if incident["status"] not in {"acknowledged", "dispatched"}:
                raise ConflictError("An incident must be acknowledged before a unit can be assigned.")
            unit = connection.execute("SELECT status FROM units WHERE id = ?", (unit_key,)).fetchone()
            if unit is None:
                raise NotFoundError("Unit was not found.")
            if unit["status"] != "available":
                raise ConflictError("Only available units can be assigned.")
            try:
                connection.execute(
                    """INSERT INTO dispatches
                       (id, incident_id, unit_id, status, notes, created_at, updated_at)
                       VALUES (?, ?, ?, 'assigned', ?, ?, ?)""",
                    (identifier, incident_key, unit_key, dispatch_notes, timestamp, timestamp),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError("The selected unit already has an active dispatch.") from exc
            connection.execute("UPDATE units SET status = 'assigned', updated_at = ? WHERE id = ?",
                               (timestamp, unit_key))
            if incident["status"] == "acknowledged":
                connection.execute("UPDATE incidents SET status = 'dispatched', updated_at = ? WHERE id = ?",
                                   (timestamp, incident_key))
            self._audit(connection, "dispatch.created", "dispatch", identifier,
                        {"incident_id": incident_key, "unit_id": unit_key})
        return self.get_dispatch(identifier)

    def get_dispatch(self, identifier: object) -> dict[str, Any]:
        normalized = record_id(identifier)
        with self._connection() as connection:
            row = connection.execute(
                """SELECT d.*, i.kind AS incident_kind, u.name AS unit_name
                   FROM dispatches d JOIN incidents i ON i.id = d.incident_id
                   JOIN units u ON u.id = d.unit_id WHERE d.id = ?""", (normalized,)
            ).fetchone()
        if row is None:
            raise NotFoundError("Dispatch was not found.")
        return dict(row)

    def list_dispatches(self) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT d.*, i.kind AS incident_kind, u.name AS unit_name
                   FROM dispatches d JOIN incidents i ON i.id = d.incident_id
                   JOIN units u ON u.id = d.unit_id
                   ORDER BY d.created_at DESC, d.id DESC LIMIT 500"""
            ).fetchall()
        return [dict(row) for row in rows]

    def update_dispatch_status(self, identifier: object, status: object) -> dict[str, Any]:
        normalized, new_status = record_id(identifier), choice_value(status, "status", DISPATCH_STATUSES)
        timestamp = utc_now()
        with self._connection(immediate=True) as connection:
            row = connection.execute(
                "SELECT status, unit_id FROM dispatches WHERE id = ?", (normalized,)
            ).fetchone()
            if row is None:
                raise NotFoundError("Dispatch was not found.")
            old_status = row["status"]
            if new_status not in DISPATCH_TRANSITIONS[old_status]:
                raise ConflictError(f"Dispatch cannot move from {old_status} to {new_status}.")
            connection.execute("UPDATE dispatches SET status = ?, updated_at = ? WHERE id = ?",
                               (new_status, timestamp, normalized))
            if new_status in {"completed", "cancelled"}:
                connection.execute("UPDATE units SET status = 'available', updated_at = ? WHERE id = ?",
                                   (timestamp, row["unit_id"]))
            self._audit(connection, "dispatch.status_changed", "dispatch", normalized,
                        {"from": old_status, "to": new_status})
        return self.get_dispatch(normalized)

    def list_audit_events(self, limit: object = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValidationError("limit must be an integer between 1 and 500.")
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            event["metadata"] = json.loads(event.pop("metadata_json"))
            events.append(event)
        return events

    def summary(self) -> dict[str, dict[str, int]]:
        with self._connection() as connection:
            incident_rows = connection.execute(
                "SELECT status, COUNT(*) AS total FROM incidents GROUP BY status"
            ).fetchall()
            unit_rows = connection.execute("SELECT status, COUNT(*) AS total FROM units GROUP BY status").fetchall()
        incident_counts = {status: 0 for status in INCIDENT_STATUSES}
        unit_counts = {status: 0 for status in UNIT_STATUSES}
        incident_counts.update({row["status"]: row["total"] for row in incident_rows})
        unit_counts.update({row["status"]: row["total"] for row in unit_rows})
        return {"incidents": incident_counts, "units": unit_counts}


    def analytics(self, days: object = 30) -> dict[str, Any]:
        """Return bounded aggregate metrics without exposing record-level details."""
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 90:
            raise ValidationError("days must be an integer between 1 and 90.")

        now = datetime.now(timezone.utc).replace(microsecond=0)
        first_day = now.date() - timedelta(days=days - 1)
        start = datetime.combine(first_day, datetime.min.time(), tzinfo=timezone.utc)
        start_text = start.isoformat(timespec="seconds").replace("+00:00", "Z")
        day_keys = [(first_day + timedelta(days=offset)).isoformat() for offset in range(days)]

        with self._connection() as connection:
            incident_status_rows = connection.execute(
                "SELECT status, COUNT(*) AS total FROM incidents WHERE created_at >= ? GROUP BY status",
                (start_text,),
            ).fetchall()
            severity_rows = connection.execute(
                "SELECT severity, COUNT(*) AS total FROM incidents WHERE created_at >= ? GROUP BY severity",
                (start_text,),
            ).fetchall()
            daily_rows = connection.execute(
                "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS total "
                "FROM incidents WHERE created_at >= ? GROUP BY substr(created_at, 1, 10)",
                (start_text,),
            ).fetchall()
            dispatch_rows = connection.execute(
                "SELECT status, COUNT(*) AS total FROM dispatches WHERE created_at >= ? GROUP BY status",
                (start_text,),
            ).fetchall()
            unit_rows = connection.execute(
                "SELECT status, COUNT(*) AS total FROM units GROUP BY status"
            ).fetchall()

        incident_by_status = {status: 0 for status in sorted(INCIDENT_STATUSES)}
        incident_by_status.update({row["status"]: row["total"] for row in incident_status_rows})
        incident_by_severity = {severity: 0 for severity in sorted(INCIDENT_SEVERITIES)}
        incident_by_severity.update({row["severity"]: row["total"] for row in severity_rows})
        daily_counts = {day: 0 for day in day_keys}
        daily_counts.update({row["day"]: row["total"] for row in daily_rows})

        dispatch_by_status = {status: 0 for status in sorted(DISPATCH_STATUSES)}
        dispatch_by_status.update({row["status"]: row["total"] for row in dispatch_rows})
        active_dispatches = sum(
            dispatch_by_status[status] for status in ("assigned", "en_route", "on_scene")
        )
        dispatch_total = sum(dispatch_by_status.values())
        completed = dispatch_by_status["completed"]
        units_by_status = {status: 0 for status in sorted(UNIT_STATUSES)}
        units_by_status.update({row["status"]: row["total"] for row in unit_rows})
        unit_total = sum(units_by_status.values())

        return {
            "period": {"days": days, "from": day_keys[0], "through": day_keys[-1]},
            "incidents": {
                "total": sum(incident_by_status.values()),
                "by_severity": incident_by_severity,
                "by_status": incident_by_status,
                "daily": [{"date": day, "count": daily_counts[day]} for day in day_keys],
            },
            "dispatches": {
                "total": dispatch_total,
                "by_status": dispatch_by_status,
                "active": active_dispatches,
                "completed": completed,
                "cancelled": dispatch_by_status["cancelled"],
                "completion_rate_percent": round(completed / dispatch_total * 100, 1)
                if dispatch_total else 0.0,
            },
            "units": {
                "total": unit_total,
                "by_status": units_by_status,
                "utilization_percent": round(units_by_status["assigned"] / unit_total * 100, 1)
                if unit_total else 0.0,
            },
        }
