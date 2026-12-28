"""Symbolic and numeric enum tokens and flag combinations."""

from __future__ import annotations

from enum import Enum
from typing import cast

from cdxml_om._generated import enums as generated_enums
from cdxml_om._generated._metadata import ENUM_METADATA
from cdxml_om._generated._metadata.types import EnumMetadata, PropertyMetadata

from .base import Codec, decode_error, encode_error


class EnumCodec(Codec[Enum]):
    @staticmethod
    def _enum(enum_metadata: EnumMetadata) -> type[Enum]:
        return cast(type[Enum], getattr(generated_enums, enum_metadata.python_name))

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> Enum:
        if prop.enum is None:
            raise decode_error(property_id, raw_value, prop, "enum metadata is absent")
        enum_metadata = ENUM_METADATA[prop.enum]
        enum_type = self._enum(enum_metadata)
        if enum_metadata.representation == "intflag":
            members = {member.xml_value: member for member in enum_metadata.values}
            tokens = raw_value.split()
            if not tokens:
                raise decode_error(property_id, raw_value, prop, "expected one or more flag values")
            combined = 0
            for token in tokens:
                member = members.get(token)
                if member is None:
                    raise decode_error(
                        property_id, raw_value, prop, f"unknown flag token {token!r}"
                    )
                if member.cdx_value is None:
                    raise decode_error(
                        property_id, raw_value, prop, "flag has no CDX numeric value"
                    )
                combined |= member.cdx_value
            try:
                return enum_type(combined)
            except ValueError as exc:
                raise decode_error(
                    property_id, raw_value, prop, "unsupported flag combination"
                ) from exc

        for member in enum_metadata.values:
            if member.xml_value == raw_value:
                if enum_metadata.representation == "str":
                    enum_value: str | int = member.xml_value
                elif member.cdx_value is not None:
                    enum_value = member.cdx_value
                else:
                    raise decode_error(
                        property_id, raw_value, prop, "enum has no CDX numeric value"
                    )
                try:
                    return enum_type(enum_value)
                except ValueError as exc:
                    raise decode_error(
                        property_id, raw_value, prop, "enum metadata is inconsistent"
                    ) from exc
        raise decode_error(
            property_id, raw_value, prop, f"unknown {enum_metadata.python_name} value"
        )

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if prop.enum is None:
            raise encode_error(property_id, prop, "enum metadata is absent")
        enum_metadata = ENUM_METADATA[prop.enum]
        enum_type = self._enum(enum_metadata)
        if not isinstance(value, Enum) or type(value) is not enum_type:
            raise encode_error(property_id, prop, f"expected exact enum type {enum_type.__name__}")

        if enum_metadata.representation == "str":
            string_value = cast(str, value.value)
            for member in enum_metadata.values:
                if member.xml_value == string_value:
                    return member.xml_value
            raise encode_error(property_id, prop, "string enum member is absent from metadata")

        numeric = int(cast(int, value.value))
        if enum_metadata.representation != "intflag":
            for member in enum_metadata.values:
                if member.cdx_value == numeric:
                    return member.xml_value
            raise encode_error(property_id, prop, "integer enum member is absent from metadata")

        remaining = numeric
        parts: list[str] = []
        for member in enum_metadata.values:
            if member.cdx_value and remaining & member.cdx_value == member.cdx_value:
                parts.append(member.xml_value)
                remaining &= ~member.cdx_value
        if remaining or not parts:
            raise encode_error(property_id, prop, "unsupported flag combination")
        return " ".join(parts)

    def coerce_input(self, value: object, prop: PropertyMetadata) -> object:
        if prop.enum is None or isinstance(value, Enum):
            return value
        enum_metadata = ENUM_METADATA[prop.enum]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return value
        selected = None
        for member in enum_metadata.values:
            if enum_metadata.representation == "intflag":
                try:
                    matches = float(member.xml_value) == float(value)
                except (OverflowError, ValueError):
                    matches = False
            else:
                matches = member.cdx_value == value
            if matches:
                selected = member
                break
        if selected is None:
            return value
        enum_type = self._enum(enum_metadata)
        if enum_metadata.representation == "str":
            enum_value: str | int = selected.xml_value
        elif selected.cdx_value is not None:
            enum_value = selected.cdx_value
        else:
            return value
        return enum_type(enum_value)
