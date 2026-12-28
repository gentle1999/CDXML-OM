"""Page-space geometry. Units are points and y increases down the page."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D


def clean(value: float, tolerance: float = 1e-11) -> float:
    """Remove arithmetic cancellation noise without rounding an intermediate turn."""
    nearest = round(value, 8)
    return nearest if abs(value - nearest) <= tolerance else value


def grid_units(points: float, step: float) -> float:
    """Stabilize integer and half-integer ties before counting or rounding marks.

    Use an absolute tolerance in points so a fine grid or a long stroke cannot
    widen the tie. Leave the measured coordinates and the rounding rule intact.
    """
    units = points / step
    if units.is_integer():
        return units
    tie = round(units * 2) / 2
    return tie if abs(points - tie * step) <= 1e-11 else units


def _displaced(position: float, shift: float) -> float:
    """Snap a cancellation residual only within the precision of the two inputs."""
    result = position + shift
    if not position or not shift:
        return result
    placed = clean(result, min(1e-11, math.ulp(position) + math.ulp(shift)))
    # Keep an intentional one-ulp edit to an exact grid position.
    return result if placed == position or placed == shift else placed


def number(value: float) -> str:
    """Keep sub-point placements stable without exponential or negative-zero noise."""
    if not math.isfinite(value):
        raise CodecError("non-finite page coordinate")
    fixed = f"{value:.5f}".rstrip("0").rstrip(".")
    return "0" if fixed == "-0" else fixed


@dataclass(frozen=True, slots=True)
class Vec:
    x: float
    y: float

    @classmethod
    def of(cls, point: Point2D | Point3D) -> Vec:
        return cls(point.x, point.y)

    def __add__(self, other: Vec) -> Vec:
        return Vec(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec) -> Vec:
        return Vec(self.x - other.x, self.y - other.y)

    def __mul__(self, factor: float) -> Vec:
        return Vec(self.x * factor, self.y * factor)

    def cleaned(self) -> Vec:
        return Vec(clean(self.x), clean(self.y))

    def displaced(self, offset: Vec) -> Vec:
        """Remove cancellation noise at a final placement, keeping authored axes exact."""
        return Vec(_displaced(self.x, offset.x), _displaced(self.y, offset.y))

    def dot(self, other: Vec) -> float:
        return self.x * other.x + self.y * other.y

    def cross(self, other: Vec) -> float:
        return self.x * other.y - self.y * other.x

    @property
    def length(self) -> float:
        return math.hypot(self.x, self.y)

    def unit(self, *, tolerance: float = 1e-9) -> Vec:
        """Ignore numerical noise in inferred directions, never in an explicit axis."""
        length = self.length
        if length <= tolerance:
            return Vec(0, 0)
        inverse = 1 / length
        if math.isfinite(inverse):
            return self * inverse
        return Vec(self.x / length, self.y / length)

    def right(self) -> Vec:
        return Vec(-self.y, self.x)

    def rotate(self, radians: float) -> Vec:
        return self * math.cos(radians) + self.right() * math.sin(radians)

    def __str__(self) -> str:
        return f"{number(self.x)} {number(self.y)}"


def bounds(points: Iterable[Vec]) -> BoundingBox:
    xs, ys = zip(*((p.x, p.y) for p in points), strict=True)
    return BoundingBox(min(xs), min(ys), max(xs), max(ys))


def corners(box: BoundingBox) -> tuple[Vec, Vec]:
    return Vec(box.left, box.top), Vec(box.right, box.bottom)


def swap_corners(box: BoundingBox, reverse_x: bool, reverse_y: bool) -> BoundingBox:
    """Exchange the directed handles without changing the physical extent."""
    if not reverse_x and not reverse_y:
        return box
    left, right = (box.right, box.left) if reverse_x else (box.left, box.right)
    top, bottom = (box.bottom, box.top) if reverse_y else (box.top, box.bottom)
    return BoundingBox(left, top, right, bottom)


def expand(box: BoundingBox, margin: float) -> BoundingBox:
    return BoundingBox(box.left - margin, box.top - margin, box.right + margin, box.bottom + margin)


def union(boxes: Iterable[BoundingBox]) -> BoundingBox:
    return bounds(p for box in boxes for p in corners(box))


def shifted(box: BoundingBox, delta: Vec) -> BoundingBox:
    return BoundingBox(
        box.left + delta.x, box.top + delta.y, box.right + delta.x, box.bottom + delta.y
    )


def rotated(box: BoundingBox, origin: Vec, degrees: float) -> BoundingBox:
    return bounds(
        origin + (Vec(x, y) - origin).rotate(math.radians(degrees))
        for x in (box.left, box.right)
        for y in (box.top, box.bottom)
    )


def clearance(
    origin: Vec, direction: Vec, ink: BoundingBox, margin: float, *, radius: float | None = None
) -> float:
    """Distance to the label boundary along the bond's unit direction."""
    box = expand(ink, margin)
    if not (box.left <= origin.x <= box.right and box.top <= origin.y <= box.bottom):
        return 0.0
    dx, dy = direction.x, direction.y
    x = box.right if dx > 0 else box.left
    y = box.bottom if dy > 0 else box.top
    # At a corner, expanding both axes can add up to sqrt(2) margins.
    # Stop once the projected ink is a full margin behind the endpoint.
    front = Vec(ink.right if dx > 0 else ink.left, ink.bottom if dy > 0 else ink.top)
    support = (front - origin).dot(direction) + margin
    if radius is not None:
        # Place the whole butt against the tangent to a known corner.
        radius = min(radius, (ink.right - ink.left) / 2, (ink.bottom - ink.top) / 2)
        return support - radius * (abs(dx) + abs(dy) - 1)
    return min(
        support,
        (x - origin.x) / dx if abs(dx) > 1e-9 else math.inf,
        (y - origin.y) / dy if abs(dy) > 1e-9 else math.inf,
    )


def rounded(box: BoundingBox, digits: int = 2) -> BoundingBox:
    return BoundingBox(
        round(box.left, digits),
        round(box.top, digits),
        round(box.right, digits),
        round(box.bottom, digits),
    )


def preserve_extent(raw: BoundingBox, snapped: BoundingBox) -> BoundingBox:
    """Keep the original endpoints on each axis where rounding erased a span."""
    x = snapped.left == snapped.right and raw.left < raw.right
    y = snapped.top == snapped.bottom and raw.top < raw.bottom
    if not (x or y):
        return snapped
    return BoundingBox(
        raw.left if x else snapped.left,
        raw.top if y else snapped.top,
        raw.right if x else snapped.right,
        raw.bottom if y else snapped.bottom,
    )


def displaced_edges(saved: BoundingBox, prior: BoundingBox, measured: BoundingBox) -> BoundingBox:
    """Preserve each signed edge residual when measured ink moves."""
    # Subtract the nearby input edges first. In particular, a zero residual
    # must never invent a span when a measured frame shrinks to a point.
    raw = BoundingBox(
        measured.left + (saved.left - prior.left),
        measured.top + (saved.top - prior.top),
        measured.right + (saved.right - prior.right),
        measured.bottom + (saved.bottom - prior.bottom),
    )
    adjusted = preserve_extent(raw, rounded(raw, 10))
    if adjusted.left <= adjusted.right and adjusted.top <= adjusted.bottom:
        return adjusted
    return measured


def anchor_frame(box: BoundingBox, anchor: Point2D | Point3D | Vec | None) -> BoundingBox:
    """Round ink to hundredths of a point in a component's own translated grid.

    Rounding the full local difference resolves a half-centipoint tie the
    same way after any rigid translation. The 10-digit boundary removes
    cancellation noise before applying ChemDraw's two-digit precision.
    """
    if anchor is None:
        return rounded(box)
    origin = Vec(anchor.x, anchor.y)
    local = rounded(shifted(box, origin * -1), 10)
    return rounded(shifted(rounded(local), origin), 10)
