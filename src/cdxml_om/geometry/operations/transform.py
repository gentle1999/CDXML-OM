"""Finite similarities in page points. Angles increase clockwise on a CDXML page."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, fsum, isfinite, radians, remainder, sin, ulp
from typing import TypeAlias, cast

from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D, quarter_turn

from ..primitives import Vec, bounds, clean, corners

PointInput: TypeAlias = Point2D | tuple[float, float]
ZERO = Vec(0, 0)


def scalar(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def xy(point: object) -> Vec:
    x: object
    y: object
    if isinstance(point, Point2D):
        x, y = point.x, point.y
    elif isinstance(point, tuple) and len(cast(tuple[object, ...], point)) == 2:
        x, y = cast(tuple[object, object], point)
    else:
        raise TypeError("expected a Point2D or a pair (x, y)")
    return Vec(scalar(x, "x"), scalar(y, "y"))


def point2(p: Vec) -> Point2D:
    return Point2D(p.x, p.y)


def point3(p: Vec, saved: Point3D | None) -> Point3D:
    return Point3D(p.x, p.y, saved.z if saved else 0.0)


def midpoint(box: BoundingBox) -> Vec:
    a, b = corners(box)
    return (a + b) * 0.5


@dataclass(frozen=True, slots=True)
class Transform:
    """Map an origin to a destination and rotate/scale the displacement."""

    origin: Vec = ZERO
    destination: Vec = ZERO
    degrees: float = 0
    factor: float = 1
    point_digits: int | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        if not all(
            map(
                isfinite,
                (
                    self.origin.x,
                    self.origin.y,
                    self.destination.x,
                    self.destination.y,
                    self.degrees,
                    self.factor,
                ),
            )
        ):
            raise MutationError("transform exceeds the finite coordinate range")
        if self.factor <= 0 or not isfinite(1 / self.factor):
            raise MutationError("transform needs a finite inverse scale")

    @property
    def identity(self) -> bool:
        return self.origin == self.destination and not self.degrees and self.factor == 1

    def inverse(self) -> Transform:
        """Reverse this similarity, including a rotation about a nonzero pivot."""
        return Transform(
            self.destination,
            self.origin,
            -self.degrees,
            1 / self.factor,
            point_digits=self.point_digits,
        )

    def then(self, other: Transform) -> Transform:
        """Apply self first, then other. Keep one similarity per coordinate frame."""
        if self.identity:
            return other
        if other.identity:
            return self
        return Transform(
            self.origin,
            other.apply(self.destination),
            (self.degrees + other.degrees) % 360,
            self.factor * other.factor,
            point_digits=self.point_digits if self.point_digits == other.point_digits else None,
        )

    @staticmethod
    def _turn_terms(p: Vec, degrees: float) -> tuple[Vec, Vec]:
        angle = radians(degrees)
        return p * cos(angle), p.right() * sin(angle)

    def vector(self, p: Vec) -> Vec:
        if (turned := quarter_turn(p.x, p.y, self.degrees)) is not None:
            v = Vec(*turned)
        else:
            a, b = self._turn_terms(p, self.degrees)
            v = a + b
        return v * self.factor

    def _axis_turn(self, local: Vec) -> Vec:
        # Round each sum only after translation. Rounding the rotated offset
        # first can map two distinct handles to the same representable point.
        # Opposite turns need opposite trigonometric arguments, including
        # an inverse stored as e.g. 330 degrees after a 30 degree turn.
        a, b = self._turn_terms(local, remainder(self.degrees, 360))
        try:
            result = Vec(
                fsum((self.destination.x, a.x * self.factor, b.x * self.factor)),
                fsum((self.destination.y, a.y * self.factor, b.y * self.factor)),
            )
        except (OverflowError, ValueError) as exc:
            raise MutationError("transform exceeds the finite coordinate range") from exc
        # Allow for two products on a turn and its inverse, unless a real
        # displacement on the shorter axis itself falls inside that bound.
        tolerance = min(1e-11, 4 * ulp(local.length * self.factor))
        if (
            0 < abs(local.x) * self.factor <= tolerance
            or 0 < abs(local.y) * self.factor <= tolerance
        ):
            return result
        return Vec(clean(result.x, tolerance), clean(result.y, tolerance))

    def _translation(self, p: Vec, digits: int) -> Vec:
        """Apply the same decimal grid in both directions of a frame shift."""

        def shift(point: float, delta: float) -> float:
            result = point + delta
            # Off-grid input may describe a tiny axis or an imported manual offset.
            # Do not move it onto the grid even if the result is close.
            if point == round(point, digits) and delta == round(delta, digits):
                return round(result, digits) or result
            return result

        dx = self.destination.x - self.origin.x
        dy = self.destination.y - self.origin.y
        return Vec(shift(p.x, dx), shift(p.y, dy))

    def _axis_shift(self, offset: Vec) -> Vec:
        # Preserve sub-grid input separately on each axis. A narrow width
        # must not prevent an ordinary vertical drag from cancelling exactly.
        def place(base: float, delta: float) -> float:
            result = base + delta
            return clean(result) if base == clean(base) and delta == clean(delta) else result

        return Vec(place(self.destination.x, offset.x), place(self.destination.y, offset.y))

    def apply(self, p: Vec, *, precise: bool = False) -> Vec:
        if p == self.origin:
            return self.destination
        local = p - self.origin
        if (
            self.point_digits is not None
            and not self.degrees
            and self.factor == 1
            and (self.origin == ZERO or self.destination == ZERO)
        ):
            v = self._translation(p, self.point_digits)
            # This grid already handles cancellation. A second cleanup would
            # erase independent sub-grid coordinates from an imported drawing.
            precise = True
        elif precise and self.degrees % 90:
            v = self._axis_turn(local)
        elif precise:
            v = self._axis_shift(self.vector(local))
        else:
            v = self.destination + self.vector(local)
        if not isfinite(v.x) or not isfinite(v.y):
            raise MutationError("transform exceeds the finite coordinate range")
        if precise:
            return v
        return Vec(p.x if v.x == p.x else clean(v.x), p.y if v.y == p.y else clean(v.y))

    def point(self, p: Point2D) -> Point2D:
        return point2(self.apply(Vec.of(p)))

    def spatial(self, p: Point3D, *, precise: bool = False) -> Point3D:
        return point3(self.apply(Vec.of(p), precise=precise), p)

    def pair(self, box: BoundingBox) -> BoundingBox:
        """Two directed handles, including reversed or coincident corners."""
        a, b = (self.apply(p) for p in corners(box))
        # At a general angle unequal inputs may intentionally become aligned.
        if self.degrees % 90 == 0:
            dx, dy = box.left != box.right, box.top != box.bottom
            if self.degrees % 180:
                dx, dy = dy, dx
            if (a.x == b.x and dx) or (a.y == b.y and dy):
                a, b = (self.apply(p, precise=True) for p in corners(box))
        return BoundingBox(a.x, a.y, b.x, b.y)

    def envelope(self, box: BoundingBox) -> BoundingBox:
        return bounds(
            self.apply(Vec(x, y)) for x in (box.left, box.right) for y in (box.top, box.bottom)
        )

    def cell(self, old: BoundingBox, new: BoundingBox) -> Transform:
        """Remove the parent translation before projecting cell-local content."""
        old_origin, _ = corners(bounds(corners(old)))
        new_origin, _ = corners(new)
        return Transform(
            ZERO,
            self.apply(old_origin) - new_origin,
            self.degrees,
            self.factor,
            point_digits=self.point_digits,
        )
