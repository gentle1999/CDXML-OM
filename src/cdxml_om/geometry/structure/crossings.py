"""Gaps under foreground bonds, including cuts at their finite ends."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeAlias, TypeVar

from cdxml_om._generated.models import Bond
from cdxml_om.core.models import CDXMLElement

from ..coordinates import STORED
from ..paths import Path
from ..primitives import Vec
from .spatial import BondIndex

if TYPE_CHECKING:
    from .network import Network

_EPSILON = 1e-8
_Polygon = list[Vec]
_Target = TypeVar("_Target", bound=Hashable)
_Point: TypeAlias = tuple[float, float]
Directions: TypeAlias = Callable[[Bond, Bond], tuple[bool, bool] | None]
Peers: TypeAlias = Callable[[Bond], Iterable[Bond]]


def _split(poly: _Polygon, origin: Vec, inward: Vec) -> tuple[_Polygon, _Polygon]:
    """Split a convex polygon at one boundary, preserving vertex order."""
    inside: _Polygon = []
    outside: _Polygon = []
    a = poly[-1]
    da = (a - origin).dot(inward)
    for b in poly:
        db = (b - origin).dot(inward)
        if (da < -_EPSILON and db > _EPSILON) or (da > _EPSILON and db < -_EPSILON):
            hit = a + (b - a) * (da / (da - db))
            inside.append(hit)
            outside.append(hit)
        if db >= -_EPSILON:
            inside.append(b)
        if db <= _EPSILON:
            outside.append(b)
        a, da = b, db
    return inside, outside


@dataclass(frozen=True, slots=True)
class Crossing:
    """A higher stroke with a margin along both sides and beyond both ends."""

    start: Vec
    end: Vec
    width: float
    margin: float

    def interval(self, a: Vec, b: Vec) -> tuple[float, float] | None:
        v, other = b - a, self.end - self.start
        cross = v.cross(other)
        if abs(cross) < _EPSILON:
            return None
        delta = self.start - a
        t, s = delta.cross(other) / cross, delta.cross(v) / cross
        if 0 < t < 1 and 0 < s < 1:
            half = (self.margin + self.width / 2) * other.length / abs(cross)
            return t - half, t + half
        return None

    def square_cut(self, a: Vec, b: Vec, width: float) -> bool:
        """Only a perpendicular, interior cut can use ordinary butt caps."""
        u, v = (self.end - self.start).unit(), (b - a).unit()
        if abs(u.dot(v)) > _EPSILON:
            return False
        half = self.width / 2 + self.margin
        p, q = (a - self.start).cross(u), (b - self.start).cross(u)
        if min(p, q) >= -half or max(p, q) <= half:
            return False
        p, q = (self.start - a).cross(v), (self.end - a).cross(v)
        return min(p, q) < -width / 2 and max(p, q) > width / 2

    def subtract(self, poly: _Polygon) -> list[_Polygon]:
        """Keep the outside of each plane and pass the inside to the next cut."""
        along = (self.end - self.start).unit()
        side = along.right()
        edge = side * (self.width / 2 + self.margin)
        cap = along * self.margin
        # Cutting the sides first isolates the strip that would be lost
        # if the gap were extended past the ends of the foreground bond.
        planes = (
            (self.start - edge, side),
            (self.start + edge, side * -1),
            (self.start - cap, along),
            (self.end + cap, along * -1),
        )
        rest = poly
        pieces: list[_Polygon] = []
        for origin, inward in planes:
            rest, outside = _split(rest, origin, inward)
            if len(rest) < 3:
                return [poly]
            if len(outside) >= 3:
                pieces.append(outside)
        return pieces


def clipped_outline(
    a: Vec, b: Vec, width: float, covers: tuple[Crossing, ...]
) -> tuple[Path, ...] | None:
    """Cut parallel to the upper stroke, preserving any ink beyond its ends."""
    if all(cover.square_cut(a, b, width) for cover in covers):
        return None
    half = (b - a).unit().right() * (width / 2)
    stroke = [a + half, a - half, b - half, b + half]
    pieces = [stroke]
    for cover in covers:
        pieces = [piece for poly in pieces for piece in cover.subtract(poly)]
    if pieces == [stroke]:
        return None
    return tuple(Path(poly[0], tuple(poly[1:]), closed=True) for poly in pieces)


def segments(a: Vec, b: Vec, covers: tuple[Crossing, ...]) -> Iterator[tuple[Vec, Vec]]:
    """Preserve ordinary line strokes and the phase of interrupted patterns."""
    intervals = [gap for cover in covers if (gap := cover.interval(a, b)) is not None]
    v = b - a
    start = 0.0
    for left, right in sorted(intervals):
        if left > start:
            yield a + v * start, a + v * left
        start = max(right, start)
    if start < 1.0:
        yield a + v * start, b


def intersects(a: Vec, b: Vec, c: Vec, d: Vec) -> bool:
    if (
        a in (c, d)
        or b in (c, d)
        or max(a.x, b.x) < min(c.x, d.x)
        or max(c.x, d.x) < min(a.x, b.x)
        or max(a.y, b.y) < min(c.y, d.y)
        or max(c.y, d.y) < min(a.y, b.y)
    ):
        return False
    return Crossing(c, d, 0, 0).interval(a, b) is not None


def at_reference(point: _Point, original: _Point) -> bool:
    """Ignore arithmetic noise from composing parent transforms, never a screen tolerance."""
    return point == original or (
        abs(point[0] - original[0]) <= 1e-11 and abs(point[1] - original[1]) <= 1e-11
    )


def same_shape(points: Iterable[tuple[_Point, _Point]]) -> bool:
    """Check whether a single direct similarity carries every original endpoint.

    Authored directions survive the same translation, turn or scale whether
    applied to the containing frame, both bonds, or the individual vertices.
    The longest vector from the first point gives a stable basis even when
    one of the two strokes is very short.
    """
    pairs = tuple(points)
    if all(at_reference(point, original) for point, original in pairs):
        return True
    current, reference = (complex(*xy) for xy in pairs[0])
    offsets = [
        (complex(*point) - current, complex(*original) - reference) for point, original in pairs
    ]
    target, source = max(offsets, key=lambda pair: abs(pair[1]))
    if not source or not target:
        return False
    # Complex multiplication expresses a rotation and a positive uniform
    # scale in the plane, excluding reflections and non-uniform stretches.
    ratio = target / source
    for point, original in offsets:
        expected = original * ratio
        if not at_reference((point.real, point.imag), (expected.real, expected.imag)):
            return False
    return True


def _directions(
    one: Bond, other: Bond, hit: bool, authored: Directions | None
) -> tuple[bool, bool]:
    """An authored pair can be directional. A calculated intersection is symmetric."""
    if authored is not None and (pair := authored(one, other)) is not None:
        return pair
    return hit, hit


def initialize(
    bonds: Iterable[Bond], *, authored: Directions | None = None, peers: Peers | None = None
) -> None:
    """Assign both sides of crossings in a newly constructed fragment."""
    links: dict[Bond, list[Bond]] = defaultdict(list)
    index = BondIndex()
    segments: dict[Bond, tuple[Vec, Vec]] = {}
    order: dict[Bond, int] = {}
    for bond in bonds:
        start, end = STORED.anchor(bond.begin), STORED.anchor(bond.end)
        if not start or not end or start == end:
            raise ValueError("a bond needs non-coincident endpoints")
        a, b = Vec.of(start), Vec.of(end)
        candidates = index.candidates(a, b, segments)
        hinted: set[Bond] = (
            {peer for peer in peers(bond) if peer in segments} if peers is not None else set()
        )
        candidates.update(hinted)
        for other in sorted(candidates, key=order.__getitem__):
            hit = intersects(a, b, *segments[other])
            if not hit and other not in hinted:
                continue
            first, second = _directions(bond, other, hit, authored)
            if first:
                links[bond].append(other)
            if second:
                links[other].append(bond)
        order[bond] = len(segments)
        segments[bond] = a, b
        index.add(bond, a, b)
    for bond, others in links.items():
        bond.crossing_bonds = others


def incoming_crossings(bond: Bond) -> Iterator[Bond]:
    """An indexed reverse lookup also works when another target is dangling."""
    for ref in bond.document.references_to(bond):
        if isinstance(ref.source, Bond) and ref.property_id == Bond.crossing_bonds.property_id:
            yield ref.source


def ordered_crossings(
    current: tuple[_Target, ...], original: tuple[_Target, ...] | None
) -> tuple[_Target, ...] | None:
    """Keep authored slots, including repeats, ahead of newly discovered contacts."""
    if not current:
        return () if original == () else None
    if not original:
        return current
    active, prior = set(current), set(original)
    retained = tuple(item for item in original if item in active)
    return retained + tuple(item for item in current if item not in prior)


def crossing_updates(
    graph: Network,
    dirty: set[Bond],
    *,
    authored: Directions | None = None,
    peers: Peers | None = None,
) -> Iterator[tuple[Bond, tuple[CDXMLElement, ...]]]:
    """Revisit spatial candidates and former crossings, including one-way references."""
    links: dict[Bond, list[CDXMLElement]] = {}
    previous: dict[Bond, tuple[CDXMLElement, ...]] = {}

    def current(one: Bond) -> list[CDXMLElement]:
        if one not in links:
            previous[one] = one.crossing_bonds
            links[one] = list(previous[one])
        return links[one]

    def update(one: Bond, other: Bond, crosses: bool) -> None:
        row = current(one)
        if crosses and other not in row:
            row.append(other)
        elif not crosses and other in row:
            row[:] = [ref for ref in row if ref is not other]

    checked: set[Bond] = set()
    for one in graph.ordered(dirty):
        checked.add(one)
        a, b = graph.segment(one)
        linked = {ref for ref in current(one) if isinstance(ref, Bond)}
        linked.update(incoming_crossings(one))
        if peers is not None:
            linked.update(peers(one))
        candidates = graph.candidates(one) | linked
        active = (
            other
            for other in candidates - checked
            if graph.has_segment(other)
            and other.parent is one.parent
            and one.id is not None
            and other.id is not None
        )
        for other in graph.ordered(active):
            hit = intersects(a, b, *graph.segment(other))
            if hit or other in linked:
                first, second = _directions(one, other, hit, authored)
                update(one, other, first)
                update(other, one, second)
    for bond, refs in links.items():
        if tuple(refs) == previous[bond]:
            continue
        if len(refs) > 1:
            # A cold point read can postpone several pair updates until the
            # graph is built. Use the same document order as initialization
            # whether contacts arrived together, separately or in reverse.
            # Preserve the slots of references outside this local drawing.
            local = {
                i: ref
                for i, ref in enumerate(refs)
                if isinstance(ref, Bond) and graph.has_segment(ref) and ref.parent is bond.parent
            }
            for i, ref in zip(local, graph.ordered(local.values()), strict=True):
                refs[i] = ref
        yield bond, tuple(refs)


def crossings(
    graph: Network,
    dirty: set[Bond],
    *,
    authored: Directions | None = None,
    peers: Peers | None = None,
) -> None:
    """Apply each accepted row only after the entire pair set has been evaluated."""
    for bond, refs in tuple(crossing_updates(graph, dirty, authored=authored, peers=peers)):
        bond.crossing_bonds = refs or None
