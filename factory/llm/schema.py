"""Minimal JSON-schema validator for structured LLM outputs.

Supports the subset our stage schemas need: type (object/array/string/
number/integer/boolean/null), properties, required, items, additionalProperties,
enum, minItems. Not a general validator — just enough to reject malformed
model output deterministically.
"""

from __future__ import annotations

from typing import Any


def _type_ok(value: Any, want: str | list[str]) -> bool:
    wants = [want] if isinstance(want, str) else want
    for w in wants:
        if w == "object" and isinstance(value, dict):
            return True
        if w == "array" and isinstance(value, list):
            return True
        if w == "string" and isinstance(value, str):
            return True
        if w == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if w == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if w == "boolean" and isinstance(value, bool):
            return True
        if w == "null" and value is None:
            return True
    return False


def validate(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Return a list of validation errors ([] = valid)."""
    errors: list[str] = []
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in enum {schema['enum']}")
        return errors
    want = schema.get("type")
    if want and not _type_ok(instance, want):
        errors.append(f"{path}: expected {want}, got {type(instance).__name__}")
        return errors  # deeper checks would be noise
    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}.{req}: missing required property")
        props = schema.get("properties", {})
        for k, sub in props.items():
            if k in instance:
                errors += validate(instance[k], sub, f"{path}.{k}")
        if schema.get("additionalProperties") is False:
            extra = set(instance) - set(props)
            if extra:
                errors.append(f"{path}: unexpected properties {sorted(extra)}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: expected >= {schema['minItems']} items, got {len(instance)}")
        if "items" in schema:
            for i, item in enumerate(instance):
                errors += validate(item, schema["items"], f"{path}[{i}]")
    return errors
