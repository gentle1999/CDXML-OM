"""Centerlines, decorations and pen extents for directed strokes and curves."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import copysign

from cdxml_om.core.geometry import BoundingBox

from ..paths import Line, Path
from ..primitives import Vec, grid_units
from .heads import Head


@dataclass(frozen=True, slots=True)
class Stroke:
    shape: Line | Path
    heads: tuple[Head, ...] = ()
    rounded: bool = False
    under_head: bool = False

    def on_grid(
        self, axis: Vec, pen: float, pixel: float, offset: Vec | None, *, dashed: bool
    ) -> Stroke:
        """Fit a straight shaft to its solid heads without changing the layout bounds."""
        assert isinstance(self.shape, Line)
        start, end = self.shape.start, self.shape.end
        heads: list[Head] = []
        for head in self.heads:
            tip = head.solid
            if tip is None:
                heads.append(head)
                continue
            # A horizontal head includes the top scanline, a vertical one
            # the left column. The other end uses the same local wing.
            extra = Vec(0, 0)
            if not axis.y:
                extra = Vec(0, -pixel)
            elif not axis.x:
                extra = Vec(-pixel, 0)
            if axis.dot(tip.along) < 0:
                extra *= -1
            heads.append(tip.draw(pen, overhang=extra))
            if not dashed:
                # Overlap the notch by a pixel without projecting past a short tip.
                overlap = tip.along * min(pixel, tip.size.center / 2)
                if (end - start).dot(tip.along) > 0:
                    end += overlap
                else:
                    start += overlap
        shape: Line | Path = Line(start, end)
        if offset is not None:
            shape = Path(start - offset, (end - offset, end + offset, start + offset), closed=True)
        return replace(self, shape=shape, heads=tuple(heads))


def _projected_offset(axis: Vec, width: float, pixel: float) -> Vec:
    # ChemDraw rounds the two components of the entire cross-section,
    # then distributes half to each side of the centreline.
    def component(value: float) -> float:
        units = grid_units(abs(value), pixel)
        return copysign(int(units + 0.5) * pixel / 2, value)

    normal = axis.unit().right() * width
    offset = Vec(component(normal.x), component(normal.y))
    # A subpixel pen must still leave visible ink.
    return offset if offset.length else normal * 0.5


@dataclass(frozen=True, slots=True)
class Drawing:
    strokes: tuple[Stroke, ...]
    width: float
    frame: BoundingBox
    dash: float | None = None
    filled: bool = False
    equilibrium: bool = False
    outline: BoundingBox | None = None
    rounded: bool = False
    endpoints: Line | None = None

    def straight_grid(self, pixel: float, pen: float) -> Drawing:
        """Resolve the ink of straight diagram rules and arrows for a fixed export."""
        if self.endpoints is None or not all(isinstance(s.shape, Line) for s in self.strokes):
            return self
        axis = self.endpoints.end - self.endpoints.start
        offset = None
        if axis.x and axis.y:
            pen = self.width
            if self.dash is None:
                offset = _projected_offset(axis, pen, pixel)
        return replace(
            self,
            strokes=tuple(
                s.on_grid(axis, pen, pixel, offset, dashed=self.dash is not None)
                for s in self.strokes
            ),
            width=0 if offset is not None else pen,
            filled=offset is not None or self.filled,
        )
