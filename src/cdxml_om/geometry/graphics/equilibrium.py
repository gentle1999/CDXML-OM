"""Paired straight reaction arrows with solid half heads."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om._generated.enums import ArrowheadSide as Side
from cdxml_om.geometry.primitives import Vec, bounds

from ..paths import Cubic, Line, Path
from .heads import Arrowhead, Head
from .strokes import Drawing, Stroke


@dataclass(frozen=True, slots=True)
class Equilibrium:
    tail: Vec
    head: Vec
    spacing: float
    side: Side
    arrowhead: Arrowhead
    ratio: float

    def _insets(
        self, length: float, center: float, *, left: bool, forward: bool
    ) -> tuple[float, float]:
        """Distances from the two handles to the butt and the tip, respectively."""
        if self.ratio == 1:
            # Only the tip projects beyond its handle on an equal pair.
            return 0.0, -self.spacing / 2
        if left != (self.ratio < 1):
            return 0.0, 0.0

        # ChemDraw shortens the left shaft below 100% and the right above it.
        # On the right, the butt is inset from the remaining shaft length
        # after placing the forward head (including its own inset, if short).
        fraction = self.ratio if left else 1 / self.ratio
        inset = (1 - fraction) / 2
        tip = (length - center) * inset
        if left:
            return length * inset, tip
        return (length - center - (tip if forward else 0)) * inset, tip

    def geometry(self, width: float, dash: float | None) -> Drawing:
        strokes: list[Stroke] = []
        axis = self.head - self.tail
        direction = axis.unit()
        length = axis.length
        # ChemDraw scales all three head dimensions together on short arrows.
        scale = min(1.0, 2 * length / (3 * self.arrowhead.length))
        depth = self.arrowhead.length * scale
        center = self.arrowhead.center * scale
        span = self.arrowhead.half_width * scale
        bend = span * (self.arrowhead.center / self.arrowhead.length) / 2
        points: list[Vec] = []
        for forward in (True, False):
            along = direction if forward else direction * -1
            # Left and right are relative to the original Tail3D -> Head3D axis.
            left = forward == (self.side == Side.HALF_LEFT)
            out = direction.right() * (-1 if left else 1)
            offset = out * (self.spacing / 2)
            back, front = self._insets(length, center, left=left, forward=forward)
            start = (self.tail if forward else self.head) + offset + along * back
            end = (self.head if forward else self.tail) + offset - along * front

            join = end - along * center
            from_head = self.side == Side.HALF_LEFT
            shaft = Line(join, start) if dash is None or from_head else Line(start, join)

            # The flat edge follows the inner edge of the shaft. The curved
            # return at its root has a tangent normal to the shaft.
            half = out * (width / 2)
            tip, root = end - half, join - half
            wing = end - along * depth + out * span
            control = root + out * bend
            if left:
                control += half
            elif not forward:
                control -= half
            boundary = (start - half, start + half, join + half, tip, root, wing, control)
            points.extend(boundary)
            head = Head(Path(tip, (root, Cubic(control, wing, wing)), closed=True), boundary, None)
            strokes.append(Stroke(shaft, (head,), rounded=dash is not None, under_head=from_head))
        box = bounds(points)
        return Drawing(tuple(strokes), width, box, dash, equilibrium=True, outline=box)
