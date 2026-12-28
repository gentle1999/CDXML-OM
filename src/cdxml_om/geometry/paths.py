"""Numeric line and path segments. Backends decide how to encode them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from math import ceil, copysign, sqrt

from cdxml_om.core.geometry import BoundingBox

from .primitives import Vec, bounds, corners, grid_units


@dataclass(frozen=True, slots=True)
class Line:
    start: Vec
    end: Vec


@dataclass(frozen=True, slots=True)
class Quadratic:
    control: Vec
    end: Vec
    smooth: bool = False

    def extrema(self, start: Vec) -> Iterator[Vec]:
        yield self.end
        a, b, c = start, self.control, self.end
        for p, q, r in ((a.x, b.x, c.x), (a.y, b.y, c.y)):
            divisor = p - 2 * q + r
            if divisor and 0 < (t := (p - q) / divisor) < 1:
                u = 1 - t
                yield a * (u * u) + b * (2 * u * t) + c * (t * t)


@dataclass(frozen=True, slots=True)
class Cubic:
    first: Vec
    second: Vec
    end: Vec

    def extrema(self, start: Vec) -> Iterator[Vec]:
        """Points reached on this segment other than the starting point."""
        a, b, c, d = start, self.first, self.second, self.end
        yield d
        for t in (*_turns(a.x, b.x, c.x, d.x), *_turns(a.y, b.y, c.y, d.y)):
            if 0 < t < 1:
                u = 1 - t
                yield a * u**3 + b * (3 * u**2 * t) + c * (3 * u * t**2) + d * t**3


@dataclass(frozen=True, slots=True)
class Elliptical:
    rx: float
    ry: float
    rotation: float
    large: bool
    clockwise: bool
    end: Vec
    box: BoundingBox


@dataclass(frozen=True, slots=True)
class Path:
    start: Vec
    segments: tuple[Vec | Cubic | Quadratic | Elliptical, ...]
    closed: bool = False

    def vertices(self) -> Iterator[Vec]:
        """Points defining the range of the path, including interior extrema."""
        previous = self.start
        yield previous
        for segment in self.segments:
            if isinstance(segment, Vec):
                yield segment
                previous = segment
            else:
                if isinstance(segment, Elliptical):
                    yield from corners(segment.box)
                else:
                    yield from segment.extrema(previous)
                previous = segment.end

    @property
    def box(self) -> BoundingBox:
        return bounds(self.vertices())


def _turns(a: float, b: float, c: float, d: float) -> Iterator[float]:
    """Roots of one component of the cubic derivative, divided by three."""
    quadratic = d - a + 3 * (b - c)
    linear = 2 * (a - 2 * b + c)
    constant = b - a
    if not quadratic:
        if linear:
            yield -constant / linear
        return
    discriminant = linear**2 - 4 * quadratic * constant
    if discriminant > 0:
        # Recover the smaller root from the product of both roots. Direct
        # subtraction loses it when the derivative is nearly linear.
        q = -0.5 * (linear + copysign(sqrt(discriminant), linear))
        yield q / quadratic
        yield constant / q


def wave(a: Vec, b: Vec, spacing: float, height: float, *, tapered: bool = False) -> Path:
    axis = b - a
    n = max(2, min(1024, ceil(grid_units(axis.length, max(0.1, spacing)))))
    step = axis * (1 / n)
    normal = axis.unit().right()
    parts: list[Quadratic] = []
    for i in range(n):
        factor = (i + 0.5) / n if tapered else 1
        offset = normal * (2 * height * factor * (-1 if i % 2 else 1))
        parts.append(Quadratic(a + step * (i + 0.5) + offset, a + step * (i + 1)))
    return Path(a, tuple(parts))
