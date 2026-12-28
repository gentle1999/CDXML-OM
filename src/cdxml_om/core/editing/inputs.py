"""Capture a row at yield time and bind field names before staging XML."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TypeGuard, cast

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om.core.errors import MutationError
from cdxml_om.core.schema.bindings import ID_PROPERTY, field_id


def is_value_sequence(value: object) -> TypeGuard[Sequence[object]]:
    """Text and binary buffers must never stand in for reference sequences."""
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def snapshot(record: object) -> dict[str, object]:
    """Freeze one yielded row without copying XML-backed reference targets."""
    if not isinstance(record, Mapping):
        raise TypeError("every creation record must be a mapping")
    values = dict(cast(Mapping[str, object], record))
    for key, value in values.items():
        if is_value_sequence(value) and not isinstance(value, tuple):
            values[key] = list(value)
    return values


def creation_fields(
    object_type: str, values: Mapping[str, object]
) -> tuple[dict[str, object], object]:
    """Resolve aliases and separate the allocation request from regular edits."""
    metadata = OBJECT_METADATA[object_type]
    supplied: dict[str, object] = {}
    for name, value in values.items():
        key = field_id(object_type, name)
        if key is None:
            raise MutationError(f"unknown {metadata.python_name} creation field {name!r}")
        if key in supplied:
            raise MutationError(f"property {key!r} was supplied more than once")
        supplied[key] = value
    id_key = ID_PROPERTY[object_type]
    for key, prop in metadata.properties.items():
        if prop.required and prop.default is None and key != id_key and key not in supplied:
            raise MutationError(
                f"required creation field {prop.name!r} is missing", property_id=key
            )
    explicit = supplied.pop(id_key, None) if id_key is not None else None
    return supplied, explicit
