"""Write measured shapes, symbols and brackets as editable SVG objects."""

from __future__ import annotations

from math import hypot, isfinite, ulp

from lxml import etree

from cdxml_om._generated.enums import GraphicType
from cdxml_om._generated.models import Graphic
from cdxml_om.core.values import RectangleStyle
from cdxml_om.geometry.graphics.shapes import Bracket, Shape
from cdxml_om.geometry.graphics.symbols import Symbol
from cdxml_om.geometry.primitives import Vec

from .._canvas import Canvas
from .._strokes import FixedDashes, GraphicOutline
from .._xml import child, group, line, path, path_data, rotate
from .rectangles import RectangleOutline


def _axis_dimension(center: Vec, radius: float, *, factor: int = 1) -> float:
    """Resolve a decimal SVG tie after measuring a rotated axis by its endpoints."""
    length = factor * radius
    scaled = length * 1_000_000
    if not isfinite(scaled):
        return length
    units = round(scaled)
    lower, digit = divmod(units, 10)
    if digit != 5:
        return length

    def error(origin: float) -> float:
        # Two coordinates projected to twelve decimal places can contribute
        # half a unit each, in addition to cancellation in the subtraction.
        return 1e-12 + ulp(origin) + ulp(abs(origin) + length)

    bound = min(1e-11, factor * hypot(error(center.x), error(center.y)) + ulp(length))
    if abs(length - units / 1_000_000) > bound:
        return length
    # At exactly half a five-decimal SVG unit choose its even neighbour.
    return (lower + lower % 2) / 100_000


def _symbol(item: etree.Element, mark: Symbol, color: str) -> None:
    for dot in mark.circles:
        child(
            item,
            "circle",
            cx=dot.center.x,
            cy=dot.center.y,
            r=dot.radius,
            fill=color if dot.filled else "none",
            stroke=None if dot.filled else color,
            stroke_width=None if dot.filled else mark.width,
        )
    for arm in mark.lines:
        line(item, arm.start, arm.end, color, mark.width)


def _shape(
    canvas: Canvas, item: etree.Element, graphic: Graphic, plan: Shape, color: str
) -> GraphicOutline | None:
    mid, rx, ry = plan.center, plan.rx, plan.ry
    width, dashed, radius = plan.width, plan.dashed, plan.corner
    style = graphic.rectangle_type
    rotate(item, plan.angle, mid)
    if graphic.graphic_type == GraphicType.OVAL:
        if not plan.aligned:
            rx, ry = _axis_dimension(mid, rx), _axis_dimension(mid, ry)
        shape = child(
            item,
            "ellipse",
            cx=mid.x,
            cy=mid.y,
            rx=rx,
            ry=ry,
            stroke=color,
            stroke_width=width,
            fill="none",
        )
    else:
        left, top = mid.x - rx, mid.y - ry
        transform = None
        if dashed:
            # Place the seam itself at the native starting corner. A dash
            # offset alone shifts the error to the last side of the loop.
            # Rounded frames run up the left side, square ones up the right.
            start = Vec(left if radius else mid.x + rx, mid.y + ry)
            transform = f"translate({start}) rotate(-90)"
            if not radius:
                transform += " scale(1 -1)"
            rx, ry = ry, rx
            left = top = 0
        shape = child(
            item,
            "rect",
            x=left,
            y=top,
            width=2 * rx if plan.aligned else _axis_dimension(mid, rx, factor=2),
            height=2 * ry if plan.aligned else _axis_dimension(mid, ry, factor=2),
            rx=radius,
            transform=transform,
            stroke=color,
            stroke_width=width,
            fill=color if isinstance(style, RectangleStyle) and style.filled else "none",
        )
    if dashed:
        canvas.dashes.append(
            FixedDashes(
                shape, graphic.hash_spacing or canvas.style.spacing, corner_radius=radius or 0
            )
        )
    extent = plan.frame
    if not plan.aligned:
        return None
    if (
        graphic.graphic_type == GraphicType.RECTANGLE
        and style in (None, RectangleStyle.PLAIN)
        and not dashed
    ):
        return RectangleOutline(extent, shape, width)
    return GraphicOutline(extent, shape, width, rounded=bool(radius))


def paint_graphic(canvas: Canvas, obj: Graphic, mark: Bracket | Symbol | Shape) -> None:
    item = group(obj)
    color = canvas.style.color(obj, obj.color)
    outline = None
    if isinstance(mark, Bracket):
        path(item, " ".join(path_data(p) for p in mark.paths), color, mark.width)
    elif isinstance(mark, Symbol):
        _symbol(item, mark, color)
    else:
        outline = _shape(canvas, item, obj, mark, color)
    canvas.paint(item, mark.frame, obj.z, alpha=obj.alpha, outline=outline)
