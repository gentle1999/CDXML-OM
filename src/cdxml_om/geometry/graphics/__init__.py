"""Object geometry in document coordinates."""

from __future__ import annotations

from typing import TypeAlias

from cdxml_om._generated.enums import GraphicType
from cdxml_om._generated.models import Arrow, Curve, Graphic

from ..style import DrawingStyle
from .arrows import arrow_geometry
from .curves import curve_geometry
from .shapes import Bracket, Shape, shape_geometry
from .strokes import Drawing
from .symbols import Symbol


def stroke_geometry(item: Arrow | Curve | Graphic, style: DrawingStyle) -> Drawing:
    """Resolve centerlines, heads and their common frame in document coordinates."""
    return curve_geometry(item, style) if isinstance(item, Curve) else arrow_geometry(item, style)


Mark: TypeAlias = Drawing | Shape | Symbol | Bracket


def graphic_geometry(item: Arrow | Curve | Graphic, style: DrawingStyle) -> Mark | None:
    if not isinstance(item, Graphic) or item.graphic_type in (GraphicType.LINE, GraphicType.ARC):
        return stroke_geometry(item, style)
    shape = shape_geometry(item, style)
    if shape is None:
        if style.coords.box(item) is None:
            style.issue(item, "graphic has no bounds")
        elif item.graphic_type is GraphicType.SYMBOL:
            style.issue(item, f"unsupported symbol {item.symbol_type}")
        else:
            style.issue(item, f"unsupported graphic type {item.graphic_type}")
    return shape
