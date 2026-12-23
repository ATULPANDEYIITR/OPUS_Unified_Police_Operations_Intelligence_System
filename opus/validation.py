"""Input validation and workflow rules for OPUS."""

from __future__ import annotations

import unicodedata
import uuid
from typing import Iterable

from .errors import ValidationError

INCIDENT_SEVERITIES = frozenset({"low", "medium", "high", "critical"})
INCIDENT_STATUSES = frozenset({"reported", "acknowledged", "dispatched", "resolved", "closed"})
UNIT_TYPES = frozenset({"patrol", "traffic", "investigation", "command", "support"})
UNIT_STATUSES = frozenset({"available", "assigned", "out_of_service"})
DISPATCH_STATUSES = frozenset({"assigned", "en_route", "on_scene", "completed", "cancelled"})

INCIDENT_TRANSITIONS = {
    "reported": frozenset({"acknowledged", "closed"}),
    "acknowledged": frozenset({"dispatched", "resolved", "closed"}),
    "dispatched": frozenset({"resolved"}),
    "resolved": frozenset({"closed"}),
    "closed": frozenset(),
}
DISPATCH_TRANSITIONS = {
    "assigned": frozenset({"en_route", "cancelled"}),
    "en_route": frozenset({"on_scene", "cancelled"}),
    "on_scene": frozenset({"completed", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}


def text_value(
    value: object, field: str, *, maximum: int, minimum: int = 1, allow_line_breaks: bool = False
) -> str:
    """Return normalized bounded text, rejecting Unicode control characters."""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.")
    normalized = value.strip()
    if not minimum <= len(normalized) <= maximum:
        raise ValidationError(f"{field} must contain between {minimum} and {maximum} characters.")
    for char in normalized:
        is_control = unicodedata.category(char) == "Cc"
        is_allowed_line_break = allow_line_breaks and char in "\n\t"
        if is_control and not is_allowed_line_break:
            raise ValidationError(f"{field} contains unsupported control characters.")
    return normalized


def choice_value(value: object, field: str, choices: Iterable[str]) -> str:
    """Normalize and validate a finite-choice field."""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.")
    normalized = value.strip().lower()
    allowed = frozenset(choices)
    if normalized not in allowed:
        raise ValidationError(f"{field} must be one of: {', '.join(sorted(allowed))}.")
    return normalized


def record_id(value: object) -> str:
    """Validate and normalize a UUID record identifier."""
    if not isinstance(value, str):
        raise ValidationError("Record id must be a UUID.")
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError) as exc:
        raise ValidationError("Record id must be a UUID.") from exc
