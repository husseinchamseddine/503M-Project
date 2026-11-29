"""Reject ambiguous or invalid JSON instead of silently interpreting it."""
import json
import math
from flask.json.provider import DefaultJSONProvider


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError("Non-finite JSON number")


def validate_text(value):
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
        if "\x00" in value:
            raise ValueError("NUL in JSON string")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite JSON number")
    elif isinstance(value, list):
        for item in value:
            validate_text(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            validate_text(key)
            validate_text(item)


class StrictJSONProvider(DefaultJSONProvider):
    def loads(self, s, **kwargs):
        kwargs.update(object_pairs_hook=unique_pairs, parse_constant=invalid_constant)
        try:
            value = json.loads(s, **kwargs)
            validate_text(value)
        except (UnicodeError, RecursionError) as exc:
            raise ValueError("Invalid JSON input") from exc
        return value
