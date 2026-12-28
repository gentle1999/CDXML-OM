"""Coordinates, rectangles and flat arrays of points."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import fields
from typing import TypeVar, cast

from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D

from .base import Codec, decode_error, encode_error, list_tokens

_DECIMAL_NUMBER = re.compile(r"[+-]?(?:(?:[0-9]+(?:\.[0-9]*)?)|(?:\.[0-9]+))(?:[eE][+-]?[0-9]+)?\Z")


def _parse_finite_number(
    token: str,
    raw_value: str,
    property_id: str,
    prop: PropertyMetadata,
) -> float:
    if _DECIMAL_NUMBER.fullmatch(token) is None:
        raise decode_error(
            property_id, raw_value, prop, f"expected a decimal number, got {token!r}"
        )
    try:
        value = float(token)
    except (OverflowError, ValueError) as exc:
        raise decode_error(
            property_id, raw_value, prop, "number is outside the finite float range"
        ) from exc
    if not math.isfinite(value):
        raise decode_error(property_id, raw_value, prop, "coordinate values must be finite")
    return value


def _format_finite_number(
    value: object,
    property_id: str,
    prop: PropertyMetadata,
) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise encode_error(property_id, prop, "coordinates must be numbers")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise encode_error(
            property_id, prop, "coordinate is outside the finite float range"
        ) from exc
    if not math.isfinite(number):
        raise encode_error(property_id, prop, "coordinate values must be finite")
    # Projected zeros have one spelling even after a quadrant reflection.
    # An untouched source token is retained by merge_coordinates below.
    return repr(number or 0.0)


G = TypeVar("G", Point2D, Point3D, BoundingBox)


def merge_coordinates(previous: str, encoded: str, *, logical: bool = False) -> str:
    """Retain separators and component precision on derived geometry writes.

    Both strings represent an already decoded point or rectangle. Only reuse
    a fixed decimal precision if it preserves the newly encoded value exactly.
    """
    parts = re.split(r"([^,\s]+)", previous)
    values = encoded.split()
    if len(parts) // 2 != len(values):
        return encoded
    for i, token in enumerate(values):
        index = 2 * i + 1
        old = parts[index]
        original = float(old)
        value = float(token)
        if original == value:
            continue
        # The native editor preserves the input's decimal places. A logical
        # projection can start with codec output from an earlier preview. Only
        # carry explicit padding there, or an intermediate 1.375 pads a later 1.5.
        if "e" not in old.lower() and (not logical or old != repr(original)):
            digits = len(old.partition(".")[2])
            if digits <= 16:
                fixed = f"{value:.{digits}f}"
                if float(fixed) == value:
                    token = fixed
        parts[index] = token
    return "".join(parts)


class GeometryCodec(Codec[G]):
    """One point or rectangle, with components in the dataclass declaration order."""

    def __init__(self, name: str, value_type: type[G]) -> None:
        self.name = name
        self.value_type: type[G] = value_type
        self.components = tuple(field.name for field in fields(value_type))

    def coerce_input(self, value: object, prop: PropertyMetadata) -> object:
        if isinstance(value, (list, tuple)):
            coords = cast(Sequence[object], value)
            if len(coords) == len(self.components):
                numbers: list[float] = []
                for item in coords:
                    if isinstance(item, bool) or not isinstance(item, (int, float)):
                        return coords
                    numbers.append(float(item))
                return self.value_type(*numbers)
            return coords
        return value

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> G:
        count = len(self.components)
        tokens = raw_value.replace(",", " ").split()
        if len(tokens) != count:
            raise decode_error(property_id, raw_value, prop, f"expected {count} coordinate values")
        try:
            numbers = tuple(float(token) for token in tokens)
        except ValueError as exc:
            raise decode_error(
                property_id, raw_value, prop, "expected numeric coordinate values"
            ) from exc
        if not all(math.isfinite(number) for number in numbers):
            raise decode_error(property_id, raw_value, prop, "coordinate values must be finite")
        return self.value_type(*numbers)

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        if not isinstance(value, self.value_type):
            raise encode_error(property_id, prop, f"expected the {self.name} value type")
        return " ".join(
            _format_finite_number(getattr(value, name), property_id, prop)
            for name in self.components
        )


POINT_2D = GeometryCodec("point_2d", Point2D)
POINT_3D = GeometryCodec("point_3d", Point3D)
BOUNDING_BOX = GeometryCodec("bounding_box", BoundingBox)


class CurvePointsCodec(Codec[tuple[G, ...]]):
    """Flat arrays use strict decimal tokens with no length prefix or commas."""

    def __init__(self, point: GeometryCodec[G], count_error: str) -> None:
        self.point: GeometryCodec[G] = point
        self.count_error = count_error

    def parse_xml(self, raw_value: str, property_id: str, prop: PropertyMetadata) -> tuple[G, ...]:
        tokens = list_tokens(raw_value, property_id, prop)
        width = len(self.point.components)
        if len(tokens) % width:
            raise decode_error(property_id, raw_value, prop, self.count_error)
        values = [_parse_finite_number(token, raw_value, property_id, prop) for token in tokens]
        return tuple(
            self.point.value_type(*values[i : i + width]) for i in range(0, len(values), width)
        )

    def format_xml(self, value: object, property_id: str, prop: PropertyMetadata) -> str:
        kind = self.point.value_type
        if not isinstance(value, tuple):
            raise encode_error(property_id, prop, f"expected a tuple of {kind.__name__} values")
        encoded: list[str] = []
        for point in cast(tuple[object, ...], value):
            if not isinstance(point, kind):
                raise encode_error(property_id, prop, f"expected only {kind.__name__} values")
            encoded.append(self.point.format_xml(point, property_id, prop))
        return " ".join(encoded)


CURVE_2D = CurvePointsCodec(POINT_2D, "expected an even number of 2D components")
CURVE_3D = CurvePointsCodec(POINT_3D, "expected a multiple of three 3D components")
