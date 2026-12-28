"""Opaque, validated keyset-pagination cursors for OPUS collection APIs."""

from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime

from .errors import ValidationError
from .validation import record_id

MAX_CURSOR_LENGTH = 512


def encode_cursor(created_at: str, identifier: str) -> str:
    """Encode an incident ordering key as a compact URL-safe cursor."""
    payload = {
        "created_at": created_at,
        "id": record_id(identifier),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(value: object) -> tuple[str, str]:
    """Decode and validate an incident pagination cursor."""
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_CURSOR_LENGTH:
        raise ValidationError("cursor is invalid.")
    try:
        padding = "=" * (-len(value) % 4)
        raw = base64.b64decode(value + padding, altchars=b"-_", validate=True)
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or set(payload) != {"created_at", "id"}:
            raise ValueError("Unexpected cursor fields.")
        created_at = payload["created_at"]
        if not isinstance(created_at, str) or not 20 <= len(created_at) <= 40:
            raise ValueError("Invalid cursor timestamp.")
        parsed_timestamp = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        if parsed_timestamp.tzinfo is None:
            raise ValueError("Cursor timestamp must include a timezone.")
        identifier = record_id(payload["id"])
        return created_at, identifier
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, ValidationError) as error:
        raise ValidationError("cursor is invalid.") from error


def encode_audit_cursor(identifier: int) -> str:
    """Encode a positive audit-event row ID as an opaque cursor."""
    if isinstance(identifier, bool) or not isinstance(identifier, int) or identifier < 1:
        raise ValueError("Audit cursor ID must be a positive integer.")
    raw = json.dumps({"id": identifier}, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_audit_cursor(value: object) -> int:
    """Decode a cursor containing a positive SQLite audit-event ID."""
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_CURSOR_LENGTH:
        raise ValidationError("cursor is invalid.")
    try:
        padding = "=" * (-len(value) % 4)
        raw = base64.b64decode(value + padding, altchars=b"-_", validate=True)
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or set(payload) != {"id"}:
            raise ValueError("Unexpected cursor fields.")
        identifier = payload["id"]
        if isinstance(identifier, bool) or not isinstance(identifier, int) or identifier < 1:
            raise ValueError("Invalid audit-event identifier.")
        return identifier
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as error:
        raise ValidationError("cursor is invalid.") from error
