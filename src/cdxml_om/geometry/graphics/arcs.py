"""Resolve elliptical arcs and fit arrowheads to the ends of their shafts."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from cdxml_om._generated.enums import ArrowheadSide as Side
from cdxml_om._generated.enums import ArrowheadType
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, bounds

from ..coordinates import Axes
from ..paths import Cubic, Elliptical, Path
from .heads import Arrowhead

_CIRCULAR_TOLERANCE = 0.02


@dataclass(frozen=True, slots=True)
class End:
    join: Vec
    direction: Vec
    head: Arrowhead
    cut: float = 0.0


@dataclass(frozen=True, slots=True)
class Arc:
    center: Vec
    rx: float
    ry: float
    rotation: float
    sweep: float
    single_cubic: bool

    @classmethod
    def between(
        cls,
        start: Vec,
        end: Vec,
        angle: float,
        center: Vec | None,
        major: Vec | None,
        minor: Vec | None,
    ) -> Arc:
        chord = end - start
        angle = math.radians(angle)
        if center is None:
            center = (end + start) * 0.5 - chord.right() * (0.5 / math.tan(angle / 2))
        x_axis = major - center if major else Vec((start - center).length, 0)
        y_axis = minor - center if minor else x_axis.right()
        rotation = math.atan2(x_axis.y, x_axis.x)
        rx, ry = x_axis.length, y_axis.length
        if not rx or not ry:
            raise CodecError("degenerate arrow ellipse")

        # Match SVG endpoint parameterization, even after a handle has moved.
        # The half chord in unit-circle coordinates also determines the sweep.
        delta = chord.rotate(-rotation) * 0.5
        half = Vec(delta.x / rx, delta.y / ry)
        scale = max(1.0, half.length)
        large = abs(angle) > math.pi
        side = 1 if large != (angle < 0) else -1
        offset = half.right().unit() * (side * math.sqrt(max(0, 1 - half.dot(half))))
        center = (start + end) * 0.5 + Vec(offset.x * rx, offset.y * ry).rotate(rotation)
        sweep = 2 * math.asin(min(1.0, half.length))
        if large:
            sweep = math.tau - sweep
        # The nominal angle selects the native segment count, even if the
        # rounded endpoints put a quarter turn just over the boundary.
        single = bool(
            major and minor and abs(rx - ry) <= _CIRCULAR_TOLERANCE and abs(angle) <= math.pi / 2
        )
        return cls(center, rx * scale, ry * scale, rotation, math.copysign(sweep, -angle), single)

    @staticmethod
    def directions(axes: Axes | None) -> tuple[Vec, Vec] | None:
        """Remove position and scale once, while the authored units are still known."""
        if axes:
            rx, ry = axes.major.length, axes.minor.length
            if min(rx, ry) > 0 and abs(rx - ry) > _CIRCULAR_TOLERANCE:
                return axes.major.unit(tolerance=0), axes.minor * (1 / rx)
        return None

    @classmethod
    def fit_axes(
        cls, start: Vec, end: Vec, angle: float, directions: tuple[Vec, Vec] | None = None
    ) -> Axes:
        """Fit a signed arc in a unit frame, retaining orientation and aspect."""
        if directions:
            u, v = directions
            ratio = v.length
            chord = end - start
            local = Vec(chord.dot(u), u.cross(chord) / ratio)
            circle = cls.between(Vec(0, 0), local, angle, None, None, None)
            origin = start + u * circle.center.x + u.right() * (circle.center.y * ratio)
            return Axes(origin, u * circle.rx, v * circle.rx)
        circle = cls.between(start, end, angle, None, None, None)
        return Axes(circle.center, Vec(circle.rx, 0), Vec(0, circle.ry))

    def bounds(self, start: Vec, end: Vec) -> BoundingBox:
        # Include each extremum on the selected side of the chord.
        u = Vec(self.rx, 0).rotate(self.rotation)
        v = Vec(0, self.ry).rotate(self.rotation)
        points = [start, end]
        for t in (math.atan2(v.x, u.x), math.atan2(v.y, u.y)):
            extreme = u * math.cos(t) + v * math.sin(t)
            for p in (self.center - extreme, self.center + extreme):
                if ((end - start).cross(p - start) < 0) == (self.sweep > 0):
                    points.append(p)
        return bounds(points)

    def _point(self, t: float) -> Vec:
        return self.center + Vec(self.rx * math.cos(t), self.ry * math.sin(t)).rotate(self.rotation)

    def _cut(self, tip: Vec, t: float, sign: int, depth: float) -> float:
        # Each head can occupy at most a third of the arc. Positive AngularSize
        # starts with a circular estimate using the tip's distance to the center.
        limit = abs(self.sweep) / 3
        cut = 0.0
        radius = (tip - self.center).length
        if self.sweep < 0 and radius:
            cut = min(limit, 2 * math.asin(min(1.0, depth / (2 * radius))))

        # ChemDraw 25.5 accepts a chord within a quarter point of target.
        # Step by a degree toward it, bisecting at a bracket or the arc limit.
        def error(delta: float) -> float:
            return (self._point(t + sign * delta) - tip).length - depth

        gap = error(cut)
        step = math.copysign(math.radians(1), -gap)
        resolution = math.radians(1 / 128)
        while abs(gap) > 0.25 and abs(step) >= resolution:
            candidate = cut + step
            if not 0 < candidate < limit - resolution / 2:
                step /= 2
                continue
            next_gap = error(candidate)
            if abs(next_gap) > 0.25 and next_gap * gap < 0:
                step /= 2
            else:
                cut, gap = candidate, next_gap
        return cut or min(limit, depth / max(self.rx, self.ry))

    def ending(self, tip: Vec, head: Arrowhead, side: Side | None, *, forward: bool) -> End:
        p = (tip - self.center).rotate(-self.rotation)
        sign = -1 if forward == (self.sweep > 0) else 1
        if (
            side not in (Side.FULL, Side.HALF_LEFT, Side.HALF_RIGHT)
            or head.kind == ArrowheadType.ANGLE
            or min(head.length, head.center) <= 0
        ):
            tangent = Vec(-p.y * self.rx**2, p.x * self.ry**2).unit().rotate(self.rotation)
            return End(tip, tangent * -sign, head)
        t = math.atan2(p.y / self.ry, p.x / self.rx)
        cut = self._cut(tip, t, sign, head.center)
        join = self._point(t + sign * cut)
        chord = tip - join
        scale = chord.length / head.center
        fitted = replace(
            head,
            length=head.length * scale,
            center=chord.length,
            half_width=head.half_width * scale,
        )
        return End(join, chord.unit(), fitted, cut)

    def path(self, back: End, front: End) -> Path:
        span = abs(self.sweep) - back.cut - front.cut
        if self.single_cubic and 0 < span <= math.pi / 2 + 0.01:
            # Short circular shafts use a single cubic. This approximation
            # to the measured handle length is within 0.005 pt for radii
            # 12, 26 and 34 pt at sweeps from 5 to 90 degrees.
            reach = math.copysign(span * (1 + span**4 / 600) / 3, self.sweep)
            first = back.join + (back.join - self.center).right() * reach
            last = front.join - (front.join - self.center).right() * reach
            return Path(back.join, (Cubic(first, last, front.join),))
        arc = Elliptical(
            self.rx,
            self.ry,
            math.degrees(self.rotation),
            span > math.pi,
            self.sweep > 0,
            front.join,
            self.bounds(back.join, front.join),
        )
        return Path(back.join, (arc,))
