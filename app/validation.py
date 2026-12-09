"""A deliberately small JSON Schema subset validator.

The service only needs the "required" keyword (including nested objects),
primitive type checks and a few value constraints.  Writing it locally instead
of depending on jsonschema keeps the container slim *and* makes it possible to
report **every** missing key at once, which is the behaviour the acceptance
criteria ask for.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from .errors import TemplateValidationError, TemplateVariableMissing

_SUPPORTED_TYPES = {"string", "integer", "number", "boolean", "array", "object", "null"}


def _is_missing(container: dict[str, Any], key: str) -> bool:
    return key not in container or container[key] is None


def collect_missing_keys(schema: dict[str, Any], context: dict[str, Any], prefix: str = "") -> list[str]:
    """Return every required key that is absent, in schema declaration order."""
    missing: list[str] = []
    properties = schema.get("properties") or {}
    for key in schema.get("required") or []:
        if _is_missing(context, key):
            missing.append(f"{prefix}{key}")
            continue
        sub_schema = properties.get(key) or {}
        value = context[key]
        if sub_schema.get("type") == "object" and isinstance(value, dict):
            missing.extend(collect_missing_keys(sub_schema, value, f"{prefix}{key}."))
        elif sub_schema.get("type") == "array" and isinstance(value, list):
            item_schema = sub_schema.get("items") or {}
            for index, item in enumerate(value):
                if isinstance(item, dict):
                    missing.extend(
                        collect_missing_keys(item_schema, item, f"{prefix}{key}[{index}].")
                    )
    return missing


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "null":
        return value is None
    return True


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _validate_value(path: str, value: Any, schema: dict[str, Any], errors: list[str]) -> None:
    expected = schema.get("type")
    if isinstance(expected, str) and expected in _SUPPORTED_TYPES and not _matches_type(value, expected):
        errors.append(f"{path}: expected {expected}, got {_type_name(value)}")
        return
    allowed = schema.get("enum")
    if allowed is not None and value not in allowed:
        errors.append(f"{path}: value {value!r} is not one of {allowed!r}")
    pattern = schema.get("pattern")
    if isinstance(value, str) and pattern and re.search(pattern, value) is None:
        errors.append(f"{path}: value {value!r} does not match pattern {pattern!r}")
    minimum = schema.get("minimum")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and minimum is not None:
        if value < minimum:
            errors.append(f"{path}: value {value!r} is lower than minimum {minimum!r}")
    min_length = schema.get("minLength")
    if isinstance(value, str) and isinstance(min_length, int) and len(value) < min_length:
        errors.append(f"{path}: value is shorter than minLength {min_length}")
    fmt = schema.get("format")
    if isinstance(value, str) and fmt in ("date", "date-time"):
        try:
            date.fromisoformat(value[:10]) if fmt == "date" else datetime.fromisoformat(value)
        except ValueError:
            errors.append(f"{path}: value {value!r} is not a valid {fmt}")
    if schema.get("type") == "array" and isinstance(value, list):
        item_schema = schema.get("items") or {}
        for index, item in enumerate(value):
            _validate_value(f"{path}[{index}]", item, item_schema, errors)
    if schema.get("type") == "object" and isinstance(value, dict):
        properties = schema.get("properties") or {}
        for key, sub_schema in properties.items():
            if key in value and value[key] is not None:
                _validate_value(f"{path}.{key}", value[key], sub_schema, errors)


def validate_context(
    template_type: str,
    version: int | None,
    schema: dict[str, Any],
    context: dict[str, Any],
) -> None:
    """Validate the render context against the template variables_schema.

    Raises:
        TemplateVariableMissing: when required keys are absent; every missing key is reported.
        TemplateValidationError: when present values violate the schema.
    """
    if not isinstance(context, dict):
        raise TemplateValidationError(["context must be a JSON object"])
    if not isinstance(schema, dict):
        schema = {}

    missing = collect_missing_keys(schema, context)
    if missing:
        raise TemplateVariableMissing(template_type, version, missing)

    errors: list[str] = []
    properties = schema.get("properties") or {}
    for key, sub_schema in properties.items():
        if key in context and context[key] is not None:
            _validate_value(key, context[key], sub_schema, errors)

    if schema.get("additionalProperties") is False:
        for key in context:
            if key not in properties:
                errors.append(f"{key}: additional property is not allowed")

    if errors:
        raise TemplateValidationError(errors)
