"""Resolve table links on raw XML, shared by model access and validation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata, ResourceReferenceMetadata
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.errors import CodecError, MutationError, ResourceResolutionError
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.schema.attributes import read_property_attribute
from cdxml_om.core.schema.bindings import spec_id_for


class TableRows(Protocol):
    """Only direct table and row reads are needed to resolve a resource link."""

    def root_children(self, object_type: str) -> Sequence[etree.Element]: ...

    def members(self, parent: etree.Element, object_type: str) -> Sequence[etree.Element]: ...


def _error(key: str, value: int | None, reason: str, message: str) -> ResourceResolutionError:
    return ResourceResolutionError(
        f"{key}: {message}", property_id=key, resource_value=value, reason=reason
    )


def resource_table(
    members: TableRows, scope: str, key: str, value: int | None = None
) -> etree.Element | None:
    matches = members.root_children(scope)
    if len(matches) > 1:
        tag = OBJECT_METADATA[scope].xml_tag
        raise _error(key, value, "ambiguous", f"multiple root {tag!r} tables are ambiguous")
    return matches[0] if matches else None


def _resource_number(element: etree.Element, key: str, prop: PropertyMetadata) -> object:
    try:
        raw, _ = read_property_attribute(element, prop, key)
        if raw is None:
            if prop.default is not None:
                raw = str(prop.default)
            elif prop.required:
                raise _error(key, None, "missing", "required resource index is absent")
            else:
                return None
        return decode_property_value(key, raw)
    except CodecError as exc:
        raise _error(key, None, "invalid", str(exc)) from exc


def resolve_resource(
    members: TableRows,
    element: etree.Element,
    key: str,
    prop: PropertyMetadata,
    *,
    local_rows: Callable[[etree.Element, int], Sequence[etree.Element]],
    decoded: object = None,
) -> etree.Element | BuiltinColor | None:
    """Resolve against the live document index or a fresh validator snapshot."""
    link = prop.resource_reference
    if link is None:
        raise MutationError(f"{key!r} has no generated resource relationship", property_id=key)
    value = decoded if decoded is not None else _resource_number(element, key, prop)
    if value is None:
        return None
    return resolve_index(members, key, link, value, local_rows=local_rows)


def resolve_index(
    members: TableRows,
    key: str,
    link: ResourceReferenceMetadata,
    value: object,
    *,
    local_rows: Callable[[etree.Element, int], Sequence[etree.Element]],
) -> etree.Element | BuiltinColor:
    """Resolve an explicit or inherited index through the same table selector."""
    if type(value) is not int:
        raise _error(key, None, "invalid", "resource index is not an integer")
    if link.selector == "position":
        if link.target == "color" and value in (0, 1):
            return BuiltinColor.BLACK if value == 0 else BuiltinColor.WHITE
        if value < link.index_offset:
            raise _error(
                key, value, "invalid", f"resource index precedes table offset {link.index_offset}"
            )
    table = resource_table(members, link.scope, key, value)
    if table is None:
        if link.target == "color" and value - link.index_offset in (0, 1):
            return BuiltinColor.WHITE if value == link.index_offset else BuiltinColor.BLACK
        tag = OBJECT_METADATA[link.scope].xml_tag
        raise _error(key, value, "missing", f"no {tag!r} table contains this resource")

    if link.selector == "position":
        rows = members.members(table, link.target)
        index = value - link.index_offset
        if index >= len(rows):
            raise _error(key, value, "missing", f"color table has no row at position {index}")
        return rows[index]
    if link.selector == "local_id":
        matches = [row for row in local_rows(table, value) if spec_id_for(row) == link.target]
        name = OBJECT_METADATA[link.target].python_name
        if not matches:
            raise _error(key, value, "missing", f"no {name} has this table-local ID")
        if len(matches) > 1:
            raise _error(key, value, "ambiguous", f"multiple {name} rows have this table-local ID")
        return matches[0]
    raise RuntimeError(f"unsupported resource selector {link.selector!r}")
