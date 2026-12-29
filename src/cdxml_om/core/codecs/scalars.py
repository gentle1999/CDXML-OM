"""Scalar values, bounded IDs and numeric tokens."""

from __future__ import annotations

import math
import re
from enum import Enum, StrEnum
from typing import cast

from cdxml_om._generated._metadata import DATATYPE_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om.core.values import RepresentAttribute

from .base import Codec, decode_error, encode_error

_XML_NAME_START = (
    r":A-Z_a-z"
    r"\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u02ff"
    r"\u0370-\u037d\u037f-\u1fff\u200c-\u200d\u2070-\u218f"
    r"\u2c00-\u2fef\u3001-\ud7ff\uf900-\ufdcf\ufdf0-\ufffd"
    r"\U00010000-\U000effff"
)
_XML_PROPERTY_NAME = re.compile(
    rf"[{_XML_NAME_START}][{_XML_NAME_START}\-.0-9\u00b7\u0300-\u036f\u203f-\u2040]*"
)


def _check_bounds(
    property_id: str,
    prop: PropertyMetadata,
    value: int | float,
    raw_value: str | None = None,
    *,
    object_id: bool = False,
) -> None:
    datatype = DATATYPE_METADATA["object_id" if object_id else prop.datatype]
    label = "object ID" if object_id else "value"
    if datatype.minimum is not None and value < datatype.minimum:
        reason = f"{label} is below {datatype.minimum}"
    elif datatype.maximum is not None and value > datatype.maximum:
        reason = f"{label} is above {datatype.maximum}"
    else:
        return
    if raw_value is not None:
        raise decode_error(property_id, raw_value, prop, reason)
    raise encode_error(property_id, prop, reason)


class StringCodec(Codec[str]):
    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> str:
        del property_id, prop
        return raw_value

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if not isinstance(value, str):
            raise encode_error(property_id, prop, "expected str")
        return value


class SpectrumDataCodec(StringCodec):
    """Accept typed samples on creation or edit. Keep direct text readable verbatim."""

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if not isinstance(value, (list, tuple)):
            return super().format_xml(value, property_id, prop)
        scalar = FloatCodec()
        return " ".join(
            scalar.format_xml(item, property_id, prop)
            for item in cast(list[object] | tuple[object, ...], value)
        )


class HexBytesCodec(Codec[bytes]):
    """Decode hexadecimal CDXML payloads without interpreting their file format."""

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> bytes:
        try:
            return bytes.fromhex(raw_value)
        except ValueError as exc:
            raise decode_error(property_id, raw_value, prop, "expected hexadecimal bytes") from exc

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if not isinstance(value, bytes):
            raise encode_error(property_id, prop, "expected bytes")
        return value.hex().upper()


class IntegerCodec(Codec[int]):
    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> int:
        try:
            value = int(raw_value)
        except ValueError as exc:
            raise decode_error(property_id, raw_value, prop, "expected an integer") from exc
        _check_bounds(property_id, prop, value, raw_value)
        return value

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if isinstance(value, bool) or not isinstance(value, int):
            raise encode_error(property_id, prop, "expected int")
        _check_bounds(property_id, prop, value)
        return str(value)


class NumberOrEnumCodec(Codec[int | float | StrEnum]):
    """Decode known spellings to named members and retain legacy integer codes."""

    def __init__(self, first: StrEnum, *others: StrEnum, fractional: bool = False) -> None:
        self._enum = type(first)
        self._members = {member.value: member for member in (first, *others)}
        self._number = NumberCodec() if fractional else IntegerCodec()

    def parse_xml(
        self, raw_value: str, property_id: str, prop: PropertyMetadata
    ) -> int | float | StrEnum:
        member = self._members.get(raw_value)
        if member is not None:  # An explicitly empty oval style is a valid member.
            return member
        return self._number.parse_xml(raw_value, property_id, prop)

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if isinstance(value, StrEnum) and self._members.get(value.value) is value:
            return value.value
        if isinstance(value, (str, Enum)):
            raise encode_error(
                property_id,
                prop,
                f"expected a numeric code or a valid {self._enum.__name__} member",
            )
        return self._number.format_xml(value, property_id, prop)


class RepresentAttributeCodec(Codec[RepresentAttribute]):
    """Decode numeric legacy values while retaining symbolic XML names verbatim."""

    _integer = IntegerCodec()

    def parse_xml(
        self, raw_value: str, property_id: str, prop: PropertyMetadata
    ) -> RepresentAttribute:
        try:
            int(raw_value)
        except ValueError:
            if _XML_PROPERTY_NAME.fullmatch(raw_value) is not None:
                return raw_value
            raise decode_error(
                property_id,
                raw_value,
                prop,
                "expected an integer legacy property code or XML property name",
            ) from None
        else:
            return self._integer.parse_xml(raw_value, property_id, prop)

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if isinstance(value, str):
            if _XML_PROPERTY_NAME.fullmatch(value) is not None:
                return value
            raise encode_error(property_id, prop, "expected a non-empty XML property name")
        if isinstance(value, int) and not isinstance(value, bool):
            return self._integer.format_xml(value, property_id, prop)
        raise encode_error(property_id, prop, "expected a CDXML property name or integer")


class FloatCodec(Codec[float]):
    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> float:
        try:
            value = float(raw_value)
        except ValueError as exc:
            raise decode_error(property_id, raw_value, prop, "expected a float") from exc
        if not math.isfinite(value):
            raise decode_error(property_id, raw_value, prop, "value must be finite")
        _check_bounds(property_id, prop, value, raw_value)
        return value

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise encode_error(property_id, prop, "expected a number")
        try:
            numeric = float(value)
        except (OverflowError, ValueError) as exc:
            raise encode_error(
                property_id, prop, "number is outside the finite float range"
            ) from exc
        if not math.isfinite(numeric):
            raise encode_error(property_id, prop, "value must be finite")
        _check_bounds(property_id, prop, numeric)
        return repr(numeric)


class NumberCodec(Codec[int | float]):
    """Keep integer spellings integral while accepting finite fractional values."""

    _integer = IntegerCodec()
    _float = FloatCodec()

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> int | float:
        if "." in raw_value or "e" in raw_value.lower():
            return self._float.parse_xml(raw_value, property_id, prop)
        return self._integer.parse_xml(raw_value, property_id, prop)

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if isinstance(value, int):
            return self._integer.format_xml(value, property_id, prop)
        return self._float.format_xml(value, property_id, prop)


class BooleanCodec(Codec[bool]):
    _values = {
        "yes": True,
        "true": True,
        "1": True,
        "no": False,
        "false": False,
        "0": False,
    }

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> bool:
        try:
            return self._values[raw_value.strip().lower()]
        except KeyError as exc:
            raise decode_error(
                property_id, raw_value, prop, "expected yes/no, true/false, or 1/0"
            ) from exc

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if not isinstance(value, bool):
            raise encode_error(property_id, prop, "expected bool")
        return "yes" if value else "no"


class ObjectIDListCodec(Codec[tuple[int, ...]]):
    def parse_xml(
        self, raw_value: str, property_id: str, prop: PropertyMetadata
    ) -> tuple[int, ...]:
        tokens = raw_value.split()
        if not tokens:
            return ()
        try:
            values = tuple(int(token) for token in tokens)
        except ValueError as exc:
            raise decode_error(
                property_id, raw_value, prop, "expected a whitespace-separated ID list"
            ) from exc
        for value in values:
            _check_bounds(property_id, prop, value, raw_value, object_id=True)
        return values

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if not isinstance(value, tuple):
            raise encode_error(property_id, prop, "expected a tuple of object IDs")
        items = cast(tuple[object, ...], value)
        for item in items:
            if isinstance(item, bool) or not isinstance(item, int):
                raise encode_error(property_id, prop, "object IDs must be integers")
            _check_bounds(property_id, prop, item, object_id=True)
        return " ".join(str(item) for item in items)
