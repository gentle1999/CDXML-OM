"""CDX lists with unsigned values or an optional NOT prefix."""

from __future__ import annotations

import re
from typing import cast

from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om.core.values import ElementList, GenericList

from .base import XML_WHITESPACE, Codec, decode_error, encode_error, list_tokens, validate_xml_text

_UINT16_MAX = (1 << 16) - 1
_UNSIGNED_INTEGER = re.compile(r"[0-9]+\Z")


def _parse_uint16(
    token: str,
    raw_value: str,
    property_id: str,
    prop: PropertyMetadata,
) -> int:
    if _UNSIGNED_INTEGER.fullmatch(token) is None:
        raise decode_error(
            property_id, raw_value, prop, f"expected an unsigned integer, got {token!r}"
        )
    try:
        value = int(token)
    except ValueError as exc:
        raise decode_error(
            property_id, raw_value, prop, "integer token exceeds supported conversion limits"
        ) from exc
    if value > _UINT16_MAX:
        raise decode_error(property_id, raw_value, prop, f"value is above {_UINT16_MAX}")
    return value


def _format_uint16(value: object, property_id: str, prop: PropertyMetadata) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        raise encode_error(property_id, prop, "values must be integers")
    if value < 0:
        raise encode_error(property_id, prop, "value is below 0")
    if value > _UINT16_MAX:
        raise encode_error(property_id, prop, f"value is above {_UINT16_MAX}")
    return str(value)


class UInt16ListCodec(Codec[tuple[int, ...]]):
    """Decode a whitespace-separated CDXML UINT16 value series."""

    def parse_xml(
        self,
        raw_value: str,
        property_id: str,
        prop: PropertyMetadata,
    ) -> tuple[int, ...]:
        tokens = list_tokens(raw_value, property_id, prop)
        return tuple(_parse_uint16(token, raw_value, property_id, prop) for token in tokens)

    def format_xml(
        self,
        value: object,
        property_id: str,
        prop: PropertyMetadata,
    ) -> str:
        if not isinstance(value, tuple):
            raise encode_error(property_id, prop, "expected a tuple of UINT16 values")
        items = cast(tuple[object, ...], value)
        return " ".join(_format_uint16(item, property_id, prop) for item in items)


class ElementListCodec(Codec[ElementList]):
    """Decode UINT16 element values with the CDXML ``NOT`` list prefix."""

    def parse_xml(
        self,
        raw_value: str,
        property_id: str,
        prop: PropertyMetadata,
    ) -> ElementList:
        tokens = list_tokens(raw_value, property_id, prop)
        negated = bool(tokens and tokens[0] == "NOT")
        elements = tokens[1:] if negated else tokens
        if negated and not elements:
            raise decode_error(
                property_id, raw_value, prop, "NOT must be followed by element values"
            )
        parsed = tuple(_parse_uint16(token, raw_value, property_id, prop) for token in elements)
        return ElementList(parsed, negated=negated)

    def format_xml(
        self,
        value: object,
        property_id: str,
        prop: PropertyMetadata,
    ) -> str:
        if not isinstance(value, ElementList):
            raise encode_error(property_id, prop, "expected ElementList")
        raw_elements: object = getattr(value, "elements", None)
        raw_negated: object = getattr(value, "negated", None)
        if not isinstance(raw_elements, tuple):
            raise encode_error(property_id, prop, "elements must be a tuple")
        if not isinstance(raw_negated, bool):
            raise encode_error(property_id, prop, "negated must be bool")
        elements = cast(tuple[object, ...], raw_elements)
        negated = raw_negated
        if not elements and negated:
            raise encode_error(property_id, prop, "NOT must be followed by element values")
        parts = [_format_uint16(item, property_id, prop) for item in elements]
        return ("NOT " if negated else "") + " ".join(parts)


class GenericListCodec(Codec[GenericList]):
    """Decode a whitespace-separated string series with an optional ``NOT``."""

    def parse_xml(
        self,
        raw_value: str,
        property_id: str,
        prop: PropertyMetadata,
    ) -> GenericList:
        tokens = list_tokens(raw_value, property_id, prop)
        negated = bool(tokens and tokens[0] == "NOT")
        values = tokens[1:] if negated else tokens
        if negated and not values:
            raise decode_error(property_id, raw_value, prop, "NOT must be followed by list values")
        return GenericList(tuple(values), negated=negated)

    def format_xml(
        self,
        value: object,
        property_id: str,
        prop: PropertyMetadata,
    ) -> str:
        if not isinstance(value, GenericList):
            raise encode_error(property_id, prop, "expected GenericList")
        raw_values: object = getattr(value, "values", None)
        raw_negated: object = getattr(value, "negated", None)
        if not isinstance(raw_values, tuple):
            raise encode_error(property_id, prop, "values must be a tuple")
        if not isinstance(raw_negated, bool):
            raise encode_error(property_id, prop, "negated must be bool")
        values = cast(tuple[object, ...], raw_values)
        negated = raw_negated
        if not values and negated:
            raise encode_error(property_id, prop, "NOT must be followed by list values")
        string_values: list[str] = []
        for item in values:
            if not isinstance(item, str) or not item:
                raise encode_error(
                    property_id, prop, "generic list values must be non-empty strings"
                )
            if any(character in XML_WHITESPACE for character in item):
                raise encode_error(
                    property_id,
                    prop,
                    "generic list values cannot contain whitespace separators",
                )
            validate_xml_text(item, property_id, prop)
            string_values.append(item)
        if not negated and string_values and string_values[0] == "NOT":
            raise encode_error(
                property_id,
                prop,
                "a non-negated list cannot start with the reserved NOT prefix",
            )
        return ("NOT " if negated else "") + " ".join(string_values)
