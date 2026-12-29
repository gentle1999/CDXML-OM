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
QUARTER_REACH = 0.55197


def partial_reach(angle: float) -> float:
    """Tangent multiplier for one partial turn of an arrow or ring band."""
    return angle * (1 + angle**4 / 600) / 3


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
    cubic_handles: bool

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
        handles = major is not None and minor is not None
        circular = handles and abs(rx - ry) <= _CIRCULAR_TOLERANCE
        # Around a half or full turn, fitting the center back from rounded
        # endpoints magnifies small errors. Check both ends in a common
        # circular frame before accepting the saved center and sweep.
        if handles and abs(angle) > math.pi / 2:

            def radial(radius: Vec) -> Vec:
                if circular:
                    return radius
                local = radius.rotate(-rotation)
                return Vec(local.x, local.y * rx / ry)

            a, b = radial(start - center), radial(end - center)
            if max(abs(a.length - rx), abs(b.length - rx)) <= _CIRCULAR_TOLERANCE and (
                a.rotate(-angle) - b
            ).length <= _CIRCULAR_TOLERANCE + rx * math.radians(0.05):
                return cls(center, rx, ry, rotation, -angle, True)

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
        # Partial turns use shortened cubic handles. Keep the exact SVG
        # representation for a full elliptical quadrant or a moved axis.
        partial = abs(angle) <= math.pi / 2 if circular else abs(angle) < math.pi / 2
        return cls(
            center,
            rx * scale,
            ry * scale,
            rotation,
            math.copysign(sweep, -angle),
            handles and partial and sweep <= math.pi / 2 + 0.01,
        )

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

    def _tangent(self, point: Vec) -> Vec:
        """Derivative with respect to the ellipse parameter, in page coordinates."""
        radius = point - self.center
        if abs(self.rx - self.ry) <= _CIRCULAR_TOLERANCE:
            return radius.right()
        p = radius.rotate(-self.rotation)
        return Vec(-p.y * self.rx / self.ry, p.x * self.ry / self.rx).rotate(self.rotation)

    def offset_points(self, back: End, front: End, distance: float) -> tuple[Vec, ...]:
        """Trace a parallel edge of a hollow shaft between its head planes."""
        # An offset of an ellipse is not another ellipse. Sample normals in
        # parameter space, including the actual chord joins at the two ends.
        p = (back.join - self.center).rotate(-self.rotation)
        start = math.atan2(p.y / self.ry, p.x / self.rx)
        span = math.copysign(abs(self.sweep) - back.cut - front.cut, self.sweep)
        segments = max(1, math.ceil(abs(span) / math.radians(2)))
        points = [back.join - back.direction.right() * distance]
        for i in range(1, segments):
            t = start + span * i / segments
            tangent = Vec(-self.rx * math.sin(t), self.ry * math.cos(t)).rotate(self.rotation)
            normal = tangent.unit().right() * (1 if span > 0 else -1)
            point = self._point(t) + normal * distance
            # A long arc can legitimately return across a head plane.
            # Trim only points near the corresponding join.
            if abs(t - start) < math.pi / 2 and (point - back.join).dot(back.direction) >= 0:
                continue
            if (
                abs(start + span - t) < math.pi / 2
                and (point - front.join).dot(front.direction) >= 0
            ):
                continue
            points.append(point)
        points.append(front.join + front.direction.right() * distance)
        return tuple(points)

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
        quarter = math.pi / 2 + 0.01
        # A long arrow can leave just a partial turn after its heads
        # are clipped. Retain its endpoint arc when no full turn remains.
        if self.cubic_handles and span > 0 and (abs(self.sweep) <= quarter or span > quarter):
            return self._cubic_path(back.join, front.join, span)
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

    def _cubic_path(self, start: Vec, end: Vec, span: float) -> Path:
        """Trace full quarter turns first in ChemDraw's counterclockwise direction.

        A partial turn has shorter handles than a standard Bézier approximation.
        On an ellipse the handle lengths also depend on the local tangent.
        """
        quarter = math.pi / 2
        turns = 0 if span <= quarter + 0.01 else int(span / quarter)
        steps = [(quarter, QUARTER_REACH)] * turns
        rest = span - turns * quarter
        if rest > 1e-6:
            steps.append((rest, partial_reach(rest)))
        if self.sweep > 0:
            steps.reverse()
        segments: list[Cubic] = []
        point = start
        for i, (angle, reach) in enumerate(steps):
            tangent = self._tangent(point)
            target = end
            if i + 1 < len(steps):
                # Rotate in the unit circle before scaling back to the page.
                step = math.copysign(angle, self.sweep)
                radius = (point - self.center) * math.cos(step) + tangent * math.sin(step)
                target = self.center + radius
            reach = math.copysign(reach, self.sweep)
            first = point + tangent * reach
            last = target - self._tangent(target) * reach
            segments.append(Cubic(first, last, target))
            point = target
        return Path(start, tuple(segments))
