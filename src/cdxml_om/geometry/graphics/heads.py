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
    solid: SolidTip | None = None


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

    def fitted(self, length: float) -> Arrowhead:
        """Leave at least a third of a straight shaft clear of its head."""
        if self.length <= 2 * length / 3:
            return self
        scale = 2 * length / (3 * self.length)
        return Arrowhead(
            self.length * scale, self.center * scale, self.half_width * scale, self.kind
        )

    def half(self, end: Vec, along: Vec, out: Vec, width: float, *, bend_offset: float) -> Head:
        """A half head shares its flat edge with the inside edge of the shaft."""
        return SolidTip(self, end, along, out, bend_offset).draw(width)

    def place(self, tip: Vec, direction: Vec, side: Side | None) -> Head | None:
        if side not in (Side.FULL, Side.HALF_LEFT, Side.HALF_RIGHT) or self.length <= 0:
            return None
        if self.kind is ArrowheadType.SOLID and side is Side.FULL and self.center < self.length:
            return SolidTip(self, tip, direction).draw()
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
        outline = Path(points[0], (*points[1:], middle), closed=True)
        return Head(outline, (*points, middle), self.kind)


@dataclass(frozen=True, slots=True)
class SolidTip:
    """Keep the parameters of a curved-back head for the native export grid."""

    size: Arrowhead
    end: Vec
    along: Vec
    out: Vec | None = None
    bend_offset: float = 0

    def draw(self, width: float = 0, *, overhang: Vec | None = None) -> Head:
        base = self.end - self.along * self.size.length
        middle = self.end - self.along * self.size.center
        ratio = self.size.center / self.size.length / 2

        def wing(direction: Vec) -> Vec:
            extra = max(0, overhang.dot(direction)) if overhang else 0
            return direction * (self.size.half_width + extra)

        if self.out is not None:
            half = self.out * (width / 2)
            tip, root = self.end - half, middle - half
            offset = wing(self.out)
            corner = base + offset
            control = root + offset * ratio + half * self.bend_offset
            path = Path(tip, (root, Cubic(control, corner, corner)), closed=True)
            return Head(path, (tip, root, corner, control), self.size.kind, self)

        right = wing(self.along.right())
        left = wing(self.along.right() * -1)
        a, b = base + left, base + right
        path = Path(
            a,
            (
                self.end,
                b,
                Cubic(b, middle + right * ratio, middle),
                Cubic(middle + left * ratio, a, a),
            ),
            closed=True,
        )
        return Head(path, (a, self.end, b, middle), self.size.kind, self)
