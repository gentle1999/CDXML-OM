"""ObjectTag values depend on their sibling TagType attribute."""

from __future__ import annotations

import math
from collections.abc import Mapping

from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om._generated.enums import TagType

from .base import Codec, decode_error, encode_error


class ObjectTagValueCodec(Codec[object]):
    """Encode ObjectTag.Value according to its sibling TagType attribute."""

    _tag_types = frozenset(member.value for member in TagType)

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> object:
        return self.parse_with_context(raw_value, property_id, prop, None)

    def parse_with_context(
        self,
        raw_value: str,
        property_id: str,
        prop: PropertyMetadata,
        context_attributes: Mapping[str, str] | None,
    ) -> object:
        tag_type = (context_attributes or {}).get("TagType")
        if tag_type is not None and tag_type not in self._tag_types:
            raise decode_error(property_id, raw_value, prop, f"unknown TagType value {tag_type!r}")
        if tag_type == TagType.LONG:
            try:
                integer_value = int(raw_value)
            except ValueError as exc:
                raise decode_error(
                    property_id, raw_value, prop, "expected an INT32 ObjectTag value"
                ) from exc
            if not -(1 << 31) <= integer_value < (1 << 31):
                raise decode_error(
                    property_id, raw_value, prop, "INT32 ObjectTag value is out of range"
                )
            return integer_value
        if tag_type == TagType.DOUBLE:
            try:
                float_value = float(raw_value)
            except ValueError as exc:
                raise decode_error(
                    property_id, raw_value, prop, "expected a FLOAT64 ObjectTag value"
                ) from exc
            if not math.isfinite(float_value):
                raise decode_error(
                    property_id, raw_value, prop, "FLOAT64 ObjectTag value must be finite"
                )
            return float_value
        # String, Unknown, and absent/Undefined TagType are preserved lexically.
        return raw_value

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        return self.format_with_context(value, property_id, prop, None)

    def format_with_context(
        self,
        value: object,
        property_id: str,
        prop: PropertyMetadata,
        context_attributes: Mapping[str, str] | None,
    ) -> str:
        tag_type = (context_attributes or {}).get("TagType")
        if tag_type is not None and tag_type not in self._tag_types:
            raise encode_error(property_id, prop, f"unknown TagType value {tag_type!r}")
        if tag_type == TagType.LONG:
            if isinstance(value, bool) or not isinstance(value, int):
                raise encode_error(property_id, prop, "TagType Long requires an int value")
            if not -(1 << 31) <= value < (1 << 31):
                raise encode_error(property_id, prop, "TagType Long value is outside INT32 range")
            return str(value)
        if tag_type == TagType.DOUBLE:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise encode_error(property_id, prop, "TagType Double requires a numeric value")
            try:
                numeric = float(value)
            except (OverflowError, ValueError) as exc:
                raise encode_error(
                    property_id, prop, "TagType Double value is outside the finite float range"
                ) from exc
            if not math.isfinite(numeric):
                raise encode_error(property_id, prop, "TagType Double value must be finite")
            return repr(numeric)
        if not isinstance(value, str):
            raise encode_error(
                property_id, prop, "String, Unknown, and Undefined TagType require a str value"
            )
        return value
