"""Normalize the channels of free drawings and owned decorations, including curves in 3D."""

from __future__ import annotations

from enum import Enum
from typing import cast

from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.geometry.coordinates.bindings import ANGLE, ROTATION_UNITS_PER_DEGREE, Binding, Role

from ...appearance import Ink, Length, Typeface
from ...coordinates import ORIGIN, Point
from ...parts import Angle, Corners, Parameter, Path, Vertex
from ..appearance import cm, parameter
from ..context import Projection, points, pt

_LENGTHS = {
    "line_width",
    "bold_width",
    "margin_width",
    "hash_spacing",
    "caption_size",
    "bond_length",
    "bond_spacing_abs",
    "pane_height",
    "header_position",
    "footer_position",
}


def _vertex(p: Point2D | Point3D, origin: Point) -> Vertex:
    x, y = origin
    return Vertex(cm(p.x - x), cm(p.y - y), cm(p.z) if isinstance(p, Point3D) else None)


def local(value: object, origin: Point, name: str, binding: Binding | None) -> Parameter | None:
    if binding is not None:
        role = binding.default_role
        if role in (Role.SETTINGS, Role.OFFSET):
            origin = ORIGIN
        if binding is ANGLE and isinstance(value, (int, float)):
            return Angle(value / ROTATION_UNITS_PER_DEGREE)
        if role is Role.DIMENSION and isinstance(value, (int, float)):
            return Length(cm(value))
    if isinstance(value, (Point2D, Point3D)):
        return _vertex(value, origin)
    if isinstance(value, BoundingBox):
        return Corners(
            _vertex(Point2D(value.left, value.top), origin),
            _vertex(Point2D(value.right, value.bottom), origin),
        )
    if isinstance(value, tuple):
        if value and isinstance(value[0], (Point2D, Point3D)):
            return Path(
                tuple(_vertex(p, origin) for p in cast(tuple[Point2D | Point3D, ...], value))
            )
        if all(isinstance(v, (int, float)) for v in cast(tuple[object, ...], value)):
            return cast(tuple[float, ...], value)
    if isinstance(value, (int, float)) and name in _LENGTHS:
        return Length(cm(value))
    if isinstance(value, (Enum, int, float, str, bytes)):
        return value
    return None


def _point(v: Vertex, origin: Point) -> Point2D | Point3D:
    x, y = points(origin[0] + pt(v.x_cm)), points(origin[1] + pt(v.y_cm))
    if v.depth_cm is not None:
        return Point3D(x, y, pt(v.depth_cm))
    return Point2D(x, y)


def physical(ctx: Projection, value: Parameter, origin: Point, binding: Binding | None) -> object:
    if binding is not None and binding.default_role in (Role.SETTINGS, Role.OFFSET):
        origin = ORIGIN
    if isinstance(value, Vertex):
        return _point(value, origin)
    if isinstance(value, Corners):
        a, b = _point(value.first, origin), _point(value.last, origin)
        return BoundingBox(a.x, a.y, b.x, b.y)
    if isinstance(value, Path):
        return tuple(_point(p, origin) for p in value.vertices)
    if isinstance(value, Angle):
        return value.degrees * ROTATION_UNITS_PER_DEGREE
    if isinstance(value, (Length, Typeface, Ink)):
        return parameter(ctx, value)
    return value
