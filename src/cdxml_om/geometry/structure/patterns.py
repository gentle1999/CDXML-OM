"""Fixed point tie-breaking and quarter-wave paths on a bond."""

from __future__ import annotations

from collections.abc import Iterator

from ..paths import Cubic, Path
from ..primitives import Vec, grid_units

UNITS_PER_POINT = 1 << 16


def fixed(points: float) -> int:
    """Use native 16.16 precision only for decisions at interval boundaries."""
    return int(grid_units(points, 1 / UNITS_PER_POINT))


def _twips(point: Vec) -> Vec:
    return Vec(fixed(point.x), fixed(point.y)) * (20 / UNITS_PER_POINT)


def _wave_intervals(a: Vec, b: Vec, pitch: float) -> Iterator[tuple[Vec, Vec]]:
    """Emit only complete quarter-waves, including a possible final crest."""
    # Native coordinates start in 16.16 points. Advancing in twips matters
    # for ties: the last step can pass the end by a fraction of a twip.
    p, end = _twips(a), _twips(b)
    axis = end - p
    span = axis.length
    if span == 0:
        return
    length = span / 20
    quarters = span / (10 * fixed(pitch) / UNITS_PER_POINT)
    # Preserve a whole number of half-waves to within half a twip.
    # Otherwise compress the pattern by adding a quarter-wave.
    if abs(length - round(length / pitch) * pitch) > 0.025:
        quarters += 1
    quarters = max(1.0, min(2048.0, quarters))
    step = Vec(axis.x / quarters, axis.y / quarters)
    for _ in range(2048):
        q = p + step
        if (q - end).dot(axis) > 0:
            break
        yield p * 0.05, q * 0.05
        p = q


def wavy_bond(a: Vec, b: Vec, bold: float) -> Path:
    """Draw successive quarter ellipses along the visible part of a bond."""
    pitch = max(0.1, bold)
    normal = (b - a).unit().right() * (pitch / 2)
    parts: list[Cubic] = []
    k = 0.552  # Tangent control length of a cubic quarter circle.
    for i, (p, q) in enumerate(_wave_intervals(a, b, pitch)):
        step = q - p
        rise = normal if i % 4 < 2 else normal * -1
        if i % 2:
            parts.append(Cubic(p + rise + step * k, q + rise * k, q))
        else:
            parts.append(Cubic(p + rise * k, q + rise - step * k, q + rise))
    return Path(a, tuple(parts))
