"""Secret redaction helpers."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_REDACT_KEYS = {
    "access_token",
    "refresh_token",
    "id_token",
    "api_key",
    "authorization",
    "cookie",
    "account_id",
    "user_id",
    "email",
    "host",
    "helper_id",
}


def redact_mapping(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: ("**REDACTED**" if str(key).casefold() in _REDACT_KEYS else redact_mapping(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_mapping(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_mapping(item) for item in value)
    return value
