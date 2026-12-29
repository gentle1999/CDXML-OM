"""Reference geometry for an upright annotation between two rotating bonds."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, tau

from cdxml_om._generated.enums import BondOrder
from cdxml_om._generated.models import Text
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.markers import Hint, Sector
from cdxml_om.geometry.coordinates import Coordinates
from cdxml_om.geometry.primitives import Vec, corners
from cdxml_om.geometry.structure.network import Edge, spacing
from cdxml_om.geometry.text.styles import styles


def _angle(a: Vec, b: Vec) -> float:
    return atan2(a.cross(b), a.dot(b))


def sector_sides(offset: Vec, rays: tuple[Vec, ...]) -> tuple[int, int]:
    """Indices of the directed bonds immediately on either side of this label."""
    order = sorted(range(len(rays)), key=lambda i: _angle(offset, rays[i]) % tau)
    return order[-1], order[0]


def saved_sides(text: Text, count: int) -> tuple[int, int] | None:
    """A crossing can put the label outside its authored sector. Store only ordinals."""
    hints = [row for row in text.annotations if row.keyword == Hint.SECTOR]
    if len(hints) != 1:
        return None
    value = text.document.__cdxml_marker__(hints[0])
    if isinstance(value, Sector) and value.count == count:
        return value.left, value.right
    return None


@dataclass(frozen=True, slots=True)
class TagOrigin:
    """An upright tag in the sector between two incident bonds."""

    center: Vec
    size: Vec
    rays: tuple[Vec, ...]
    em: float = 10.0

    def sweep(self, rays: tuple[Vec, ...], sides: tuple[int, int] | None = None) -> Vec:
        """Keep the manual offset from the moving sector bisector.

        Round each absolute placement before taking their difference. A partial
        drag, even across a save, then has the same sum as a single movement.
        """
        left, right = sides or sector_sides(self.center, self.rays)
        # Reserve the two half-extents of an upright glyph box and a third
        # of an em of clearance. The authored displacement is left intact.
        radius = (self.size.x + self.size.y) / 2 + self.em / 3

        def placement(directions: tuple[Vec, ...]) -> Vec:
            start, end = directions[left], directions[right]
            half_angle = (_angle(start, end) % tau) / 2
            vector = start.unit().rotate(half_angle) * radius
            # Subtracting two page coordinates can put the same half-cent
            # on either side of a rounding boundary after a translation.
            return Vec(round(round(vector.x, 10), 2), round(round(vector.y, 10), 2))

        return placement(rays) - placement(self.rays)


def atom_shift(
    center: Vec,
    box: BoundingBox,
    text: Text,
    coords: Coordinates,
    rays: tuple[Vec, ...],
    after: tuple[Vec, ...],
    *,
    sides: tuple[int, int] | None = None,
) -> Vec:
    """Return the displacement relative to the atom, keeping text upright."""
    start, end = corners(box)
    relative = (start + end) * 0.5 - center
    if len(rays) < 2 or len(rays) != len(after) or relative.length < 1e-6 or rays == after:
        return Vec(0, 0)
    em = max((style.size for _, style in styles(text, None, coords)), default=10.0)
    return TagOrigin(relative, end - start, rays, em).sweep(
        after, sides or saved_sides(text, len(rays))
    )


@dataclass(frozen=True, slots=True)
class TrackOrigin:
    """Authored offset from a bond midpoint, independent of later measurements."""

    offset: Vec
    normal: Vec
    gap: float

    @staticmethod
    def separation(edge: Edge) -> float:
        """Distance to the outer track with this edge's actual pen and length."""
        if edge.stroke_order in (BondOrder.DOUBLE, BondOrder.AROMATIC, BondOrder.TRIPLE):
            return spacing(edge)
        return 0.0

    def at(self, edge: Edge) -> Vec:
        """Transport a label centre in the bond axes while keeping its glyphs upright.

        Both components can be recovered from the current frame after a save.
        The perpendicular distance also follows a change of outer stroke spacing.
        """
        along = self.offset.cross(self.normal)
        distance = self.offset.dot(self.normal)
        change = self.separation(edge) - self.gap
        clearance = distance + (change if distance > 0 else -change)
        direction = edge.vector.unit()
        return direction * along + direction.right() * clearance
