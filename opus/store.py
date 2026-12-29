"""SQLite persistence layer with transactional dispatch and append-only audit."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .errors import ConflictError, NotFoundError, ValidationError
from .pagination import decode_audit_cursor, decode_cursor, encode_audit_cursor, encode_cursor
from .validation import (
    DISPATCH_STATUSES, DISPATCH_TRANSITIONS, INCIDENT_SEVERITIES, INCIDENT_STATUSES,
    INCIDENT_TRANSITIONS, UNIT_STATUSES, UNIT_TYPES, choice_value, record_id, text_value,
)

SCHEMA_VERSION = 4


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
                CREATE INDEX IF NOT EXISTS idx_incidents_severity_created ON incidents(severity, created_at DESC, id DESC);
                CREATE INDEX IF NOT EXISTS idx_dispatches_incident_created ON dispatches(incident_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_dispatches_created ON dispatches(created_at DESC, id DESC);
                CREATE INDEX IF NOT EXISTS idx_dispatches_status_created ON dispatches(status, created_at DESC, id DESC);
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

    def list_incidents_page(
        self,
        *,
        status: object | None = None,
        severity: object | None = None,
        limit: object = 25,
        cursor: object | None = None,
    ) -> dict[str, Any]:
        """Return a stable keyset-paginated incident page with safe filters."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValidationError("limit must be an integer between 1 and 100.")
        status_filter = (
            None if status is None or status == ""
            else choice_value(status, "status", INCIDENT_STATUSES)
        )
        severity_filter = (
            None if severity is None or severity == ""
            else choice_value(severity, "severity", INCIDENT_SEVERITIES)
        )
        cursor_key = None if cursor is None or cursor == "" else decode_cursor(cursor)

        conditions: list[str] = []
        parameters: list[Any] = []
        if status_filter is not None:
            conditions.append("status = ?")
            parameters.append(status_filter)
        if severity_filter is not None:
            conditions.append("severity = ?")
            parameters.append(severity_filter)
        if cursor_key is not None:
            created_at, identifier = cursor_key
            conditions.append("(created_at < ? OR (created_at = ? AND id < ?))")
            parameters.extend((created_at, created_at, identifier))

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        query = (
            "SELECT * FROM incidents"
            + where_clause
            + " ORDER BY created_at DESC, id DESC LIMIT ?"
        )
        parameters.append(limit + 1)
        with self._connection() as connection:
            rows = connection.execute(query, tuple(parameters)).fetchall()

        has_more = len(rows) > limit
        items = [dict(row) for row in rows[:limit]]
        next_cursor = (
            encode_cursor(items[-1]["created_at"], items[-1]["id"])
            if has_more and items else None
        )
        return {
            "items": items,
            "page": {
                "limit": limit,
                "has_more": has_more,
                "next_cursor": next_cursor,
            },
        }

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

    def list_dispatches_page(
        self,
        *,
        status: object | None = None,
        limit: object = 25,
        cursor: object | None = None,
    ) -> dict[str, Any]:
        """Return a stable keyset-paginated dispatch page with an optional status filter."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValidationError("limit must be an integer between 1 and 100.")
        status_filter = (
            None if status is None or status == ""
            else choice_value(status, "status", DISPATCH_STATUSES)
        )
        cursor_key = None if cursor is None or cursor == "" else decode_cursor(cursor)

        # Keep every SQL shape static; filters are validated and all values are bound.
        queries = {
            (False, False): (
                "SELECT d.*, i.kind AS incident_kind, u.name AS unit_name "
                "FROM dispatches d JOIN incidents i ON i.id = d.incident_id "
                "JOIN units u ON u.id = d.unit_id "
                "ORDER BY d.created_at DESC, d.id DESC LIMIT ?"
            ),
            (True, False): (
                "SELECT d.*, i.kind AS incident_kind, u.name AS unit_name "
                "FROM dispatches d JOIN incidents i ON i.id = d.incident_id "
                "JOIN units u ON u.id = d.unit_id "
                "WHERE d.status = ? ORDER BY d.created_at DESC, d.id DESC LIMIT ?"
            ),
            (False, True): (
                "SELECT d.*, i.kind AS incident_kind, u.name AS unit_name "
                "FROM dispatches d JOIN incidents i ON i.id = d.incident_id "
                "JOIN units u ON u.id = d.unit_id "
                "WHERE (d.created_at < ? OR (d.created_at = ? AND d.id < ?)) "
                "ORDER BY d.created_at DESC, d.id DESC LIMIT ?"
            ),
            (True, True): (
                "SELECT d.*, i.kind AS incident_kind, u.name AS unit_name "
                "FROM dispatches d JOIN incidents i ON i.id = d.incident_id "
                "JOIN units u ON u.id = d.unit_id "
                "WHERE d.status = ? AND (d.created_at < ? OR (d.created_at = ? AND d.id < ?)) "
                "ORDER BY d.created_at DESC, d.id DESC LIMIT ?"
            ),
        }
        parameters: list[Any] = []
        if status_filter is not None:
            parameters.append(status_filter)
        if cursor_key is not None:
            created_at, identifier = cursor_key
            parameters.extend((created_at, created_at, identifier))
        parameters.append(limit + 1)

        with self._connection() as connection:
            rows = connection.execute(
                queries[(status_filter is not None, cursor_key is not None)],
                tuple(parameters),
            ).fetchall()

        has_more = len(rows) > limit
        items = [dict(row) for row in rows[:limit]]
        next_cursor = (
            encode_cursor(items[-1]["created_at"], items[-1]["id"])
            if has_more and items else None
        )
        return {
            "items": items,
            "page": {
                "limit": limit,
                "has_more": has_more,
                "next_cursor": next_cursor,
            },
        }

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

    @staticmethod
    def _audit_event_dict(row: sqlite3.Row) -> dict[str, Any]:
        event = dict(row)
        event["metadata"] = json.loads(event.pop("metadata_json"))
        return event

    def list_audit_events_page(
        self,
        *,
        limit: object = 25,
        cursor: object | None = None,
        entity_type: object | None = None,
        entity_id: object | None = None,
    ) -> dict[str, Any]:
        """Return an audit event page, optionally filtered to one record."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValidationError("limit must be an integer between 1 and 100.")
        allowed_entity_types = {"incident", "unit", "dispatch"}
        type_filter = (
            None if entity_type is None or entity_type == ""
            else choice_value(entity_type, "entity_type", allowed_entity_types)
        )
        id_filter = (
            None if entity_id is None or entity_id == ""
            else record_id(entity_id)
        )
        if id_filter is not None and type_filter is None:
            raise ValidationError("entity_type is required when entity_id is supplied.")
        cursor_id = None if cursor is None or cursor == "" else decode_audit_cursor(cursor)

        conditions: list[str] = []
        parameters: list[Any] = []
        if type_filter is not None:
            conditions.append("entity_type = ?")
            parameters.append(type_filter)
        if id_filter is not None:
            conditions.append("entity_id = ?")
            parameters.append(id_filter)
        if cursor_id is not None:
            conditions.append("id < ?")
            parameters.append(cursor_id)

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        query = "SELECT * FROM audit_events" + where_clause + " ORDER BY id DESC LIMIT ?"
        parameters.append(limit + 1)
        with self._connection() as connection:
            rows = connection.execute(query, tuple(parameters)).fetchall()

        has_more = len(rows) > limit
        events = [self._audit_event_dict(row) for row in rows[:limit]]
        next_cursor = encode_audit_cursor(events[-1]["id"]) if has_more and events else None
        return {
            "items": events,
            "page": {"limit": limit, "has_more": has_more, "next_cursor": next_cursor},
        }

    def list_incident_audit_events(
        self,
        identifier: object,
        *,
        limit: object = 25,
        cursor: object | None = None,
    ) -> dict[str, Any]:
        """Return audit history for one existing incident."""
        normalized = record_id(identifier)
        self.get_incident(normalized)
        return self.list_audit_events_page(
            limit=limit,
            cursor=cursor,
            entity_type="incident",
            entity_id=normalized,
        )

    def summary(self) -> dict[str, dict[str, int]]:
        with self._connection() as connection:
            incident_rows = connection.execute(
                "SELECT status, COUNT(*) AS total FROM incidents GROUP BY status"
            ).fetchall()
            unit_rows = connection.execute("SELECT status, COUNT(*) AS total FROM units GROUP BY status").fetchall()
            dispatch_rows = connection.execute("SELECT status, COUNT(*) AS total FROM dispatches GROUP BY status").fetchall()
        incident_counts = {status: 0 for status in INCIDENT_STATUSES}
        unit_counts = {status: 0 for status in UNIT_STATUSES}
        dispatch_counts = {status: 0 for status in DISPATCH_STATUSES}
        incident_counts.update({row["status"]: row["total"] for row in incident_rows})
        unit_counts.update({row["status"]: row["total"] for row in unit_rows})
        dispatch_counts.update({row["status"]: row["total"] for row in dispatch_rows})
        return {
            "incidents": incident_counts,
            "units": unit_counts,
            "dispatches": dispatch_counts,
        }
