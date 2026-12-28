"""Ligand connectivity and flexible ring paths for automatic metal projections."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product
from math import atan2
from statistics import median

from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.crossings import intersects

from ...chemistry import BondKind, BondStyle
from ...importers.ligands import multidentate
from ...importers.model import Depiction


@dataclass(frozen=True, slots=True)
class Chelates:
    metal: int
    donors: tuple[int, ...]
    groups: tuple[frozenset[int], ...]
    chains: tuple[tuple[int, int, int, int], ...]

    @classmethod
    def of(cls, drawing: Depiction) -> Chelates:
        """Identify donors on the same ligand after removing the metal vertex."""
        metal = next(i for i, a in enumerate(drawing.atoms) if a.stereo_center)
        donors = tuple(
            b.begin for b in drawing.bonds if b.end == metal and b.order is BondKind.DATIVE
        )
        adj: list[list[int]] = [[] for _ in drawing.atoms]
        rigid: set[int] = set()
        for b in drawing.bonds:
            if metal in (b.begin, b.end):
                continue
            adj[b.begin].append(b.end)
            adj[b.end].append(b.begin)
            if b.order != 1 or b.style is not BondStyle.SOLID:
                rigid.update((b.begin, b.end))
        groups: list[frozenset[int]] = []
        chains: list[tuple[int, int, int, int]] = []
        for group, component in multidentate(metal, donors, adj.__getitem__):
            groups.append(frozenset(group))
            # The only bendable path handled here is a plain D–CH₂–CH₂–D chain.
            if len(group) != 2 or len(component) != 4 or rigid.intersection(component):
                continue
            a, end = group
            if len(adj[a]) != 1 or len(adj[end]) != 1:
                continue
            i, j = adj[a][0], adj[end][0]
            if i != j and all(
                len(adj[k]) == 2
                and drawing.atoms[k].plain_carbon
                and drawing.atoms[k].hydrogens == 2
                for k in (i, j)
            ):
                chains.append((a, i, j, end))
        return cls(metal, donors, tuple(groups), tuple(chains))

    def separations(self, points: tuple[Vec, ...]) -> int:
        """Count extra runs of each chelate in cyclic order around the metal."""

        def angle(i: int) -> float:
            ray = points[i] - points[self.metal]
            return atan2(ray.y, ray.x)

        ring = sorted(self.donors, key=angle)
        return sum(
            max(0, sum(j in group and ring[i - 1] not in group for i, j in enumerate(ring)) - 1)
            for group in self.groups
        )

    def paths(
        self, drawing: Depiction, points: tuple[Vec, ...], length: float
    ) -> Iterator[tuple[tuple[Vec, ...], float]]:
        """Keep donor sites fixed. Let short saturated bridges run outside the shell."""
        yield points, 1.0
        if not self.chains:
            return
        base = list(points)
        opposed: list[tuple[int, int, int, int]] = []
        for a, i, j, b in self.chains:
            u, v = points[a] - points[self.metal], points[b] - points[self.metal]
            chord = v - u
            axis = chord.unit()
            if u.unit().dot(v.unit()) < -0.999:
                # A trans pair stays collinear under every pinhole projection.
                opposed.append((a, i, j, b))
                continue
            normal = axis.right()
            outward = normal * (length if normal.dot(u + v) > 0 else -length)
            spread = axis * ((length - chord.length) / 2)
            base[i] = points[a] + outward - spread
            base[j] = points[b] + outward + spread

        def alternatives() -> Iterator[list[Vec]]:
            yield base
            if not opposed:
                return
            # Interleaved opposite pairs must cross. Route them together so
            # the intersection can be outside the arrows and atom labels.
            for height, spread in (
                (1.25, 0.1),
                (1.5, 0.0),
                (1.8, 0.2),
                (2.1, 0.35),
                (1.6, -0.45),
                (2.0, -0.5),
            ):
                for sides in product((1, -1), repeat=len(opposed)):
                    trial = base.copy()
                    for (a, i, j, b), side in zip(opposed, sides, strict=True):
                        axis = (points[b] - points[a]).unit()
                        offset = axis.right() * (side * height * length)
                        trial[i] = points[a] + offset - axis * (spread * length)
                        trial[j] = points[b] + offset + axis * (spread * length)
                    yield trial

        for trial in alternatives():
            if tuple(trial) == points or len(set(trial)) != len(points):
                continue
            segments = [(trial[e.begin], trial[e.end]) for e in drawing.bonds]
            if any(
                intersects(trial[start], trial[end], x, y)
                for a, i, j, b in self.chains
                for start, end in ((a, i), (i, j), (j, b))
                for edge, (x, y) in zip(drawing.bonds, segments, strict=True)
                if len(opposed) < 2 or edge.order is BondKind.DATIVE
            ):
                continue
            factor = length / median((x - y).length for x, y in segments)
            yield tuple(p * factor for p in trial), factor
