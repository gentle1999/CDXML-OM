"""Resolve cubic Bézier strokes, their extrema and their two optional decorations."""

from __future__ import annotations

from cdxml_om._generated.enums import ArrowheadSide, FillType, LineType
from cdxml_om._generated.models import Curve
from cdxml_om.core.errors import CodecError

from ..paths import Cubic, Path
from ..primitives import Vec, bounds, expand
from ..style import DrawingStyle
from .heads import Head
from .strokes import Drawing, Stroke


def curve_fill(curve: Curve) -> FillType | None:
    """Older drawings may encode the fill as bits in the curve type."""
    flags = curve.curve_type or 0
    if flags & 256:
        return FillType.SHADED
    if flags & 128:
        return FillType.SOLID
    return curve.fill_type


def _curve_head(
    anchor: Vec,
    outer: Vec,
    inner: Vec,
    opposite: Vec,
    side: ArrowheadSide | None,
    flags: int,
    width: float,
) -> Head | None:
    """A Bézier's outer handle points from the notch toward the tip."""
    if side is None or side == ArrowheadSide.UNSPECIFIED:
        if flags & 8:
            side = ArrowheadSide.FULL
        elif flags & 32:
            side = ArrowheadSide.HALF_LEFT
        else:
            return None
    if side == ArrowheadSide.VALUE_NONE:
        return None
    # Collapsed handles are common in straight or hand-edited segments.
    axis = outer - anchor if outer != anchor else anchor - inner
    if not axis.length:
        axis = anchor - opposite
    if not axis.length:
        return None
    # Curve heads scale with the actual pen, including Bold. The head-size
    # controls of a standalone Arrow do not determine this polygon.
    along = axis.unit() * width
    normal = along.right()
    base = anchor - along * 1.25
    tip = anchor + along * 6.75
    points: tuple[Vec, ...]
    if side == ArrowheadSide.FULL:
        points = (base + normal * 2.5, anchor, base - normal * 2.5, tip)
    else:
        out = normal * (-1 if side == ArrowheadSide.HALF_LEFT else 1)
        shift = out * (5 / 12)
        points = (anchor - shift, base + out * 2.5, tip - shift)
    return Head(Path(points[0], points[1:], closed=True), points, None)


def curve_geometry(curve: Curve, style: DrawingStyle) -> Drawing:
    points = style.coords.curve(curve)
    if len(points) < 6 or len(points) % 3:
        raise CodecError("expected at least two handle-anchor-handle triples")
    flags = curve.curve_type or 0
    closed = curve.closed if curve.is_explicit(Curve.closed) else bool(flags & 1)
    start = points[1]
    segments: list[Cubic] = []
    # Each segment includes the outgoing and incoming handles. Neither handle
    # is necessarily reached by the painted curve.
    chain = points + points[:2] if closed and points[-2] != start else points
    for i in range(1, len(chain) - 3, 3):
        _, b, c, end = chain[i : i + 4]
        segment = Cubic(b, c, end)
        segments.append(segment)
    shape = Path(start, tuple(segments), closed=closed)
    bold = curve.line_type in (LineType.BOLD, LineType.DASHED_BOLD)
    dashed = curve.line_type in (LineType.DASHED, LineType.DASHED_BOLD)
    if curve.line_type is None:
        bold, dashed = bool(flags & 4), bool(flags & 2)
    width = curve.line_width or style.line_width
    if bold:
        width = curve.bold_width or style.bold_width
    heads = tuple(
        h
        for h in (
            _curve_head(
                points[-2], points[-1], points[-3], points[-5], curve.arrowhead_head, flags, width
            ),
            _curve_head(
                start, points[0], points[2], points[4], curve.arrowhead_tail, flags >> 1, width
            ),
        )
        if h is not None
    )
    fill = curve_fill(curve)
    dash = None
    if fill is FillType.SOLID and not heads:
        # The fill itself is the silhouette, even when the saved pen is
        # bold or dashed. An extra outline covers fine detail underneath.
        width = 0.0
    elif fill is FillType.SHADED and not heads:
        width = 0.24  # hairline, resolved against the target grid at export
    elif dashed:
        dash = curve.hash_spacing or style.spacing
    extent = [*shape.vertices(), *(p for h in heads for p in h.points)]
    box = expand(bounds(extent), width / 2)
    return Drawing(
        (Stroke(shape, heads),),
        width,
        box,
        dash,
        filled=fill is FillType.SOLID,
        outline=None if heads else box,
        rounded=True,
    )
