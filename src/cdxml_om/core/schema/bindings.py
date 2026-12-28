"""Resolve exact XML spellings and field names against the generated schema."""

from __future__ import annotations

from types import MappingProxyType

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om._generated._metadata.types import ObjectMetadata, PropertyMetadata
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.errors import MutationError

# Share one exact spelling index across dispatch, mutation and validation. The
# generated OBJECT_BY_XML_TAG stays a one-to-one inventory of canonical tags.
SPEC_ID_BY_MODEL = MappingProxyType(
    {model: spec_id for spec_id, model in OBJECT_BY_SPEC_ID.items()}
)
SPEC_ID_BY_XML_TAG = MappingProxyType(
    {
        tag: spec_id
        for spec_id, metadata in OBJECT_METADATA.items()
        for tag in (metadata.xml_tag, metadata.chemdraw_tag)
        if tag is not None
    }
)

ID_PROPERTY = {
    key: next((name for name, prop in obj.properties.items() if prop.name == "id"), None)
    for key, obj in OBJECT_METADATA.items()
}
REFERENCE_PROPERTIES = {
    key: tuple(name for name, prop in obj.properties.items() if prop.reference_target is not None)
    for key, obj in OBJECT_METADATA.items()
}
RESOURCE_PROPERTIES = {
    key: tuple(name for name, prop in obj.properties.items() if prop.resource_reference is not None)
    for key, obj in OBJECT_METADATA.items()
}
# The compiler checks that each target has one table, selector and offset.
RESOURCE_LINKS = MappingProxyType(
    {
        link.target: link
        for obj in OBJECT_METADATA.values()
        for prop in obj.properties.values()
        if (link := prop.resource_reference) is not None
    }
)
RESOURCE_TARGETS = MappingProxyType(
    {
        key: prop.resource_reference.target
        for key, prop in PROPERTY_METADATA.items()
        if prop.resource_reference is not None
    }
)
_FIELD_NAMES = {
    key: {prop.name: name for name, prop in obj.properties.items()}
    for key, obj in OBJECT_METADATA.items()
}
_CHILDREN = {
    key: {child.object_type: child for child in obj.children}
    for key, obj in OBJECT_METADATA.items()
}


def root_error(root: etree.Element) -> str | None:
    """The parser and a fresh validation must agree on the document boundary."""
    if root.tag != "CDXML":
        return f"expected root tag 'CDXML', found {root.tag!r}"
    return None


def canonical_xml_tag(tag: str) -> str:
    """Return the content-model token without changing the retained XML name."""
    spec_id = SPEC_ID_BY_XML_TAG.get(tag)
    return OBJECT_METADATA[spec_id].xml_tag if spec_id is not None else tag


def spec_id_for(element: etree.Element) -> str | None:
    tag = element.tag
    return SPEC_ID_BY_XML_TAG.get(tag) if isinstance(tag, str) else None


def spec_for(element: etree.Element) -> str:
    spec_id = spec_id_for(element)
    if spec_id is None:
        raise MutationError(f"XML tag {element.tag!r} has no generated object metadata")
    return spec_id


def metadata_for(element: etree.Element) -> ObjectMetadata:
    return OBJECT_METADATA[spec_for(element)]


def field_id(spec_id: str, name: str) -> str | None:
    """Accept both a canonical property ID and its owner-specific Python name."""
    if name in OBJECT_METADATA[spec_id].properties:
        return name
    return _FIELD_NAMES[spec_id].get(name)


def field_for(element: etree.Element, name: str) -> tuple[str, PropertyMetadata]:
    spec_id = spec_for(element)
    key = field_id(spec_id, name)
    if key is None:
        raise MutationError(
            f"property {name!r} does not belong to XML tag {element.tag!r}", property_id=name
        )
    return key, OBJECT_METADATA[spec_id].properties[key]


def collection_name(element: etree.Element, object_type: str) -> str:
    parent = spec_for(element)
    child = _CHILDREN[parent].get(object_type)
    if child is None:
        raise MutationError(
            f"{OBJECT_METADATA[parent].python_name} has no generated {object_type!r} collection"
        )
    return child.collection_name
