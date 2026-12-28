"""Codec interface, contextual values and XML 1.0 lexical checks."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Protocol, TypeVar

from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om.core.errors import CodecError

T = TypeVar("T", covariant=True)


class Codec(Protocol[T]):
    """A codec validates arbitrary inputs and decodes them to a specific type."""

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> T: ...

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str: ...

    def coerce_input(self, value: object, prop: PropertyMetadata) -> object:
        """Convert convenient field inputs before strict XML formatting."""
        return value

    def parse_with_context(
        self,
        raw_value: str,
        property_id: str,
        prop: PropertyMetadata,
        context_attributes: Mapping[str, str] | None,
    ) -> T:
        return self.parse_xml(raw_value, property_id, prop)

    def format_with_context(
        self,
        value: object,
        property_id: str,
        prop: PropertyMetadata,
        context_attributes: Mapping[str, str] | None,
    ) -> str:
        return self.format_xml(value, property_id, prop)


def decode_error(
    property_id: str, raw_value: str, prop: PropertyMetadata, reason: str
) -> CodecError:
    return CodecError(
        f"cannot decode {property_id} ({prop.xml_name}) value {raw_value!r}: {reason}",
        property_id=property_id,
        raw_value=raw_value,
    )


def encode_error(property_id: str, prop: PropertyMetadata, reason: str) -> CodecError:
    return CodecError(
        f"cannot encode {property_id} ({prop.name}): {reason}",
        property_id=property_id,
    )


_INVALID_XML = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_XML_WHITESPACE_RUN = re.compile(r"[ \t\r\n]+")
XML_WHITESPACE = " \t\r\n"


def validate_xml_text(value: str, property_id: str, prop: PropertyMetadata) -> str:
    """Check formatted text before passing it to libxml."""
    bad = _INVALID_XML.search(value)
    if bad:
        codepoint = ord(bad.group())
        if 0xD800 <= codepoint <= 0xDFFF:
            raise encode_error(property_id, prop, "string is not UTF-8 encodable")
        raise encode_error(
            property_id, prop, f"character U+{codepoint:04X} is not permitted in XML 1.0"
        )
    return value


def list_tokens(raw_value: str, property_id: str, prop: PropertyMetadata) -> list[str]:
    """Split on XML whitespace only. An empty attribute is a zero-item list."""
    if _INVALID_XML.search(raw_value):
        raise decode_error(
            property_id, raw_value, prop, "contains a character not allowed in XML 1.0"
        )
    stripped = raw_value.strip(XML_WHITESPACE)
    return _XML_WHITESPACE_RUN.split(stripped) if stripped else []
