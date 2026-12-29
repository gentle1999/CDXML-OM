"""Ring-space geometry for clockwise diagram regions and curved arrowheads."""

from __future__ import annotations

import math
from dataclasses import dataclass

from cdxml_om._generated.enums import ArrowheadSide, ArrowheadType, LineType
from cdxml_om._generated.models import PlasmidRegion
from cdxml_om.core.errors import CodecError
from cdxml_om.geometry.graphics.heads import Arrowhead
from cdxml_om.geometry.primitives import Vec, bounds, expand

from ..graphics.arcs import Arc, partial_reach
from ..graphics.strokes import Drawing, Stroke
from ..paths import Cubic, Elliptical, Path
from ..style import DrawingStyle


def radial(angle: float) -> Vec:
    return Vec(math.cos(angle), math.sin(angle))


@dataclass(frozen=True, slots=True)
class Ring:
    center: Vec
    radius: float
    total: int
    width: float
    color: str

    def angle(self, value: float) -> float:
        return math.tau * ((value % self.total) / self.total - 0.25)

    def offset(self, value: float) -> float:
        # Region offsets use 20 times the stored 16.16 fraction of the radius.
        radius = self.radius * (1 + value * 20 / 65536)
        if not math.isfinite(radius) or radius <= 0:
            raise CodecError("invalid plasmid offset radius")
        return radius


@dataclass(frozen=True, slots=True)
class _End:
    """One end of a band, with its cross-section normal to the head chord."""

    tip: Vec
    base: Vec
    normal: Vec
    wing: float

    @classmethod
    def make(cls, angle: float, radius: float, direction: int, length: float, wing: float) -> _End:
        tip = radial(angle) * radius
        normal = radial(angle + direction * math.asin(wing / (2 * radius)))
        return cls(tip, tip + normal.right() * (direction * length), normal, wing)

    def intersect(self, radius: float) -> Vec:
        """Intersect the head's base line with the inner or outer circumference."""
        perpendicular = self.base.cross(self.normal)
        ratio = min(1.0, abs(perpendicular) / radius)
        distance = radius * math.sqrt(1 - ratio * ratio) - self.base.dot(self.normal)
        return self.base + self.normal * distance

    def rim(self, side: int) -> Vec:
        return self.base + self.normal * (self.wing * side)


def _arc(start: Vec, end: Vec, radius: float, sweep: bool, large: bool) -> Elliptical:
    angle = (270 if large else 90) * (-1 if sweep else 1)
    arc = Arc.between(start, end, angle, Vec(0, 0), Vec(radius, 0), Vec(0, radius))
    return Elliptical(radius, radius, 0, large, sweep, end, arc.bounds(start, end))


def _band_edge(start: Vec, end: Vec, radius: float, sweep: bool, large: bool) -> Cubic | Elliptical:
    # The two radii can meet the base of a head at different angles.
    # ChemDraw draws short band edges with the same tangent handles as
    # curved arrows. At a quarter turn a circular arc leaves a visible gap.
    angle = math.atan2(start.cross(end), start.dot(end))
    if not large and abs(angle) <= math.pi / 2 + 1e-10 and (angle > 0) == sweep:
        reach = partial_reach(angle)
        return Cubic(start + start.right() * reach, end - end.right() * reach, end)
    return _arc(start, end, radius, sweep, large)


def _band(start: _End, end: _End, radius: float, half: float, large: bool) -> Path:
    inner, outer = radius - half, radius + half
    parts: list[Vec | Cubic | Elliptical] = []
    if end.wing:
        parts.append(end.rim(-1))
    a, b = end.intersect(inner), start.intersect(inner)
    parts.extend((a, _band_edge(a, b, inner, False, large)))
    if start.wing:
        parts.extend((start.rim(-1), start.tip, start.rim(1)))
    a, b = start.intersect(outer), end.intersect(outer)
    parts.extend((a, _band_edge(a, b, outer, True, large)))
    if end.wing:
        parts.append(end.rim(1))
    return Path(end.tip, tuple(parts), closed=True)


def region_geometry(region: PlasmidRegion, ring: Ring, style: DrawingStyle) -> Drawing:
    """Paths are relative to the ring center. The frame is in page coordinates."""
    start, end = region.region_start, region.region_end
    if start is None or end is None:
        raise CodecError("plasmid region needs RegionStart and RegionEnd")
    if not (0 <= start <= ring.total and 0 <= end <= ring.total) or start == end:
        raise CodecError("invalid plasmid region interval")
    first = ring.angle(start)
    span = math.tau * ((end - start) % ring.total / ring.total or 1)
    last = first + span
    radius = ring.offset(region.region_offset or 0)
    width = ring.width
    half = (region.arrow_shaft_spacing or 0) * width / 200
    if not 0 <= half < radius:
        raise CodecError("invalid plasmid region radius or shaft spacing")
    if region.line_type == LineType.WAVY:
        style.issue(region, "wavy plasmid regions are unsupported")
    pen = style.bold_width if region.line_type in (LineType.BOLD, LineType.DASHED_BOLD) else width
    length = (region.head_size if region.head_size is not None else 1000) * width / 100
    center_size = region.arrowhead_center_size
    wing = length if center_size is None else center_size * width / 100
    limit = 2 * radius * math.sin(min(math.pi, span) / 2) / 3
    length, wing = min(length, limit), min(wing, limit)
    if not math.isfinite(length + wing) or length < 0 or wing < 0:
        raise CodecError("invalid plasmid arrow dimensions")
    tracks: list[Stroke] = []
    filled = False
    if span == math.tau:
        # Two half arcs give the full circle distinct start and end points.
        a0, b0 = Vec(radius, 0), Vec(-radius, 0)
        tracks.append(
            Stroke(Path(a0, (_arc(a0, b0, radius, True, False), _arc(b0, a0, radius, True, False))))
        )
        pen = max(pen, 2 * half)
    elif half and region.arrowhead_type in (None, ArrowheadType.HOLLOW):
        at_start = region.arrowhead_head == ArrowheadSide.FULL
        at_end = region.arrowhead_tail == ArrowheadSide.FULL
        a = _End.make(first, radius, 1, length if at_start else 0, wing if at_start else 0)
        b = _End.make(last, radius, -1, length if at_end else 0, wing if at_end else 0)
        filled = True
        tracks.append(Stroke(_band(a, b, radius, half, span > math.pi)))
    else:
        head = Arrowhead.scaled(
            width,
            region.head_size,
            center_size,
            region.arrowhead_width,
            region.arrowhead_type,
        )
        for track in [radius - half, radius + half] if half else [radius]:
            p, q = radial(first) * track, radial(last) * track
            arc = _arc(p, q, track, True, span > math.pi)
            heads = (
                head.place(p, radial(first).right() * -1, region.arrowhead_head),
                head.place(q, radial(last).right(), region.arrowhead_tail),
            )
            tracks.append(Stroke(Path(p, (arc,)), tuple(h for h in heads if h)))
    dash = style.spacing if region.line_type in (LineType.DASHED, LineType.DASHED_BOLD) else None
    angles = [first, last] + [
        i * math.pi / 2 for i in range(-1, 8) if first < i * math.pi / 2 < last
    ]
    box = bounds(ring.center + radial(a) * radius for a in angles)
    frame = expand(box, max(wing, half) + pen / 2)
    return Drawing(tuple(tracks), pen, frame, dash=dash, filled=filled)
