"""Shared coordination projections and their inverse on the logical first shell."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import combinations
from math import atan2, degrees, hypot, remainder, sqrt
from typing import TYPE_CHECKING

from .chemistry import BondKind, BondStyle
from .coordinates import Point
from .perspective import SpatialProjection, recognize
from .stereochemistry import StereoCenter, StereoClass, rotations

if TYPE_CHECKING:
    from .structure import Atom

# The projection uses a right-handed frame with y up. In both axial
# templates site 0 is above the metal and the equatorial sites turn
# counterclockwise as seen from 0.
_D = sqrt(0.5)
_X = sqrt(0.75)
TEMPLATES: dict[StereoClass, tuple[Point, ...]] = {
    StereoClass.SQUARE_PLANAR: ((_D, _D), (_D, -_D), (-_D, -_D), (-_D, _D)),
    StereoClass.TRIGONAL_BIPYRAMIDAL: ((0, 1), (1, 0), (-_X, 0.5), (-_X, -0.5), (0, -1)),
    StereoClass.OCTAHEDRAL: (
        (0, 1),
        (_X, -0.5),
        (_X, 0.5),
        (-_X, 0.5),
        (-_X, -0.5),
        (0, -1),
    ),
}


def is_coordination_metal(z: int) -> bool:
    """Elements eligible for stereochemical perception from a metal drawing."""
    return 21 <= z <= 30 or 39 <= z <= 48 or 57 <= z <= 80 or 89 <= z <= 112


@dataclass(frozen=True, slots=True)
class Tilt:
    """View with the metal plane or axis inclined towards the reader."""

    points: tuple[Point, ...]
    strokes: tuple[int, ...]


# Foreshorten the horizontal component of a square by cos(45°), then
# restore unit projected bond lengths. A head-on partial square can
# otherwise be indistinguishable from two or three sites of a bipyramid.
_SQUARE = Tilt(
    tuple((x * sqrt(2 / 3), y * sqrt(4 / 3)) for x, y in TEMPLATES[StereoClass.SQUARE_PLANAR]),
    (1, 1, -1, -1),
)
_BIPYRAMID = Tilt(TEMPLATES[StereoClass.TRIGONAL_BIPYRAMIDAL], (1, 0, 0, 0, -1))


def tilt(shape: StereoClass, slots: tuple[int, ...]) -> Tilt | None:
    """Disambiguate partial squares and T views using actual metal-end wedges."""
    if shape is StereoClass.SQUARE_PLANAR and len(slots) in (2, 3, 4):
        return _SQUARE
    if shape is StereoClass.TRIGONAL_BIPYRAMIDAL and set(slots) == {0, 1, 4}:
        return _BIPYRAMID
    return None


def projection(center: StereoCenter) -> tuple[Point, ...]:
    """Choose a view without changing which ligand occupies which site."""
    shape = center.geometry
    slots = tuple(i for i, j in enumerate(center.ligand_order) if j is not None)
    if len(slots) < center.capacity and (view := tilt(shape, slots)):
        return view.points
    points = TEMPLATES[shape]
    if shape is StereoClass.OCTAHEDRAL and slots in ((0, 1, 2, 5), (0, 3, 4, 5)):
        # Rotate by a quarter turn around the axial pair. Two equatorial
        # ligands on the same side project like a partial bipyramid.
        return (points[0], *points[2:-1], points[1], points[-1])
    return points


# In the inclined square z equals x. The TB and OH axes are perpendicular
# to their rings in space. Positive z points out of the page.
_SPATIAL = {
    StereoClass.SQUARE_PLANAR: SpatialProjection(
        _SQUARE.points, tuple(x for x, _ in _SQUARE.points)
    ),
    StereoClass.TRIGONAL_BIPYRAMIDAL: SpatialProjection(
        TEMPLATES[StereoClass.TRIGONAL_BIPYRAMIDAL],
        (1 / sqrt(8), 0.0, -sqrt(2), sqrt(2), -1 / sqrt(8)),
    ),
    StereoClass.OCTAHEDRAL: SpatialProjection(
        TEMPLATES[StereoClass.OCTAHEDRAL], tuple(z / sqrt(2) for z in (1, 1, -1, -1, 1, -1))
    ),
}


def spatial_projection(shape: StereoClass, degree: int) -> SpatialProjection | None:
    """A partial square can lack a wedge. Full TB/OH need a sign for the face."""
    if shape is StereoClass.SQUARE_PLANAR:
        return _SPATIAL[shape] if degree in (2, 3) else None
    view = _SPATIAL.get(shape)
    return view if view and degree == len(view.points) else None


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _minus(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1]


def depths(geometry: StereoClass, sites: list[Point]) -> tuple[int, ...]:
    """Choose depths consistent with the orientation of a supplied or generated view."""
    if geometry is StereoClass.SQUARE_PLANAR:
        if all(p != (0, 0) for p in sites):
            order = sorted(range(4), key=lambda j: atan2(sites[j][1], sites[j][0]))
            if (order[0] - order[2]) % 4 != 2:
                raise ValueError("2D coordinates contradict square-planar stereochemistry")
        return (0, 0, 0, 0)

    def sign(z: float) -> int:
        return 1 if z > 1e-6 else -1 if z < -1e-6 else 0

    # For a right-handed triad A, B, C, with axial A in the plane, the
    # coefficients of zB and zC in its determinant are C×A and A×B.
    axis = _minus(sites[0], sites[-1])
    if geometry is StereoClass.OCTAHEDRAL:
        b, c = _minus(sites[1], sites[3]), _minus(sites[2], sites[4])
        front, back = sign(_cross(c, axis)), sign(_cross(axis, b))
        return (0, front, back, -front, -back, 0)
    ring = sites[1:4]
    depths = [_cross(_minus(ring[(i + 1) % 3], ring[(i + 2) % 3]), axis) for i in range(3)]
    # The equatorial bond nearest the page plane remains a plain stroke.
    depths[min(range(3), key=lambda i: abs(depths[i]))] = 0
    return (0, *(sign(v) for v in depths), 0)


# ChemDraw rounds coordinates on save. Limit the error of *every* angle
# between a pair of bonds so that reordering the bonds cannot change a match.
_ANGLE_ERROR = 1.0
_ANGLES = {
    points: tuple(degrees(atan2(y, x)) for x, y in points)
    for points in (*TEMPLATES.values(), _SQUARE.points)
}
_STROKES = {BondStyle.SOLID: 0, BondStyle.WEDGE: 1, BondStyle.HASHED_WEDGE: -1}


def fit(
    template: tuple[Point, ...], vectors: Mapping[int, complex]
) -> tuple[int, tuple[complex, ...]] | None:
    """Align known sites of a supplied view. Return its face and all unit rays.

    Complex numbers represent x + iy in the same y-up plane as TEMPLATES.
    A reflection of that plane reverses the sign of spatial depth.
    """
    if not vectors or not all(vectors.values()):
        return None
    first = next(iter(vectors))
    for face in (1, -1):
        rays = tuple(complex(x, face * y) for x, y in template)
        rotation = vectors[first] / rays[first]
        aligned = tuple(ray * rotation / abs(rotation) for ray in rays)
        errors = [v / aligned[j] for j, v in vectors.items()]
        angles = [degrees(atan2(v.imag, v.real)) for v in errors]
        if max(angles) - min(angles) <= _ANGLE_ERROR:
            return face, aligned
    return None


def complete_rays(
    center: StereoCenter, vectors: Mapping[int, complex], count: int
) -> tuple[complex, ...]:
    """Fit virtual hydrogens into a supplied view, in local bond order."""
    expanded = StereoCenter(center.geometry, center.permutation, center.degree + count)
    standard = TEMPLATES[center.geometry]
    candidates = (tuple(standard[i] for i in order) for order in rotations(center.geometry))
    # Prefer the same view that a drawing from scratch would have used.
    # A different axial pair or equatorial starting site is also legitimate.
    for points in (projection(expanded), projection(center), *candidates):
        if matched := fit(points, vectors):
            _, aligned = matched
            return tuple(
                aligned[center.site_order.index(j)] for j in range(center.degree, expanded.degree)
            )
    return ()


def _alignments(
    points: tuple[Point, ...], rays: tuple[float, ...], tolerance: float
) -> Iterator[tuple[int, ...]]:
    """Place each incident bond in a different slot, up to rotation on the page."""
    angles = _ANGLES[points]
    # Each template is symmetric about a line in the page. Turning it
    # over gives the same set of directions, possibly after a rotation.
    for first in angles:
        rotation = rays[0] - first
        slots: list[int] = []
        low = high = 0.0
        for ray in rays:
            for j, angle in enumerate(angles):
                error = remainder(ray - rotation - angle, 360)
                if abs(error) <= tolerance:
                    low, high = min(low, error), max(high, error)
                    slots.append(j)
                    break
            else:
                break
        else:
            if high - low <= tolerance and len(set(slots)) == len(rays):
                yield tuple(slots)


def _orientations(
    shape: StereoClass,
    slots: tuple[int, ...],
    strokes: tuple[int | None, ...],
    expected: tuple[int, ...],
    spatial_face: int = 0,
) -> Iterator[tuple[int, ...]]:
    """Test both faces. The direction of a donor arrow never specifies a face."""
    for face in (spatial_face,) if spatial_face else (1, -1):
        if all(z is None or z == face * expected[j] for j, z in zip(slots, strokes, strict=True)):
            order = [-1] * len(expected)
            for index, slot in enumerate(slots):
                order[slot] = index
            if face < 0 and shape is not StereoClass.SQUARE_PLANAR:
                # Reflection reverses the equatorial cycle with both axial sites fixed.
                order[1:-1] = reversed(order[1:-1])
            yield tuple(order)
            if shape is StereoClass.SQUARE_PLANAR:
                return


def _completions(
    shape: StereoClass, order: tuple[int, ...], hydrogens: int
) -> Iterator[StereoCenter]:
    """Exchange identical virtual sites freely, keeping H distinct from vacancies."""
    holes = [j for j, ligand in enumerate(order) if ligand < 0]
    degree = len(order) - len(holes)
    base = StereoCenter(shape, 1, degree)
    for occupied in combinations(holes, hydrogens):
        filled = list(order)
        vacant = [j for j in holes if j not in occupied]
        for index, slot in enumerate((*occupied, *vacant), degree):
            filled[slot] = index
        yield base.remap(tuple(filled)).normalized(hydrogens)


@dataclass(frozen=True, slots=True)
class CoordinationView:
    """One observation of the first shell in incident-bond order, without object IDs."""

    shapes: tuple[StereoClass, ...]
    rays: tuple[float, ...]
    strokes: tuple[int | None, ...]
    hydrogens: int | None
    heights: tuple[float, ...] = ()
    radii: tuple[float, ...] = ()

    @classmethod
    def from_atom(cls, atom: Atom, *, spatial_frame: bool = False) -> CoordinationView | None:
        """Use local coordinates so translations and parent transforms cancel."""
        spec = atom.spec
        if not spec or spec.winding or atom.substituted:
            return None
        shapes = spec.coordination_projections
        if spatial_frame and spec.stereo_center and spec.stereo_center.geometry in _SPATIAL:
            shapes = (spec.stereo_center.geometry,)
        if not shapes:
            return None
        # A bonded, unplaced ligand is missing evidence, never a vacant site.
        if any(b.start is atom or b.end is atom for b in atom.molecule.relations.edges):
            return None
        edges = atom.molecule.incident(atom)
        if not 2 <= len(edges) <= 6:
            return None
        x, y = atom.local.origin
        rays: list[float] = []
        strokes: list[int | None] = []
        heights: list[float] = []
        radii: list[float] = []
        origin = spec.spatial.depth_cm if spec.spatial else 0.0
        aligned = not spec.spatial or hypot(*spec.spatial.offset_cm) < 1e-4
        for edge in edges:
            ligand = edge.end if edge.start is atom else edge.start
            if (
                ligand.molecule is not atom.molecule
                or not edge.visible
                or edge.atropisomer
                or (not spatial_frame and edge.spec and edge.spec.stereo_order)
                or edge.style is None
                or edge.style not in _STROKES
            ):
                return None
            if edge.order is BondKind.DATIVE and edge.style is BondStyle.SOLID:
                aligned = aligned and edge.end is atom
                strokes.append(None)
            elif edge.order == 1 and (edge.style is BondStyle.SOLID or edge.start is atom):
                strokes.append(_STROKES[edge.style])
            else:
                # A wedge narrow at the other end belongs to the ligand.
                return None
            u, v = ligand.local.origin
            if (u, v) == (x, y):
                return None
            rays.append(degrees(atan2(y - v, u - x)))
            spatial = ligand.spec.spatial if ligand.spec else None
            aligned = aligned and (not spatial or hypot(*spatial.offset_cm) < 1e-4)
            radius = hypot(u - x, v - y)
            radii.append(radius)
            heights.append(((spatial.depth_cm if spatial else 0.0) - origin) / radius)
        incoming = aligned and all(z is None for z in strokes)
        return cls(
            shapes,
            tuple(rays),
            tuple(strokes),
            spec.hydrogens,
            tuple(heights) if incoming else (),
            tuple(radii) if incoming else (),
        )

    def has_spatial_frame(self) -> bool:
        """Recognise projected xyz even if counted H and vacancies remain ambiguous."""
        if len(self.radii) in (5, 6) and any(self.heights):
            views = tuple(recognize(self.rays, self.radii))
            if views:
                return all(view.consistent(self.heights) for view in views)
        return bool(self.heights) and any(
            view.face(slots, self.heights)
            for shape in self.shapes
            if (view := spatial_projection(shape, len(self.rays)))
            for slots in _alignments(view.points, self.rays, _ANGLE_ERROR)
        )

    def _inclined(
        self, shape: StereoClass, tolerance: float, spatial: SpatialProjection | None
    ) -> Iterator[tuple[int, ...]]:
        if len(self.rays) > 4 or shape is StereoClass.OCTAHEDRAL:
            return
        # An isolated 109° angle cannot establish a square. In the absence
        # of actual wedges, require donor arrows and independent evidence
        # from either an explicit shape or a matching tilted plane.
        wedged = any(self.strokes)
        if not wedged and (
            shape is not StereoClass.SQUARE_PLANAR or not all(z is None for z in self.strokes)
        ):
            return
        points = _SQUARE.points if shape is StereoClass.SQUARE_PLANAR else _BIPYRAMID.points
        for slots in _alignments(points, self.rays, tolerance):
            if not wedged and len(self.shapes) != 1:
                if not spatial or not spatial.face(slots, self.heights):
                    continue
            if view := tilt(shape, slots):
                yield from _orientations(shape, slots, self.strokes, view.strokes)

    def _projections(self, tolerance: float) -> Iterator[tuple[StereoClass, tuple[int, ...]]]:
        for shape in self.shapes:
            template = TEMPLATES[shape]
            if not 0 <= (self.hydrogens or 0) <= len(template) - len(self.rays):
                continue
            if len(self.radii) == len(template) and len(template) >= 5:
                views = tuple(recognize(self.rays, self.radii))
                if views:
                    for view in views:
                        yield shape, view.order
                        if not view.consistent(self.heights):
                            yield (
                                shape,
                                (view.order[0], *reversed(view.order[1:-1]), view.order[-1]),
                            )
                    continue
            spatial = spatial_projection(shape, len(self.rays)) if self.heights else None
            for slots in _alignments(template, self.rays, tolerance):
                occupied = [p if i in slots else (0.0, 0.0) for i, p in enumerate(template)]
                face = (
                    spatial.face(slots, self.heights)
                    if spatial and spatial.points == template
                    else 0
                )
                for order in _orientations(
                    shape, slots, self.strokes, depths(shape, occupied), face
                ):
                    yield shape, order
            for order in self._inclined(shape, tolerance, spatial):
                yield shape, order

    def has_projected_depths(self) -> bool:
        """Veto tetrahedral reinterpretation of a slightly distorted metal projection.

        The possible bond angles are spaced by 30 degrees. A stroke pattern
        inside the nearest angular sector can still be a TB/OH drawing after
        editing. This relaxed check never assigns a permutation.
        """
        return any(self.strokes) and any(self._projections(15.0))

    def candidates(self) -> tuple[StereoCenter, ...]:
        """Deduplicate equivalent views, keeping distinct faces and site occupancies."""
        matches: set[StereoCenter] = set()
        for shape, order in self._projections(_ANGLE_ERROR):
            # An omitted count delegates H to valence perception. Without that
            # information an undrawn site cannot safely be called a vacancy.
            if self.hydrogens is None and -1 in order:
                return ()
            matches.update(_completions(shape, order, self.hydrogens or 0))
        return tuple(sorted(matches, key=lambda c: (c.geometry, c.permutation)))
