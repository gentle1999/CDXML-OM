"""Shared XML attribute spelling resolution for generated property metadata."""

from __future__ import annotations

from dataclasses import dataclass

from lxml import etree

from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om.core.errors import CodecError


def property_xml_names(prop: PropertyMetadata) -> tuple[str, ...]:
    """Return a property's canonical XML name followed by sourced aliases."""
    return (prop.xml_name, *prop.xml_aliases)


def codec_context(element: etree.Element, prop: PropertyMetadata) -> dict[str, str] | None:
    """Copy sibling attributes only for a value whose codec depends on them."""
    return dict(element.attrib) if prop.codec == "object_tag_value" else None


def read_property_attribute(
    element: etree.Element, prop: PropertyMetadata, property_id: str
) -> tuple[str | None, str | None]:
    """Return one present attribute spelling, or reject conflicting spellings.

    Attribute resolution stays lazy: a document containing both names parses
    and retains its raw tree; only typed access or validation reports conflict.
    The returned name lets mutation preserve the spelling present in the input.
    """
    if not prop.xml_aliases:
        raw = element.get(prop.xml_name)
        return raw, prop.xml_name if raw is not None else None
    present = [name for name in property_xml_names(prop) if name in element.attrib]
    if len(present) > 1:
        values = ", ".join(f"{name}={element.get(name)!r}" for name in present)
        raise CodecError(
            f"property {property_id!r} has conflicting XML spellings: {values}",
            property_id=property_id,
            raw_value=values,
            xml_tag=element.tag if isinstance(element.tag, str) else None,
        )
    if not present:
        return None, None
    name = present[0]
    return element.get(name), name


def read_property_value(
    element: etree.Element, prop: PropertyMetadata, property_id: str
) -> str | None:
    """Share lexical storage rules between typed reads and validation."""
    if prop.storage != "text":
        return read_property_attribute(element, prop, property_id)[0]
    if prop.datatype == "spectrum_data":
        return (element.text or "") + "".join(child.tail or "" for child in element)
    return "".join(element.itertext())


@dataclass(frozen=True, slots=True)
class AttributeEdit:
    """An already encoded write to a known XML attribute."""

    element: etree.Element
    property_id: str
    name: str
    value: str | None
    following: tuple[str, ...] = ()

    def changes_source(self) -> bool:
        """A DTD default returned by get() is not a stored attribute."""
        if self.following:
            return True
        if self.name not in self.element.keys():
            return self.value is not None
        return self.element.get(self.name) != self.value

    def apply(self, target: etree.Element | dict[str, str]) -> None:
        attributes = target if isinstance(target, dict) else target.attrib
        if self.value is None:
            attributes.pop(self.name, None)
            return
        attributes[self.name] = self.value
        # A deferred field can predate later attributes in the retained tree.
        for name in self.following:
            if name in attributes:
                attributes[name] = attributes.pop(name)


__all__ = [
    "AttributeEdit",
    "codec_context",
    "property_xml_names",
    "read_property_attribute",
    "read_property_value",
]
