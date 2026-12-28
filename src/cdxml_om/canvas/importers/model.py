"""Immutable molecular drawings shared by the input adapters."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from math import dist, isfinite
from statistics import median
from typing import TypeAlias

from ..chemistry import (
    AtomConfiguration,
    BondConfiguration,
    BondKind,
    BondStyle,
    TetrahedralWinding,
)
from ..coordinates import ORIGIN, Point, positive
from ..stereochemistry import AxialWinding, StereoCenter


@dataclass(frozen=True, slots=True)
class DepictionAtom:
    """One atom. Hydrogens on separate graph vertices are counted only there."""

    symbol: str
    atomic_number: int
    charge: int
    isotope: int
    hydrogens: int
    radical_electrons: int
    position: Point
    atom_map: int = 0
    cip: AtomConfiguration | None = None
    winding: TetrahedralWinding | None = None
    stereo_center: StereoCenter | None = None
    depth: float | None = None

    @property
    def plain_carbon(self) -> bool:
        return self.atomic_number == 6 and not (
            self.charge or self.isotope or self.radical_electrons
        )


@dataclass(frozen=True, slots=True)
class DepictionBond:
    """Endpoints index Depiction.atoms. A stereo wedge starts at its narrow end."""

    begin: int
    end: int
    order: int | BondKind
    style: BondStyle
    cip: BondConfiguration | None = None
    atropisomer: AxialWinding | None = None
    stereo_order: int | None = None


@dataclass(frozen=True, slots=True)
class Depiction:
    """Rows in source index order, centred at the origin with y increasing down."""

    atoms: tuple[DepictionAtom, ...]
    bonds: tuple[DepictionBond, ...]

    @property
    def planar_acceptor(self) -> int | None:
        """A single, unconfigured acceptor with terminal donors and no spatial evidence."""
        if len(self.bonds) < 3 or len(self.bonds) + 1 != len(self.atoms):
            return None
        index = self.bonds[0].end
        if any(b.order is not BondKind.DATIVE or b.end != index for b in self.bonds):
            return None
        if any(row.stereo_center or row.depth is not None for row in self.atoms):
            return None
        return index


ViewSelector: TypeAlias = Callable[[Iterator[Depiction]], Depiction | None]


@dataclass(frozen=True, slots=True)
class ReactionDepiction:
    """Separate molecular drawings in reactant, product and agent template order."""

    reactants: tuple[Depiction, ...]
    products: tuple[Depiction, ...]
    agents: tuple[Depiction, ...]


def normalize(
    points: tuple[Point, ...], edges: tuple[tuple[int, int], ...], *, fallback: float = 1.0
) -> tuple[Point, ...]:
    """Centre the atom bounds and divide by the median bond length.

    The caller supplies the axis convention. Without bonds, fallback gives
    the length of one normalized unit in the input coordinate system.
    """
    if not points:
        raise ValueError("cannot normalize an empty drawing")
    for index, (x, y) in enumerate(points):
        if not isfinite(x) or not isfinite(y):
            raise ValueError(f"non-finite coordinates for atom {index}")
    if len(set(points)) != len(points):
        raise ValueError("degenerate 2D coordinates contain coincident atoms")
    lengths: list[float] = []
    for begin, end in edges:
        if (
            type(begin) is not int
            or type(end) is not int
            or not 0 <= begin < len(points)
            or not 0 <= end < len(points)
            or begin == end
        ):
            raise ValueError(f"invalid bond endpoints {begin} and {end}")
        lengths.append(dist(points[begin], points[end]))
    scale = positive(median(lengths) if lengths else fallback)
    if len(points) == 1:
        return (ORIGIN,)
    xs, ys = zip(*points, strict=True)
    cx, cy = min(xs) / 2 + max(xs) / 2, min(ys) / 2 + max(ys) / 2
    result = tuple(((x - cx) / scale, (y - cy) / scale) for x, y in points)
    if not all(isfinite(x) and isfinite(y) for x, y in result) or len(set(result)) != len(result):
        raise ValueError("degenerate normalized coordinates")
    return result
