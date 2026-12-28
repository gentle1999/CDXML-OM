"""Fit independent bidentate ligand drawings around a projected metal centre."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from ._rdkit import Chemistry, Depictor, Molecule


def multidentate(
    metal: int, donors: tuple[int, ...], neighbors: Callable[[int], Iterable[int]]
) -> Iterator[tuple[tuple[int, ...], set[int]]]:
    """Find donors that stay connected when the metal is removed."""
    seen = {metal}
    for start in donors:
        if start in seen:
            continue
        pending = [start]
        component: set[int] = set()
        while pending:
            vertex = pending.pop()
            if vertex in seen:
                continue
            seen.add(vertex)
            component.add(vertex)
            pending.extend(neighbors(vertex))
        group = tuple(j for j in donors if j in component)
        if len(group) > 1:
            yield group, component


@dataclass(frozen=True, slots=True)
class Ligand:
    """Positions relative to the oriented donor chord, with the metal above it."""

    first: int
    last: int
    points: tuple[tuple[int, complex], ...]

    def place(self, pins: dict[int, complex]) -> None:
        start = pins[self.first]
        chord = pins[self.last] - start
        side = (-start / chord).imag
        if abs(side) < 1e-8:
            # There is no exterior half-plane for a projected trans pair.
            return
        for i, p in self.points:
            pins[i] = start + (p if side > 0 else p.conjugate()) * chord


def templates(chem: Chemistry, depictor: Depictor, mol: Molecule, metal: int) -> tuple[Ligand, ...]:
    """Draw each chelate around its own temporary ring closure, once per input.

    A joint ring layout can superpose several bidentate ligands at a metal.
    The copy is used only to obtain local shapes. The real molecule keeps its
    original graph and receives wedges only after fitting these shapes.
    """

    def neighbors(i: int) -> Iterator[int]:
        for b in mol.GetAtomWithIdx(i).GetBonds():
            yield b.GetOtherAtomIdx(i)

    donors = tuple(neighbors(metal))
    pairs = [
        (group[0], group[1], members)
        for group, members in multidentate(metal, donors, neighbors)
        if len(group) == 2 and len(members) > 2
    ]
    if not pairs:
        return ()
    trial = chem.RWMol(mol)
    trial.GetAtomWithIdx(metal).SetChiralTag(chem.ChiralType.CHI_UNSPECIFIED)
    for i in donors:
        trial.RemoveBond(metal, i)
    closures: list[int] = []
    for first, last, _ in pairs:
        anchor = trial.AddAtom(chem.Atom("*"))
        closures.append(anchor)
        trial.AddBond(first, anchor, chem.BondType.SINGLE)
        # A branch or a ring on both donors can put outer vertices of
        # neighboring chelates almost on top of one another. A two-vertex
        # closure opens the donor chord without deforming the ligand rings.
        if mol.GetAtomWithIdx(first).GetDegree() > 2 and mol.GetAtomWithIdx(last).GetDegree() > 2:
            other = trial.AddAtom(chem.Atom("*"))
            trial.AddBond(anchor, other, chem.BondType.SINGLE)
            anchor = other
        trial.AddBond(last, anchor, chem.BondType.SINGLE)
    try:
        trial.UpdatePropertyCache(strict=False)
        index = depictor.Compute2DCoords(trial, forceRDKit=True, canonOrient=False)
    except RuntimeError:
        return ()
    conf = trial.GetConformer(index)

    def point(i: int) -> complex:
        p = conf.GetAtomPosition(i)
        return complex(p.x, p.y)

    result: list[Ligand] = []
    for (first, last, members), anchor in zip(pairs, closures, strict=True):
        start = point(first)
        chord = point(last) - start
        if abs(chord) < 1e-8:
            continue
        side = ((point(anchor) - start) / chord).imag
        if abs(side) < 1e-8:
            continue
        positions: list[tuple[int, complex]] = []
        for j in sorted(members - {first, last}):
            relative = (point(j) - start) / chord
            positions.append((j, relative if side > 0 else relative.conjugate()))
        result.append(Ligand(first, last, tuple(positions)))
    return tuple(result)
