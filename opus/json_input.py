"""Strict JSON object decoding for the OPUS HTTP API."""

from __future__ import annotations

import json
import math
from typing import Any


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build an object while rejecting ambiguous duplicate member names."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON objects must not contain duplicate member names.")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    """Reject the non-standard NaN and Infinity tokens accepted by json.loads."""
    raise ValueError(f"Non-standard JSON numeric constant: {value}.")


def _finite_float(value: str) -> float:
    """Parse a JSON floating-point token and reject overflow to infinity."""
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("JSON numbers must be finite.")
    return parsed


def _validate_unicode(value: Any) -> None:
    """Reject unpaired surrogate code points from escaped JSON strings."""
    if isinstance(value, str):
        if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
            raise ValueError("JSON strings must contain valid Unicode scalar values.")
    elif isinstance(value, list):
        for item in value:
            _validate_unicode(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _validate_unicode(key)
            _validate_unicode(item)


def decode_json_object(raw: bytes) -> dict[str, Any]:
    """Decode one strict UTF-8 JSON object for an API request.

    Duplicate member names, non-standard/non-finite numbers, invalid UTF-8,
    malformed JSON, excessive parser nesting, and unpaired surrogate escapes
    are rejected. The caller remains responsible for enforcing the byte limit.
    """
    if not isinstance(raw, bytes):
        raise TypeError("JSON request body must be supplied as bytes.")
    try:
        text = raw.decode("utf-8")
        payload = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
        _validate_unicode(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ValueError("Request body must be valid UTF-8 JSON (strict UTF-8 JSON rules apply).") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON request body must be an object.")
    return payload
