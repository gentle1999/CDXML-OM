"""Schema-aware identity and reference extraction for imported or exposed XML."""

from __future__ import annotations

from collections.abc import Iterator
from typing import cast

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.errors import CodecError
from cdxml_om.core.schema.annotations import CONTENT, annotation_target
from cdxml_om.core.schema.attributes import property_xml_names, read_property_attribute
from cdxml_om.core.schema.bindings import (
    ID_PROPERTY,
    REFERENCE_PROPERTIES,
    RESOURCE_LINKS,
    RESOURCE_PROPERTIES,
    RESOURCE_TARGETS,
    spec_id_for,
)

LOCAL_TARGETS = {
    link.scope: link.target for link in RESOURCE_LINKS.values() if link.selector == "local_id"
}

# A resource table's XML id is a regular field. It occupies a number
# without giving the table a document identity or a table-local row ID.
UNSCOPED_IDS = {
    spec: key
    for spec, metadata in OBJECT_METADATA.items()
    if metadata.id_scope == "none"
    for key, prop in metadata.properties.items()
    if prop.xml_name == "id"
}


def read_id(element: etree.Element, spec_id: str) -> int | None:
    """Decode a live ID. Missing and malformed values stay outside lookup indexes."""
    key = ID_PROPERTY[spec_id]
    if key is None:
        return None
    prop = OBJECT_METADATA[spec_id].properties[key]
    try:
        raw, _ = read_property_attribute(element, prop, key)
        decoded = decode_property_value(key, raw) if raw is not None else None
    except CodecError:
        return None
    return decoded if type(decoded) is int else None


def local_row_id(row: etree.Element, spec_id: str) -> int | None:
    """Only table-local values participate in row allocation."""
    return read_id(row, spec_id) if OBJECT_METADATA[spec_id].id_scope == "local" else None


def local_bindings(table: etree.Element) -> Iterator[tuple[etree.Element, int]]:
    """Read live row identities when the caller has access to mutable XML."""
    target = LOCAL_TARGETS.get(spec_id_for(table) or "")
    if target is None:
        return
    for row in table:
        if spec_id_for(row) == target:
            value = local_row_id(row, target)
            if value is not None:
                yield row, value


def local_numbers(table: etree.Element) -> Iterator[int]:
    """Numeric fragments of malformed local IDs are reserved, never resolvable."""
    target = LOCAL_TARGETS.get(spec_id_for(table) or "")
    if target is not None and (key := ID_PROPERTY[target]) is not None:
        for row in table:
            if spec_id_for(row) == target:
                yield from property_numbers(row, key)


def _numbers(raw: str | None) -> Iterator[int]:
    if raw:
        for token in raw.split():
            try:
                yield int(token)
            except ValueError:
                continue


def property_numbers(element: etree.Element, key: str) -> Iterator[int]:
    """Protect numeric slots even if a neighboring slot or alias is malformed."""
    prop = PROPERTY_METADATA[key]
    for xml_name in property_xml_names(prop):
        for value in _numbers(element.get(xml_name)):
            if value != prop.reference_null_sentinel:
                yield value


def property_targets(element: etree.Element, key: str) -> tuple[int, ...]:
    """Decode actual edges. Partial numeric fragments only reserve numbers."""
    if key == CONTENT:
        target = annotation_target(element)
        return () if target is None else (target,)
    prop = PROPERTY_METADATA[key]
    raw, _ = read_property_attribute(element, prop, key)
    if raw is None:
        return ()
    value = decode_property_value(key, raw)
    if isinstance(value, tuple):
        return tuple(
            dict.fromkeys(
                item
                for item in cast(tuple[object, ...], value)
                if type(item) is int and item != prop.reference_null_sentinel
            )
        )
    if type(value) is int:
        return (value,)
    raise CodecError("invalid numeric link", property_id=key)


def _links(element: etree.Element, spec: str, resource: str | None) -> Iterator[tuple[str, int]]:
    if resource is None:
        if spec == "annotation" and (target := annotation_target(element)) is not None:
            yield CONTENT, target
        props = REFERENCE_PROPERTIES[spec]
    else:
        props = RESOURCE_PROPERTIES[spec]
    for key in props:
        if resource is not None and RESOURCE_TARGETS[key] != resource:
            continue
        for value in property_numbers(element, key):
            yield key, value


def live_links(
    root: etree.Element, resource: str | None = None
) -> Iterator[tuple[etree.Element, str, int]]:
    """Recheck untracked incoming links only while writable XML is shared."""
    for row in root.iter():
        if (spec := spec_id_for(row)) is not None:
            for key, value in _links(row, spec, resource):
                yield row, key, value


def owner_numbers(element: etree.Element, spec: str | None) -> Iterator[int]:
    # Producers may add an opaque id to a known tag without a modeled ID,
    # including CDXML itself. Keep it unavailable without indexing it.
    if spec is None or OBJECT_METADATA[spec].id_scope != "local":
        yield from _numbers(element.get("id"))


def document_numbers(element: etree.Element, spec: str | None) -> Iterator[int]:
    yield from owner_numbers(element, spec)
    if spec is not None:
        for _, value in _links(element, spec, None):
            yield value


def live_owners(root: etree.Element) -> Iterator[tuple[etree.Element, int]]:
    for row in root.iter():
        if isinstance(row.tag, str) and row.get("id"):
            for value in owner_numbers(row, spec_id_for(row)):
                yield row, value


def conflicting_owner(root: etree.Element, row: etree.Element, number: int) -> bool:
    """Protect indexed references even if a raw duplicate is outside the schema."""
    return any(other is not row and value == number for other, value in live_owners(root))
