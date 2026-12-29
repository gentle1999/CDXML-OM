"""Paintable bond strokes and contours in points, detached from the connectivity graph."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TypeAlias

from cdxml_om._generated.enums import ArrowheadSide
from cdxml_om._generated.enums import BondDisplay as Display
from cdxml_om._generated.models import Bond
from cdxml_om.core.geometry import BoundingBox

from ..graphics.heads import Arrowhead, Head
from ..paths import Line, Path, wave
from ..primitives import Vec, bounds, expand, grid_units
from ..style import DrawingStyle, fixed_bond_spacing
from ..text.ink import LabelInk
from .crossings import Crossing, clipped_outline, segments
from .patterns import wavy_bond

HASHED = (Display.WEDGED_HASH_BEGIN, Display.WEDGED_HASH_END, Display.HASH)


@dataclass(frozen=True, slots=True)
class Highlight:
    """Background ink for a bond, an atom, or an entire multi-letter label."""

    start: Vec
    end: Vec
    radius: float
    cap: Vec | None = None

    @property
    def frame(self) -> BoundingBox:
        if self.cap:
            return bounds((self.start - self.cap, self.end + self.cap))
        return expand(bounds((self.start, self.end)), self.radius)

    @staticmethod
    def pen(style: DrawingStyle, width: float, bold: float) -> float:
        # All highlights share the document's nominal double-bond pitch,
        # including those on unusually long, short or single bonds.
        root = style.root
        gap = fixed_bond_spacing(root.bond_spacing_abs, root.bond_spacing)
        if not gap and root.bond_length and root.bond_spacing:
            gap = root.bond_length * root.bond_spacing / 100
        return (3 * gap + width) / 2 if gap else max(2 * bold, 3 * width)

    @classmethod
    def atom(cls, point: Vec, radius: float, box: BoundingBox | None, *, single: bool) -> Highlight:
        if not box:
            return cls(point, point, radius)
        center = Vec((box.left + box.right) / 2, (box.top + box.bottom) / 2)
        dx, dy = (box.right - box.left) / 2, (box.bottom - box.top) / 2
        if single:
            return cls(center, center, max(dx, dy) + radius / 2 + 0.6)
        # The semicircles on long formulas are compressed along the line.
        # Stacked H labels use the same construction turned through 90°.
        half = min(dx, dy) + radius / 2
        axis = Vec(dx, 0) if dx >= dy else Vec(0, dy)
        cap = Vec(half / 2, half) if dx >= dy else Vec(half, half / 2)
        return cls(center - axis, center + axis, half, cap)


@dataclass(frozen=True, slots=True)
class Pen:
    width: float
    bold: float
    spacing: float

    @classmethod
    def of(cls, bond: Bond, style: DrawingStyle) -> Pen:
        return cls(
            bond.line_width or style.line_width,
            bond.bold_width or style.bold_width,
            bond.hash_spacing or style.spacing,
        )


@dataclass(frozen=True, slots=True)
class Track:
    line: Line
    width: float
    display: Display = Display.SOLID
    length: float = 0
    phase: float = 0
    contact_line: Line | None = None

    @property
    def ink(self) -> BoundingBox:
        # Overdraw at an internal join conceals an antialiasing seam. The
        # contact plane and the miter define the saved extent.
        contact = self.contact_line or self.line
        a, b = contact.start, contact.end
        if self.display in (Display.DOT, Display.DASH_DOT, Display.DOTTED_HYDROGEN):
            return expand(bounds((a, b)), self.width / 2)
        normal = (b - a).unit().right() * (self.width / 2)
        return bounds((a - normal, a + normal, b - normal, b + normal))


@dataclass(frozen=True, slots=True)
class Outline:
    paths: tuple[Path, ...]
    width: float = 0

    @property
    def ink(self) -> BoundingBox:
        return expand(bounds(p for path in self.paths for p in path.vertices()), self.width / 2)

    @classmethod
    def polygon(cls, points: tuple[Vec, ...], width: float = 0) -> Outline:
        return cls((Path(points[0], points[1:], closed=True),), width)


Part: TypeAlias = Track | Outline | Head


@dataclass(frozen=True, slots=True)
class Contact:
    """One end of a track, including its glyph or unlabeled join constraint."""

    origin: Vec
    along: Vec
    shift: Vec
    offset: float
    minimum: float
    label: LabelInk | None
    gap: float
    joined: bool
    width: float

    @property
    def point(self) -> Vec:
        return self._at(self.offset)

    def project(self, distance: float) -> Vec:
        return self._at(max(self.minimum, distance))

    def _at(self, distance: float) -> Vec:
        # The normalized tangent of a join can differ by a few bits between
        # a composed transform and a fresh layout of the same vertices.
        base = self.origin + self.shift
        return base.displaced(self.along * distance) if distance else base


Adjustment = Callable[[Contact, Pen], Vec]


@dataclass(frozen=True, slots=True)
class Stroke:
    """An ordered run. Recut the same stroke only if a painter adjusts a cap."""

    start: Contact
    end: Contact
    display: Display
    covers: tuple[Crossing, ...]
    central: bool
    dative: bool

    def parts(self, pen: Pen, adjust: Adjustment | None = None) -> Iterator[Part]:
        a, b = self.start.point, self.end.point
        axis = self.start.along
        if adjust is not None:
            p, q = adjust(self.start, pen), adjust(self.end, pen)
            if (q - p).dot(axis) > 0:
                a, b = p, q
        # Oblique crossings require polygon clipping. Square crossings
        # can leave the line intact on either side of the gap.
        if self.covers and self.central and self.display in (Display.SOLID, Display.BOLD):
            width = pen.bold if self.display is Display.BOLD else pen.width
            paths = clipped_outline(a, b, width, self.covers)
            if paths is not None:
                if paths:
                    yield Outline(paths)
                return
        tip = b
        head = None
        if self.dative:
            head = Arrowhead.dative(pen.width, (b - a).length)
            b -= axis * head.center
        # Clipping must preserve pattern phase across the gap.
        length = (b - a).length
        for p, q in segments(a, b, self.covers):
            contact = None
            if not self.start.shift.length and self.display in (Display.SOLID, Display.BOLD):
                start, end = self.start.origin, self.end.origin
                # A crossed double bond can end on a different track. Its
                # perpendicular shift has zero axial overdraw up to round-off.
                contact = Line(
                    start if (p - start).dot(axis) < -1e-9 else p,
                    end if (q - end).dot(axis) > 1e-9 else q,
                )
            yield from _parts(pen, p, q, self.display, length, (p - a).length, contact)
        if head is not None and (decoration := head.place(tip, axis, ArrowheadSide.FULL)):
            yield decoration


def _parts(
    pen: Pen, a: Vec, b: Vec, display: Display, length: float, phase: float, contact: Line | None
) -> Iterator[Part]:
    if display is Display.WAVY:
        yield Outline((wavy_bond(a, b, pen.bold),), pen.width)
    elif display in (
        Display.BOLD,
        Display.SOLID,
        Display.DASH,
        Display.DOT,
        Display.DASH_DOT,
        Display.DOTTED_HYDROGEN,
    ):
        width = pen.bold if display is Display.BOLD else pen.width
        if display is Display.DOTTED_HYDROGEN:
            width *= 1.2
        yield Track(Line(a, b), width, display, length, phase, contact)
    elif display in HASHED:
        yield from _hashes(pen, a, b, display)
    else:
        if display in (Display.WEDGE_END, Display.HOLLOW_WEDGE_END, Display.WAVY_WEDGE_END):
            a, b = b, a
        normal = (b - a).unit().right()
        wide = pen.bold * 0.75
        if display in (Display.WAVY_WEDGE_BEGIN, Display.WAVY_WEDGE_END):
            yield Outline((wave(a, b, pen.bold, wide, tapered=True),), pen.width)
        else:
            n, w = normal * (pen.width / 2), normal * wide
            hollow = display in (Display.HOLLOW_WEDGE_BEGIN, Display.HOLLOW_WEDGE_END)
            yield Outline.polygon((a - n, b - w, b + w, a + n), pen.width if hollow else 0)


def _hashes(pen: Pen, a: Vec, b: Vec, display: Display) -> Iterator[Part]:
    """Slice each bar out of the wedge, including both sloping sides."""
    span = (b - a).length
    axis = (b - a).unit()
    normal = axis.right()
    width = min(pen.width, span)
    travel = span - width
    intervals = min(1024, int(grid_units(travel, max(0.1, pen.spacing))))
    start, end = pen.width / 2, pen.bold * 0.75
    if display == Display.WEDGED_HASH_END:
        start, end = end, start
    for i in range(intervals + 1):
        offset = travel * i / intervals if intervals else 0.0
        if display == Display.HASH:
            mid = a + axis * (offset + width / 2)
            half = normal * (pen.bold / 2)
            yield Track(Line(mid - half, mid + half), width)
            continue
        left, right = a + axis * offset, a + axis * (offset + width)
        u = normal * (start + (end - start) * offset / span)
        v = normal * (start + (end - start) * (offset + width) / span)
        yield Outline.polygon((left + u, left - u, right - v, right + v))
