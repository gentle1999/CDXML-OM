"""The same arrowhead outlines contribute to CDXML bounds and drawn paths."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om._generated.enums import ArrowheadSide as Side
from cdxml_om._generated.enums import ArrowheadType

from ..paths import Cubic, Path
from ..primitives import Vec


def dative_span(width: float) -> float:
    """Preferred minimum exposed length for an arrow with a discernible shaft."""
    return 5 * width


@dataclass(frozen=True, slots=True)
class Head:
    outline: Path
    points: tuple[Vec, ...]
    kind: ArrowheadType | None
    curved: bool = False


@dataclass(frozen=True, slots=True)
class Arrowhead:
    length: float
    center: float
    half_width: float
    kind: ArrowheadType | None = None

    @classmethod
    def dative(cls, width: float, span: float) -> Arrowhead:
        """Fit the head to the visible bond after both atom labels are cleared."""
        length = min(10 * width, 2 * span / 3)
        return cls(length, length * 7 / 8, length / 4)

    @classmethod
    def scaled(
        cls,
        width: float,
        length: float | None,
        center: float | None = None,
        half_width: float | None = None,
        kind: ArrowheadType | None = None,
    ) -> Arrowhead:
        # CDXML arrow dimensions use hundredths of the stroke width.
        size = length if length is not None else 1000
        return cls(
            size * width / 100,
            (center or size * 0.875) * width / 100,
            (half_width or size / 4) * width / 100,
            kind,
        )

    def place(self, tip: Vec, direction: Vec, side: Side | None) -> Head | None:
        if side not in (Side.FULL, Side.HALF_LEFT, Side.HALF_RIGHT) or self.length <= 0:
            return None
        base = tip - direction * self.length
        middle = tip - direction * self.center
        offset = direction.right() * self.half_width
        points = [tip]
        if side != Side.HALF_RIGHT:
            points.insert(0, base - offset)
        if side != Side.HALF_LEFT:
            points.append(base + offset)

        if self.kind is ArrowheadType.ANGLE:
            return Head(Path(points[0], tuple(points[1:])), tuple(points), self.kind)
        curved = (
            self.kind is ArrowheadType.SOLID and side is Side.FULL and self.center < self.length
        )
        rear: tuple[Vec | Cubic, ...]
        if curved:
            bend = offset * (self.center / self.length / 2)
            rear = (
                Cubic(base + offset, middle + bend, middle),
                Cubic(middle - bend, base - offset, base - offset),
            )
        else:
            rear = (middle,)
        outline = Path(points[0], (*points[1:], *rear), closed=True)
        return Head(outline, (*points, middle), self.kind, curved)
