"""Perspective projection and geometric recognition of complete TB and OH shells."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from math import cos, hypot, isfinite, radians, sin, sqrt, tau
from statistics import median

from .coordinates import Point
from .stereochemistry import StereoClass

# The eye lies on the positive z axis, eight metal–donor radii from the centre.
_DISTANCE = 8.0
_AXIS_ERROR = 2 * sin(radians(0.5))  # chord subtended by a one-degree error


def _inverse_radius(height: float) -> float:
    # For a unit spatial direction and h = z / hypot(x,y), the image radius
    # is hypot(x,y) / (1 - z / D). Only an overall page scale is unknown.
    return hypot(1, height) - height / _DISTANCE


@dataclass(frozen=True, slots=True)
class SpatialProjection:
    """Unit rays on paper and signed z per unit projected bond length."""

    points: tuple[Point, ...]
    ratios: tuple[float, ...]

    def perspective(self) -> tuple[Point, ...]:
        """Project equal-length spatial bonds and normalize the median length."""
        radii = [1 / _inverse_radius(z) for z in self.ratios]
        scale = median(radii)
        return tuple(
            (x * r / scale, y * r / scale) for (x, y), r in zip(self.points, radii, strict=True)
        )

    def face(self, slots: tuple[int, ...], heights: tuple[float, ...]) -> int:
        """Fit one positive scale to every observed depth, including in-plane rays."""
        if not heights:
            return 0
        scale = max(map(abs, heights)) / max(map(abs, self.ratios))
        if scale:
            for face in (1, -1):
                if all(
                    abs(z / scale - face * self.ratios[j]) < 0.01
                    for j, z in zip(slots, heights, strict=True)
                ):
                    return face
        return 0


def camera(shape: StereoClass, elevation: float, azimuth: float) -> SpatialProjection:
    """View the ideal polyhedron from two angles, keeping local site order fixed."""
    pitch, yaw = radians(elevation), radians(azimuth)
    count = 3 if shape is StereoClass.TRIGONAL_BIPYRAMIDAL else 4
    axis = (0.0, cos(pitch), sin(pitch))
    vertices = [axis]
    for j in range(count):
        t = yaw - j * tau / count
        vertices.append((cos(t), -sin(t) * sin(pitch), sin(t) * cos(pitch)))
    vertices.append((0.0, -axis[1], -axis[2]))
    rays: list[Point] = []
    heights: list[float] = []
    for x, y, z in vertices:
        r = hypot(x, y)
        rays.append((x / r, y / r))
        heights.append(z / r)
    return SpatialProjection(tuple(rays), tuple(heights))


def _ring(
    directions: tuple[complex, ...], first: int, last: int, ring: tuple[int, ...]
) -> tuple[float, ...]:
    """Recover z / planar radius up to one global change of face."""
    a, b = directions[first], directions[last]
    if abs(a + b) > _AXIS_ERROR:
        return ()
    axis = (a - b) / abs(a - b)
    relative = [directions[j] / axis for j in ring]
    if any(abs(v.imag) < 0.25 for v in relative):
        return ()
    # In the axial screen frame, an equatorial ray at azimuth t has
    # slope sin(elevation) * tan(t). For either regular ring (three or
    # four sites), the mean product of adjacent tangents equals -1.
    slopes = [v.real / v.imag for v in relative]
    sine2 = -sum(x * slopes[i - 1] for i, x in enumerate(slopes)) / len(slopes)
    if not 0.05 < sine2 < 0.85:
        return ()
    h = sqrt(sine2 / (1 - sine2))
    heights = [0.0] * len(directions)
    heights[first], heights[last] = h, -h
    for j, v in zip(ring, relative, strict=True):
        heights[j] = -v.real / h
    # Reprojecting one axial pair is insufficient. Every spatial ring
    # angle must be 120 degrees (TB) or 90 degrees (OH).
    for i, j in enumerate(ring):
        k = ring[i - 1]
        dot = (directions[j] / directions[k]).real + heights[j] * heights[k]
        dot /= hypot(1, heights[j]) * hypot(1, heights[k])
        if abs(dot - cos(tau / len(ring))) > 0.015:
            return ()
    return tuple(heights)


@dataclass(frozen=True, slots=True)
class PerspectiveFit:
    """Site order and relative depths inferred exclusively from the 2D rays."""

    order: tuple[int, ...]
    ratios: tuple[float, ...]

    def consistent(self, heights: tuple[float, ...]) -> bool:
        if not any(heights):
            return True
        scale = max(map(abs, heights)) / max(map(abs, self.ratios))
        return all(abs(v / scale - h) < 0.01 for v, h in zip(heights, self.ratios, strict=True))


def recognize(angles: tuple[float, ...], radii: tuple[float, ...]) -> Iterator[PerspectiveFit]:
    """Fit both faces without a lookup table of generated camera angles."""
    if len(angles) not in (5, 6) or len(radii) != len(angles):
        return
    if not all(map(isfinite, angles)) or not all(isfinite(r) and r > 0 for r in radii):
        return
    directions = tuple(complex(cos(radians(a)), sin(radians(a))) for a in angles)
    for a, b in combinations(range(len(directions)), 2):
        ring = tuple(
            sorted((j for j in range(len(angles)) if j not in (a, b)), key=angles.__getitem__)
        )
        heights = _ring(directions, a, b, ring)
        if not heights:
            continue
        for face in (1, -1):
            ratios = tuple(face * h for h in heights)
            lengths = [r * _inverse_radius(h) for r, h in zip(radii, ratios, strict=True)]
            if max(lengths) <= 1.01 * min(lengths):
                # The equator is counterclockwise when seen from the near pole.
                order = ring if face > 0 else ring[::-1]
                yield PerspectiveFit((a, *order, b), ratios)
