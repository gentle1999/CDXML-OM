"""Line and elliptical arrow geometry for both generations of CDXML drawings."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from cdxml_om._generated.enums import ArrowheadSide as Side
from cdxml_om._generated.enums import ArrowheadType, ArrowType, GraphicType, LineType
from cdxml_om._generated.models import Arrow, Graphic
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, bounds, corners, expand, union

from ..coordinates import Coordinates
from ..coordinates.bindings import CENTER, MAJOR, MINOR
from ..paths import Line, Path, wave
from ..style import DrawingStyle
from ..visibility import sheet
from .arcs import Arc, End
from .equilibrium import Equilibrium
from .heads import Arrowhead
from .strokes import Drawing, Stroke


@dataclass(frozen=True, slots=True)
class Shaft:
    start: Vec
    end: Vec
    angle: float = 0.0
    center: Vec | None = None
    major: Vec | None = None
    minor: Vec | None = None

    @classmethod
    def read(cls, obj: Arrow | Graphic, coords: Coordinates) -> Shaft | None:
        angle = obj.angular_size or 0.0
        major = Vec.of(p) if angle and (p := coords.get(obj, MAJOR)) else None
        minor = Vec.of(p) if angle and (p := coords.get(obj, MINOR)) else None
        if line := coords.endpoints(obj):
            center = Vec.of(p) if angle and (p := coords.get(obj, CENTER)) else None
            return cls(line.start, line.end, angle, center, major, minor)
        if isinstance(obj, Graphic) and (box := coords.box(obj)):
            tip, other = corners(box)
            if obj.graphic_type == GraphicType.ARC:
                # Old graphics store the tip and center with the opposite angle sign.
                start = (other + (tip - other).rotate(-math.radians(angle))).cleaned()
                return cls(start, tip, -angle, other, major, minor)
            return cls(other, tip)
        return None


@dataclass(frozen=True, slots=True)
class ShaftLink:
    """The two points shared by a directed old graphic and its replacement."""

    centered: bool

    def axis(
        self, primary: Arrow, coords: Coordinates, legacy: Graphic | None = None
    ) -> tuple[Vec, Vec] | None:
        if not (ends := coords.endpoints(primary)):
            return None
        if self.centered:
            if center := coords.get(primary, CENTER):
                return Vec.of(center), ends.end
            # Straightening drops the active ellipse. The old arc still owns
            # its sweep, so its center follows from the two new endpoints.
            if legacy and (origin := arc_center(ends.start, ends.end, legacy.angular_size)):
                return origin, ends.end
        return ends.start, ends.end

    def handles(self, legacy: Graphic, coords: Coordinates) -> tuple[Vec, Vec] | None:
        if not (shaft := Shaft.read(legacy, coords)):
            return None
        return (shaft.center if self.centered and shaft.center else shaft.start), shaft.end


def arc_center(tail: Vec, tip: Vec, sweep: float | None) -> Vec | None:
    """Solve tail = center + R(-sweep) (tip - center) in the old arc convention."""
    radians = math.radians(sweep or 0)
    if 4 * math.sin(radians / 2) ** 2 < 1e-14:
        return None
    return ((tip + tail) * 0.5 + (tip - tail).right() * (0.5 / math.tan(radians / 2))).cleaned()


def _coincident(a: Vec, b: Vec) -> bool:
    # Include an endpoint exactly on the tolerance boundary after a rotation.
    return round((a - b).length, 10) <= 0.025


def companion_shaft(primary: Arrow, other: Graphic, coords: Coordinates) -> ShaftLink | None:
    """Identify the old graphic by its stored handles, allowing ChemDraw rounding."""
    if other.graphic_type not in (GraphicType.LINE, GraphicType.ARC):
        return None
    shaft, legacy = coords.endpoints(primary), Shaft.read(other, coords)
    if not shaft or not legacy or not _coincident(shaft.end, legacy.end):
        return None
    # Legacy arcs store the tip and center. Even the same arc can have a
    # different sweep and therefore a different start from its replacement.
    center = coords.get(primary, CENTER)
    if center and legacy.center and _coincident(Vec.of(center), legacy.center):
        return ShaftLink(centered=True)
    if center is None and legacy.center:
        recovered = arc_center(shaft.start, shaft.end, other.angular_size)
        if recovered and _coincident(recovered, legacy.center):
            return ShaftLink(centered=True)
    if _coincident(shaft.start, legacy.start):
        return ShaftLink(centered=False)
    return None


def shaft_driver(other: Graphic, coords: Coordinates) -> Arrow | None:
    """An equivalent shaft belongs to its replacement even in a separate group."""
    try:
        primary = other.superseded_by
        if (
            isinstance(primary, Arrow)
            and sheet(other) is sheet(primary)
            and companion_shaft(primary, other, coords) is not None
        ):
            return primary
    except (CodecError, ReferenceResolutionError):
        pass
    return None


def _dimension(value: float | None) -> float | None:
    if value is not None and value < 0:
        raise CodecError("invalid arrow dimension")
    return value


def _heads(obj: Arrow | Graphic, width: float) -> tuple[Arrowhead, Side | None, Side | None]:
    if isinstance(obj, Arrow):
        return (
            Arrowhead.scaled(
                width,
                obj.head_size,
                _dimension(obj.arrowhead_center_size),
                _dimension(obj.arrowhead_width),
                obj.arrowhead_type,
            ),
            obj.arrowhead_head,
            obj.arrowhead_tail,
        )
    kind = ArrowheadType.HOLLOW if obj.arrow_type == ArrowType.HOLLOW else ArrowheadType.SOLID
    head = Arrowhead.scaled(width, obj.head_size, kind=kind)
    if obj.arrow_type == ArrowType.EQUILIBRIUM:
        return head, Side.HALF_LEFT, Side.HALF_LEFT
    if obj.arrow_type == ArrowType.RESONANCE:
        return head, Side.FULL, Side.FULL
    if obj.arrow_type == ArrowType.HALF_HEAD:
        return head, Side.HALF_LEFT, None
    if obj.arrow_type in (None, ArrowType.NO_HEAD):
        return head, None, None
    return head, Side.FULL, None


def _double_shaft(obj: Arrow | Graphic, width: float) -> float:
    if isinstance(obj, Graphic):
        return width * 3 if obj.arrow_type == ArrowType.EQUILIBRIUM else 0.0
    return width * (_dimension(obj.arrow_shaft_spacing) or 0.0) / 100


def _stroke(
    shaft: Shaft,
    obj: Arrow | Graphic,
    width: float,
    head: Arrowhead,
    tip: Side | None,
    tail: Side | None,
    spacing: float,
) -> tuple[BoundingBox, Stroke]:
    a, b = shaft.start, shaft.end
    vector = b - a
    start = end = vector.unit()
    front_head = back_head = head
    box = bounds((a, b))
    shape: Line | Path
    rounded = False
    dashed = obj.line_type in (LineType.DASHED, LineType.DASHED_BOLD)
    if shaft.angle and abs(shaft.angle) < 360:
        arc = Arc.between(a, b, shaft.angle, shaft.center, shaft.major, shaft.minor)
        box = arc.bounds(a, b)
        back_end = arc.ending(a, head, tail, forward=False)
        front_end = arc.ending(b, head, tip, forward=True)
        start, end = back_end.direction * -1, front_end.direction
        front_head, back_head = front_end.head, back_end.head
        # Fixed dashes start at the head join, just as on straight shafts.
        # Reverse the path and sweep together, keeping both heads in place.
        shape = (
            replace(arc, sweep=-arc.sweep).path(front_end, back_end)
            if dashed
            else arc.path(back_end, front_end)
        )
        rounded = not dashed
    elif obj.line_type == LineType.WAVY:
        shape = wave(a, b, spacing, width * 1.4)
        box = expand(box, width * 1.4)
    else:
        other = tail if tip == Side.FULL else tip
        if (
            isinstance(obj, Arrow)
            and head.kind in (None, ArrowheadType.SOLID)
            and Side.FULL in (tip, tail)
            and other in (None, Side.VALUE_NONE, Side.UNSPECIFIED)
            and head.length > 2 * vector.length / 3
        ):
            # Modern leaders leave a third of the span for the shaft.
            # Legacy graphics retain a pen-relative tip even on short lines.
            head = front_head = back_head = head.fitted(vector.length)
        inset = 0.0 if head.kind == ArrowheadType.ANGLE else min(head.center, vector.length * 0.42)
        if tip in (Side.FULL, Side.HALF_RIGHT, Side.HALF_LEFT):
            b -= end * inset
        if tail in (Side.FULL, Side.HALF_RIGHT, Side.HALF_LEFT):
            a += start * inset
        # ChemDraw measures fixed graphic dashes from the head end.
        shape = Line(b, a) if dashed else Line(a, b)
    tips = tuple(
        h
        for h in (
            front_head.place(shaft.end, end, tip),
            back_head.place(shaft.start, start * -1, tail),
        )
        if h is not None
    )
    extent = bounds((*corners(box), *(p for h in tips for p in h.points)))
    return extent, Stroke(shape, tips, rounded=rounded)


def _hollow_shaft(
    shaft: Shaft, head: Arrowhead, tip: Side | None, tail: Side | None, separation: float
) -> Path:
    """Trace one closed outline. Hollow heads use a 90° tip."""
    a, b = shaft.start, shaft.end
    radius = separation / 2
    if shaft.angle and abs(shaft.angle) < 360:
        arc = Arc.between(a, b, shaft.angle, shaft.center, shaft.major, shaft.minor)
        back = arc.ending(a, head, tail, forward=False)
        front = arc.ending(b, head, tip, forward=True)
        left = arc.offset_points(back, front, -radius)
        right = arc.offset_points(back, front, radius)
    else:
        axis = (b - a).unit()
        offset = axis.right() * radius
        back = End(a + axis * head.center if tail == Side.FULL else a, axis * -1, head)
        front = End(b - axis * head.center if tip == Side.FULL else b, axis, head)
        left = back.join - offset, front.join - offset
        right = back.join + offset, front.join + offset

    def wings(end: End, point: Vec) -> tuple[Vec, ...]:
        base = point - end.direction * end.head.length
        side = end.direction.right() * end.head.length
        return base - side, point, base + side

    points = [*left]
    if tip == Side.FULL:
        points.extend(wings(front, b))
    points.extend(reversed(right))
    if tail == Side.FULL:
        points.extend(wings(back, a))
    return Path(points[0], tuple(points[1:]), closed=True)


def arrow_geometry(obj: Arrow | Graphic, style: DrawingStyle) -> Drawing:
    shaft = Shaft.read(obj, style.coords)
    if not shaft or shaft.start == shaft.end:
        raise CodecError("missing or coincident arrow endpoints")
    endpoints = Line(shaft.start, shaft.end)
    line_width = obj.line_width or style.line_width
    width = (
        (obj.bold_width or style.bold_width)
        if obj.line_type in (LineType.BOLD, LineType.DASHED_BOLD)
        else line_width
    )
    # Head dimensions and shaft separation are specified in hundredths
    # of LineWidth. A bold shaft has a different pen, not a larger head.
    head, tip, tail = _heads(obj, line_width)
    separation = _double_shaft(obj, line_width)
    spacing = obj.hash_spacing or style.spacing
    dash = spacing if obj.line_type in (LineType.DASHED, LineType.DASHED_BOLD) else None
    # A single spin arrow has no equilibrium separation or tip extension.
    # Reverse the axis for a tail ornament before choosing its left/right side.
    single, other = (tip, tail) if tip in (Side.HALF_LEFT, Side.HALF_RIGHT) else (tail, tip)
    if (
        isinstance(obj, Arrow)
        and not separation
        and not shaft.angle
        and obj.line_type != LineType.WAVY
        and single in (Side.HALF_LEFT, Side.HALF_RIGHT)
        and other in (None, Side.VALUE_NONE, Side.UNSPECIFIED)
        and head.kind in (None, ArrowheadType.SOLID)
        and head.length > 0
    ):
        start, end = shaft.start, shaft.end
        if single == tail:
            start, end = end, start
        along = (end - start).unit()
        out = along.right() * (-1 if single == Side.HALF_LEFT else 1)
        fitted = head.fitted((end - start).length)
        ornament = fitted.half(end, along, out, width, bend_offset=1)
        join = end - along * fitted.center
        line = Line(join, start) if dash else Line(start, join)
        half = out * (width / 2)
        box = bounds((start - half, start + half, join + half, *ornament.points))
        return Drawing(
            (Stroke(line, (ornament,)),), width, box, dash, outline=box, endpoints=endpoints
        )
    if (
        separation
        and head.kind == ArrowheadType.HOLLOW
        and head.length > 0
        and Side.FULL in (tip, tail)
        and not {Side.HALF_LEFT, Side.HALF_RIGHT}.intersection((tip, tail))
    ):
        path = _hollow_shaft(shaft, head, tip, tail, separation)
        return Drawing(
            (Stroke(path),), width, expand(path.box, width / 2), dash, endpoints=endpoints
        )
    if (
        separation
        and not shaft.angle
        and (tip is Side.HALF_LEFT or tip is Side.HALF_RIGHT)
        and tail == tip
        and head.kind in (None, ArrowheadType.SOLID)
        and head.length > 0
        and obj.line_type != LineType.WAVY
    ):
        ratio = _dimension(obj.arrow_equilibrium_ratio) if isinstance(obj, Arrow) else None
        pair = Equilibrium(shaft.start, shaft.end, separation, tip, head, (ratio or 100) / 100)
        return replace(pair.geometry(width, dash), endpoints=endpoints)
    outline = None
    if separation:
        offset = (shaft.end - shaft.start).unit().right() * (separation / 2)
        if tip == Side.HALF_LEFT:
            offset = offset * -1
        paths = (
            _stroke(
                Shaft(shaft.start + offset, shaft.end + offset),
                obj,
                width,
                head,
                tip,
                None,
                spacing,
            ),
            _stroke(
                Shaft(shaft.end - offset, shaft.start - offset),
                obj,
                width,
                head,
                tail,
                None,
                spacing,
            ),
        )
        extent = union(r[0] for r in paths)
        strokes = tuple(r[1] for r in paths)
    else:
        extent, stroke = _stroke(shaft, obj, width, head, tip, tail, spacing)
        strokes = (stroke,)
        # A full head encloses the shaft's width. The vector frame excludes
        # the raster hairline and the shaft ends have butt caps.
        if (
            isinstance(obj, Arrow)
            and not shaft.angle
            and (shaft.start.x == shaft.end.x or shaft.start.y == shaft.end.y)
            and obj.line_type != LineType.WAVY
            and head.kind in (None, ArrowheadType.SOLID)
            and head.length > 0
            and head.half_width >= width / 2
            and Side.FULL in (tip, tail)
        ):
            outline = extent
    return Drawing(
        strokes, width, expand(extent, width / 2), dash, outline=outline, endpoints=endpoints
    )
