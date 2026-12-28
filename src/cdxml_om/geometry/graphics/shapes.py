"""Directed bracket handles, legacy symbol marks and principal axes of shapes."""

from __future__ import annotations

import math
from dataclasses import dataclass

from cdxml_om._generated.enums import BracketType, GraphicType, LineType
from cdxml_om._generated.models import Graphic
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.values import RectangleStyle

from ..coordinates import Axes
from ..paths import Path, Quadratic
from ..primitives import Vec, bounds, corners, expand, rounded
from ..style import DrawingStyle
from .symbols import Symbol, symbol_geometry


@dataclass(frozen=True, slots=True)
class Bracket:
    paths: tuple[Path, ...]
    width: float
    frame: BoundingBox


@dataclass(frozen=True, slots=True)
class Shape:
    center: Vec
    rx: float
    ry: float
    angle: float
    aligned: bool
    dashed: bool
    corner: float | None
    width: float
    box: BoundingBox
    frame: BoundingBox


def _bracket(graphic: Graphic, a: Vec, b: Vec, width: float) -> Bracket:
    # Endpoint order carries the handedness of an individual bracket.
    axis = b - a
    if graphic.bracket_type == BracketType.SQUARE:
        # ChemDraw 25.5 normalizes LipSize to 60 on import. Its square arms
        # scale with shaft length (10 pt → 0.75 pt, 50 pt → 3.635 pt).
        lip = axis.unit().right() * ((axis.length + 0.4) * 0.75 / 10.4)
        # Independent butt caps leave the outer corner squares unpainted.

        paths = (Path(a + lip, (a,)), Path(a, (b,)), Path(b, (b + lip,)))
        return Bracket(paths, width, expand(bounds((a, b, a + lip, b + lip)), width / 2))
    lip = axis.unit().right() * ((graphic.lip_size or 60) / 10)
    mid = (a + b) * 0.5
    if graphic.bracket_type is BracketType.ROUND:
        path = Path(a + lip, (Quadratic(mid - lip, b + lip),))
    elif graphic.bracket_type is BracketType.CURLY:
        first, last = a * 0.75 + b * 0.25, b * 0.75 + a * 0.25
        path = Path(
            a + lip,
            (
                Quadratic(a, first),
                Quadratic(first * 2 - a, mid - lip, smooth=True),
                Quadratic(mid, last),
                Quadratic(last * 2 - mid, b + lip, smooth=True),
            ),
        )
    else:
        path = Path(a + lip, (a, b, b + lip))
    return Bracket((path,), width, expand(bounds((a, b, a + lip, b + lip, mid - lip)), width / 2))


def _rounded_corners(shift: Vec, drx: float, dry: float) -> bool:
    return shift.length < 0.008 and abs(drx) < 0.006 and abs(dry) < 0.006


def rectangle_residual(axes: Axes, box: BoundingBox) -> tuple[BoundingBox, BoundingBox] | None:
    """Recover independent corner rounding in page units, even after a turn."""
    saved = bounds(corners(box))
    if saved.left == saved.right or saved.top == saved.bottom:
        return None
    measured = axes.perpendicular().box
    if rounded(saved, 10) == rounded(measured, 10):
        return None
    a, b = corners(saved)
    u, v = corners(measured)
    shift = (a + b - u - v) * 0.5
    radius = (b - a - v + u) * 0.5
    if _rounded_corners(shift, radius.x, radius.y):
        return saved, measured
    return None


def _shape(graphic: Graphic, box: BoundingBox, width: float, axes: Axes | None) -> Shape:
    deg = 0.0
    p, q = corners(box)
    mid = (p + q) * 0.5
    rx, ry = (q.x - p.x) / 2, (q.y - p.y) / 2
    aligned = True
    if axes:
        origin, x, y = axes.origin, axes.major, axes.minor
        aligned = x.y == y.x == 0
        # For an axis-aligned box the corners are saved directly. Recovering
        # them by reflecting a rounded center can shift an edge by 0.01 pt.
        # A small but nonzero axis can fit entirely inside the corner grid.
        if not (
            aligned
            and rx > 0
            and ry > 0
            and _rounded_corners(origin - mid, rx - x.length, ry - y.length)
        ):
            mid = origin
            rx, ry = x.length, y.length
            oriented = axes.perpendicular()
            box = oriented.ellipse_box if graphic.graphic_type is GraphicType.OVAL else oriented.box
        if x.y:
            deg = math.degrees(math.atan2(x.y, x.x))
    style = graphic.rectangle_type
    dashed = graphic.line_type == LineType.DASHED or (
        isinstance(style, RectangleStyle) and style.dashed
    )

    corner = None
    if (
        graphic.graphic_type is GraphicType.RECTANGLE
        and isinstance(style, RectangleStyle)
        and style.rounded
    ):
        corner = min((graphic.corner_radius or 500) * width / 100, rx, ry)
    return Shape(mid, rx, ry, deg, aligned, dashed, corner, width, box, expand(box, width / 2))


def shape_geometry(obj: Graphic, style: DrawingStyle) -> Shape | Bracket | Symbol | None:
    box = style.coords.box(obj)
    axes = (
        style.coords.axes(obj)
        if obj.graphic_type in (GraphicType.OVAL, GraphicType.RECTANGLE)
        else None
    )
    if box is None and axes is not None:
        box = axes.perpendicular().box
    if not box:
        return None
    a, b = corners(box)
    width = obj.line_width or style.line_width
    if obj.line_type is LineType.BOLD:
        width = obj.bold_width or style.bold_width
    if obj.graphic_type is GraphicType.BRACKET:
        return _bracket(obj, a, b, width)
    if obj.graphic_type is GraphicType.SYMBOL:
        return symbol_geometry(obj.symbol_type, a, b, width)
    if obj.graphic_type in (GraphicType.OVAL, GraphicType.RECTANGLE):
        return _shape(obj, bounds((a, b)), width, axes)
    return None
