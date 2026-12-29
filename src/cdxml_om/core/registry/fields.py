"""Decode fields and resolve references through the owning registry."""

from __future__ import annotations

from typing import cast

from lxml import etree

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.schema.annotations import CONTENT, annotation_link, annotation_target
from cdxml_om.core.schema.attributes import (
    codec_context,
    property_xml_names,
    read_property_attribute,
    read_property_value,
)
from cdxml_om.core.schema.bindings import RESOURCE_LINKS, field_for, metadata_for, spec_id_for
from cdxml_om.core.schema.resources import resolve_index, resolve_resource


class FieldReader:
    """Read generated fields against a document's object registry."""

    __slots__ = ("_objects",)

    def __init__(self, objects: ObjectRegistry) -> None:
        self._objects = objects

    def is_explicit(self, element: etree.Element, property_id: str) -> bool:
        key, prop = field_for(element, property_id)
        stored = read_property_value(element, prop, key)
        return bool(stored) if prop.storage == "text" else stored is not None

    @staticmethod
    def has_extra_data(
        element: etree.Element, attributes: dict[str, str], allowed: tuple[str, ...]
    ) -> bool:
        """Inspect local retained content without exposing a mutable XML node."""
        if spec_id_for(element) is None:
            return True
        remaining = set(attributes)
        text = False
        for key in allowed:
            _, prop = field_for(element, key)
            if prop.storage == "text":
                text = True
            else:
                stored = remaining.intersection(property_xml_names(prop))
                if len(stored) > 1:
                    return True
                remaining.difference_update(stored)
        if remaining or (not text and (element.text or "").strip()):
            return True
        children = {field.object_type for field in metadata_for(element).children}
        return any(
            spec_id_for(child) not in children or bool((child.tail or "").strip())
            for child in element
        )

    def raw_reference_id(
        self, element: etree.Element, property_id: str
    ) -> int | tuple[int, ...] | None:
        canonical_property_id, prop = field_for(element, property_id)
        if canonical_property_id == CONTENT and annotation_link(element):
            return annotation_target(element)
        if prop.reference_target is None:
            raise MutationError(
                f"{property_id!r} is not a reference property", property_id=property_id
            )
        raw_value, _ = read_property_attribute(element, prop, canonical_property_id)
        if raw_value is None:
            return None
        decoded = self.decode_value(canonical_property_id, raw_value, element)
        if prop.reference_many:
            if not isinstance(decoded, tuple):
                raise CodecError(
                    "reference list did not decode to object IDs", property_id=property_id
                )
            values = cast(tuple[object, ...], decoded)
            ids: list[int] = []
            for item in values:
                if isinstance(item, bool) or not isinstance(item, int):
                    raise CodecError(
                        "reference list contains a non-integer ID", property_id=property_id
                    )
                ids.append(item)
            return tuple(ids)
        if not isinstance(decoded, int) or isinstance(decoded, bool):
            raise CodecError("reference did not decode to an object ID", property_id=property_id)
        return decoded

    def resource(self, target: str, value: int) -> CDXMLElement | BuiltinColor:
        """Use the declared resource selector even for a computed style."""
        row = resolve_index(
            self._objects.__cdxml_collections__,
            target,
            RESOURCE_LINKS[target],
            value,
            local_rows=self._objects.__cdxml_resources__.local_rows,
        )
        return row if isinstance(row, BuiltinColor) else self._objects.wrap(row)

    def read_resource_field(self, element: etree.Element, property_id: str) -> object:
        """Keep table-local numbers separate from document-scoped ObjectIDs."""
        key, prop = field_for(element, property_id)
        row = resolve_resource(
            self._objects.__cdxml_collections__,
            element,
            key,
            prop,
            local_rows=self._objects.__cdxml_resources__.local_rows,
        )
        if row is None or isinstance(row, BuiltinColor):
            return row
        return self._objects.wrap(row)

    def read_field(
        self, element: etree.Element, property_id: str, *, cleared: bool = False
    ) -> object:
        prop = PROPERTY_METADATA[property_id]
        raw_value = None if cleared else read_property_value(element, prop, property_id)
        if raw_value is None:
            if prop.reference_many:
                return ()
            if prop.default is not None:
                raw_value = str(prop.default)
            elif not prop.required:
                return None
            elif prop.reference_target is not None:
                raise ReferenceResolutionError(
                    f"required reference {property_id!r} has no XML attribute "
                    f"{property_xml_names(prop)!r}"
                )
            else:
                raise CodecError(
                    f"required XML attribute {property_xml_names(prop)!r} is missing",
                    property_id=property_id,
                    xml_tag=element.tag if isinstance(element.tag, str) else None,
                )

        value = self.decode_value(property_id, raw_value, element)
        if prop.reference_target is None:
            return value
        target_type = (
            None if prop.reference_target == "*" else OBJECT_BY_SPEC_ID[prop.reference_target]
        )
        if prop.reference_many:
            if not isinstance(value, tuple):
                raise CodecError(
                    f"reference list {property_id!r} did not decode to an ID tuple",
                    property_id=property_id,
                )
            resolved: list[CDXMLElement | None] = []
            target_ids = cast(tuple[object, ...], value)
            for target_id in target_ids:
                if not isinstance(target_id, int) or isinstance(target_id, bool):
                    raise CodecError(f"invalid object ID in reference {property_id!r}")
                if target_id == prop.reference_null_sentinel:
                    resolved.append(None)
                    continue
                resolved.append(self._resolve_reference(target_id, target_type, property_id))
            return tuple(resolved)
        if not isinstance(value, int) or isinstance(value, bool):
            raise CodecError(f"invalid object ID for reference {property_id!r}")
        return self._resolve_reference(value, target_type, property_id)

    def _resolve_reference(
        self,
        object_id: int,
        target_type: type[CDXMLElement] | None,
        property_id: str,
    ) -> CDXMLElement:
        try:
            result = self._objects.by_id(object_id, target_type)
        except ReferenceResolutionError as exc:
            # Some ChemDraw stereo tags reuse small IDs, including a node's
            # ID. Only the node can be a bond endpoint. Keep global lookup,
            # validation and mutation checks strict about the duplicate.
            if property_id in ("bond.begin", "bond.end"):
                matches = self._objects.ids.__cdxml_matches__(object_id)
                candidates = [row for row in matches if spec_id_for(row) != "object_tag"]
                if len(candidates) == 1 and spec_id_for(candidates[0]) == "node":
                    return self._objects.wrap(candidates[0])
            raise ReferenceResolutionError(f"{property_id}: {exc}") from exc
        if result is None:
            target_name = target_type.__name__ if target_type is not None else "document object"
            raise ReferenceResolutionError(
                f"{property_id}: no {target_name} with object ID {object_id}"
            )
        return result

    @staticmethod
    def decode_value(property_id: str, raw_value: str, element: etree.Element) -> object:
        try:
            return decode_property_value(
                property_id,
                raw_value,
                context_attributes=codec_context(element, PROPERTY_METADATA[property_id]),
            )
        except CodecError as exc:
            if exc.xml_tag is None and isinstance(element.tag, str):
                exc.xml_tag = element.tag
            raise
