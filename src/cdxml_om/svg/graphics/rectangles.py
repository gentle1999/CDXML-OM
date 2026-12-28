"""Joins of plain rectangle strokes on a confirmed native export grid."""

from __future__ import annotations

from math import ceil

from cdxml_om.geometry.primitives import Vec, expand

from .._strokes import GraphicOutline
from .._xml import path

# Fractions of the pen radius measured on 600 and 800 dpi rectangle grids.
# The join repeats every half pixel after snapping both endpoints upward
# to sixteenths of a pixel. Snapping just the length loses the position.
_REACH = (0.0, 0.625, 0.9375, 0.375, 0.8125, 1.0, 0.375, 0.8125)


def _reach(end: float, span: float, following: float) -> float:
    """Estimate the clipped tip in units of the stroke radius."""
    # Each side is a cubic with coincident endpoint controls. Only the
    # middle subdivision range produces a visible overrun on a negative axis.
    if not 256 < span < 1023 or following <= 0:
        return 0
    # The next side's first flattened segment determines the corner angle.
    # Halving the step near a zero tangent quarters the segment length.
    while following <= 256:
        following *= 4
    steps = ceil(16 * (end + span) - 1e-8) - ceil(16 * end - 1e-8)
    return _REACH[steps % 8] * min(1, 448 / following)


def _corner(p: Vec, incoming: Vec, radius: float, reach: float) -> str:
    """Complete the outside of a round join with one clipped miter."""
    n = incoming.right()
    outer = p + (incoming + n) * radius
    vertices = [p, p + n * radius]
    if reach:
        size = radius * reach
        tip = outer + incoming * size
        # A short flat followed by the 45-degree bevel at the end of the tip.
        bevel = n * (size * 5 / 8)
        vertices.extend((tip, tip - bevel, outer - bevel - n * size))
    else:
        vertices.append(outer)
    vertices.append(p + incoming * radius)
    return "M " + " L ".join(map(str, vertices)) + " Z"


class RectangleOutline(GraphicOutline):
    """Keep the editable rect and complete its corners in the same paint group."""

    __slots__ = ()

    def apply_pen(self, width: float, dpi: int) -> None:
        super().apply_pen(width, dpi)
        rect = self.stroke
        if rect is None or dpi not in (600, 800):
            return
        box = expand(self.ink, -self.width / 2)
        scale = dpi / 72
        w = (box.right - box.left) * scale
        h = (box.bottom - box.top) * scale
        r = width / 2
        # The native trace starts at the bottom right, runs up the right
        # edge, then left. The downward return rounds the bottom left.
        right = _reach(box.top * scale, h, w)
        left = _reach(box.left * scale, w, h)
        if not (right or left) or min(w, h) <= 2 * r * scale:
            return
        rect.set("stroke-linejoin", "round")
        corners = [
            _corner(Vec(box.right, box.top), Vec(0, -1), r, right),
            _corner(Vec(box.left, box.top), Vec(-1, 0), r, left),
            _corner(Vec(box.right, box.bottom), Vec(1, 0), r, 0),
        ]
        if not right:
            corners.append(_corner(Vec(box.left, box.bottom), Vec(0, 1), r, 0))
        item = rect.getparent()
        assert item is not None
        path(item, " ".join(corners), "none", 0, fill=rect.attrib["stroke"])
