"""Resolve molecular dimensions and resource overrides in the owning local axes."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose
from typing import NamedTuple, TypeVar

from cdxml_om._generated.models import Bond, CDXMLRoot, Font, Node, Text
from cdxml_om.core.fields import FieldDescriptor
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.style import BondPen as NativePen
from cdxml_om.geometry.style import scaled_length

from ...chemistry import TypeStyle
from ...coordinates import Point, Unit
from ...pens import BondPen
from ...style import RGB
from ..context import Projection, points, pt
from ..readers import optional

T = TypeVar("T")


def explicit(item: CDXMLElement, field: FieldDescriptor[T]) -> T | None:
    """An omitted override continues to inherit, even when it has a schema default."""
    if not item.is_explicit(field):
        return None
    return optional(lambda: field.__get__(item))


def name(font: Font | None) -> str | None:
    return font.name if font is not None else None


@dataclass(frozen=True, slots=True)
class Scale:
    ctx: Projection
    zoom: float

    def length(self, value: float | None) -> float | None:
        return Unit.PT.convert(value, Unit.CM) / self.zoom if value is not None else None

    def points(self, value: float | None) -> float | None:
        return pt(value * self.zoom) if value is not None else None

    def offset(self, point: Point, origin: Point) -> Point:
        return (
            Unit.PT.convert(point[0] - origin[0], Unit.CM) / self.zoom,
            Unit.PT.convert(point[1] - origin[1], Unit.CM) / self.zoom,
        )

    def point(self, offset: Point, origin: Point) -> Point:
        # Round the composed position once. Rounding the offset first can leave
        # a label edge and a bond contact on opposite sides of a raster cutoff.
        return (
            points(origin[0] + Unit.CM.convert(offset[0] * self.zoom, Unit.PT)),
            points(origin[1] + Unit.CM.convert(offset[1] * self.zoom, Unit.PT)),
        )

    def color(self, index: int | None) -> RGB | None:
        return self.ctx.palette(index) if index is not None else None

    def index(self, color: RGB | None) -> int | None:
        return self.ctx.color(color) if color is not None else None

    def font(self, style: TypeStyle) -> int | None:
        return self.ctx.font(style.font) if style.font is not None else None

    def label(self, item: Node | Bond | Text) -> TypeStyle:
        return TypeStyle(
            font=optional(lambda: name(item.label_font_resource)),
            size_cm=self.length(item.label_size),
            face=item.label_face,
            color=self.color(item.label_color) if isinstance(item, Text) else None,
        )


def read_pen(link: Bond, zoom: float) -> BondPen:
    """Recover each override in the coordinate system which owns this edge."""

    def local(value: float | None) -> float | None:
        return None if value is None else Unit.PT.convert(value, Unit.CM) / zoom

    return BondPen(
        line_cm=local(link.line_width),
        bold_cm=local(link.bold_width),
        margin_cm=local(link.margin_width),
        spacing_cm=local(link.hash_spacing),
        inherited_zoom=zoom,
    )


class _PenValues(NamedTuple):
    line_width: float | None
    bold_width: float | None
    margin_width: float | None
    hash_spacing: float | None


def pen_values(root: CDXMLRoot, zoom: float, pen: BondPen) -> _PenValues:
    """Derive the complete target without using an earlier projected width."""
    factor = zoom / pen.inherited_zoom
    defaults = None if isclose(factor, 1, rel_tol=2e-15) else NativePen.scaled(root, factor)

    def target(cm: float | None, inherited: float | None) -> float | None:
        if cm is None:
            return inherited
        return scaled_length(Unit.CM.convert(cm, Unit.PT), zoom)

    return _PenValues(
        line_width=target(pen.line_cm, defaults.line if defaults else None),
        bold_width=target(pen.bold_cm, defaults.bold if defaults else None),
        margin_width=target(pen.margin_cm, defaults.margin if defaults else None),
        hash_spacing=target(pen.spacing_cm, defaults.spacing if defaults else None),
    )
