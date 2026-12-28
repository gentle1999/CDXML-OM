"""Local stereochemistry, independent of a renderer, file format or chemistry toolkit."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from itertools import permutations


class StereoClass(StrEnum):
    SQUARE_PLANAR = "SP"
    TRIGONAL_BIPYRAMIDAL = "TB"
    OCTAHEDRAL = "OH"
    ALLENE = "AL"


class AxialWinding(StrEnum):
    """Looking along a restricted bond, using the first ordered ligand at each end."""

    CLOCKWISE = "CW"
    COUNTERCLOCKWISE = "CCW"

    def flipped(self) -> AxialWinding:
        return self.COUNTERCLOCKWISE if self is self.CLOCKWISE else self.CLOCKWISE


# For permutation n, row n-1 gives the incident-bond indices in the standard
# orientation (permutation 1). In SP they trace the square. In TB and OH the
# first and last sites are axial and the ring runs counterclockwise as viewed
# from the first site. These are representatives modulo proper rotations.
_ORDERS: dict[StereoClass, tuple[tuple[int, ...], ...]] = {
    StereoClass.SQUARE_PLANAR: (
        (0, 1, 2, 3),
        (0, 2, 1, 3),
        (0, 1, 3, 2),
    ),
    StereoClass.TRIGONAL_BIPYRAMIDAL: (
        (0, 1, 2, 3, 4),
        (0, 1, 3, 2, 4),
        (0, 1, 2, 4, 3),
        (0, 1, 4, 2, 3),
        (0, 1, 3, 4, 2),
        (0, 1, 4, 3, 2),
        (0, 2, 3, 4, 1),
        (0, 2, 4, 3, 1),
        (1, 0, 2, 3, 4),
        (1, 0, 2, 4, 3),
        (1, 0, 3, 2, 4),
        (1, 0, 4, 2, 3),
        (1, 0, 3, 4, 2),
        (1, 0, 4, 3, 2),
        (2, 0, 1, 3, 4),
        (2, 0, 1, 4, 3),
        (3, 0, 1, 2, 4),
        (3, 0, 2, 1, 4),
        (2, 0, 4, 1, 3),
        (2, 0, 3, 1, 4),
    ),
    StereoClass.OCTAHEDRAL: (
        (0, 1, 2, 3, 4, 5),
        (0, 1, 4, 3, 2, 5),
        (0, 1, 2, 3, 5, 4),
        (0, 1, 2, 4, 3, 5),
        (0, 1, 2, 5, 3, 4),
        (0, 1, 2, 4, 5, 3),
        (0, 1, 2, 5, 4, 3),
        (0, 1, 3, 2, 4, 5),
        (0, 1, 3, 2, 5, 4),
        (0, 1, 4, 2, 3, 5),
        (0, 1, 5, 2, 3, 4),
        (0, 1, 4, 2, 5, 3),
        (0, 1, 5, 2, 4, 3),
        (0, 1, 3, 4, 2, 5),
        (0, 1, 3, 5, 2, 4),
        (0, 1, 5, 3, 2, 4),
        (0, 1, 4, 5, 2, 3),
        (0, 1, 5, 4, 2, 3),
        (0, 1, 3, 4, 5, 2),
        (0, 1, 3, 5, 4, 2),
        (0, 1, 4, 3, 5, 2),
        (0, 1, 5, 3, 4, 2),
        (0, 1, 4, 5, 3, 2),
        (0, 1, 5, 4, 3, 2),
        (0, 2, 3, 4, 5, 1),
        (0, 2, 3, 5, 4, 1),
        (0, 2, 4, 3, 5, 1),
        (0, 2, 5, 3, 4, 1),
        (0, 2, 4, 5, 3, 1),
        (0, 2, 5, 4, 3, 1),
    ),
}


# Two generators of the proper rotation group of each coordination polyhedron.
# A reflection of a square in its plane is a half turn in three dimensions.
# TB has a threefold axis and an equatorial half turn. OH has two quarter turns.
_ROTATIONS = {
    StereoClass.SQUARE_PLANAR: ((1, 2, 3, 0), (0, 3, 2, 1)),
    StereoClass.TRIGONAL_BIPYRAMIDAL: ((0, 2, 3, 1, 4), (4, 1, 3, 2, 0)),
    StereoClass.OCTAHEDRAL: ((0, 2, 3, 4, 1, 5), (1, 5, 2, 0, 4, 3)),
}


@cache
def _permutations(geometry: StereoClass) -> dict[tuple[int, ...], int]:
    """Index every equivalent view without identifying mirror images."""
    numbers: dict[tuple[int, ...], int] = {}
    for number, representative in enumerate(_ORDERS[geometry], 1):
        pending = [representative]
        while pending:
            sites = pending.pop()
            if sites in numbers:
                continue
            numbers[sites] = number
            for rotation in _ROTATIONS[geometry]:
                pending.append(tuple(sites[i] for i in rotation))
    return numbers


@cache
def rotations(geometry: StereoClass) -> tuple[tuple[int, ...], ...]:
    """All proper rotations of the first permutation (4, 5 or 6 sites)."""
    return tuple(order for order, number in _permutations(geometry).items() if number == 1)


@dataclass(frozen=True, slots=True)
class StereoCenter:
    """A local permutation in bond order. Zero denotes unspecified orientation."""

    geometry: StereoClass
    permutation: int
    degree: int

    def __post_init__(self) -> None:
        if self.geometry is StereoClass.ALLENE:
            maximum, minimum, capacity = 2, 2, 2
        else:
            orders = _ORDERS[self.geometry]
            maximum, minimum, capacity = len(orders), 2, len(orders[0])
        if not 0 <= self.permutation <= maximum or not minimum <= self.degree <= capacity:
            raise ValueError(f"invalid {self.geometry} permutation or ligand count")

    @property
    def tag(self) -> str:
        return f"@{self.geometry}{self.permutation or ''}"

    @property
    def capacity(self) -> int:
        return 2 if self.geometry is StereoClass.ALLENE else len(_ORDERS[self.geometry][0])

    def remap(self, indices: tuple[int, ...]) -> StereoCenter:
        """Map each source ligand index to its new index, including virtual sites."""
        if self.geometry is StereoClass.ALLENE:
            raise ValueError("allene winding depends on the terminal substituents")
        if sorted(indices) != list(range(self.capacity)):
            raise ValueError("expected a permutation of all coordination sites")
        if not self.permutation:
            return self
        order = _ORDERS[self.geometry][self.permutation - 1]
        number = _permutations(self.geometry)[tuple(indices[i] for i in order)]
        return StereoCenter(self.geometry, number, self.degree)

    def normalized(self, hydrogens: int = 0) -> StereoCenter:
        """Give equivalent unoccupied sites one number, keeping H distinct from vacancies."""
        if not 0 <= hydrogens <= self.capacity - self.degree:
            raise ValueError("invalid hydrogen count for coordination geometry")
        if self.capacity - self.degree < 2 or not self.permutation:
            return self
        split = self.degree + hydrogens
        return min(
            (
                self.remap((*range(self.degree), *h, *empty))
                for h in permutations(range(self.degree, split))
                for empty in permutations(range(split, self.capacity))
            ),
            key=lambda center: center.permutation,
        )

    @property
    def site_order(self) -> tuple[int, ...]:
        """Local indices in geometric order. Real bonds precede bracket H, then vacancies."""
        if not self.permutation or self.geometry is StereoClass.ALLENE:
            return ()
        return _ORDERS[self.geometry][self.permutation - 1]

    @property
    def ligand_order(self) -> tuple[int | None, ...]:
        """Occupied coordination sites, with vacancies or implicit H as None."""
        return tuple(i if i < self.degree else None for i in self.site_order)
