"""Resolve cubic Bézier strokes, their extrema and their two optional decorations."""

from __future__ import annotations

from cdxml_om._generated.enums import FillType, LineType
from cdxml_om._generated.models import Curve
from cdxml_om.core.errors import CodecError

from ..paths import Cubic, Path
from ..primitives import bounds, expand
from ..style import DrawingStyle
from .heads import Arrowhead
from .strokes import Drawing, Stroke


def curve_geometry(curve: Curve, style: DrawingStyle) -> Drawing:
    points = style.coords.curve(curve)
    if len(points) < 6 or len(points) % 3:
        raise CodecError("expected at least two handle-anchor-handle triples")
    start = points[1]
    segments: list[Cubic] = []
    # Each segment includes the outgoing and incoming handles. Neither handle
    # is necessarily reached by the painted curve.
    chain = points + points[:2] if curve.closed and points[-2] != start else points
    for i in range(1, len(chain) - 3, 3):
        _, b, c, end = chain[i : i + 4]
        segment = Cubic(b, c, end)
        segments.append(segment)
    width = curve.line_width or style.line_width
    if curve.line_type == LineType.BOLD:
        width = curve.bold_width or style.bold_width
    shape = Path(start, tuple(segments), closed=bool(curve.closed))
    dash = (curve.hash_spacing or style.spacing) if curve.line_type is LineType.DASHED else None
    head = Arrowhead.scaled(
        width, curve.head_size, curve.head_center_size, curve.head_width, curve.arrowhead_type
    )
    heads = tuple(
        h
        for h in (
            head.place(points[-2], (points[-2] - points[-3]).unit(), curve.arrowhead_head),
            head.place(points[1], (points[1] - points[2]).unit(), curve.arrowhead_tail),
        )
        if h is not None
    )
    extent = [*shape.vertices(), *(p for h in heads for p in h.points)]
    box = expand(bounds(extent), width / 2)
    return Drawing(
        (Stroke(shape, heads),),
        width,
        box,
        dash,
        filled=curve.fill_type is FillType.SOLID,
        outline=None if heads else box,
        rounded=True,
    )
