"""Axial stereochemistry for restricted single bonds and even cumulenes."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..chemistry import BondStyle
from ..coordinates import Point
from ..cumulene import terminals
from ..stereochemistry import AxialWinding, StereoCenter, StereoClass
from . import coordination
from ._rdkit import Bond, Chemistry, Molecule
from .model import DepictionBond

ATROP = {
    "STEREOATROPCW": AxialWinding.CLOCKWISE,
    "STEREOATROPCCW": AxialWinding.COUNTERCLOCKWISE,
}


def neighbors(mol: Molecule, center: int, exclude: Bond) -> tuple[Bond, ...]:
    return tuple(b for b in mol.GetAtomWithIdx(center).GetBonds() if b.GetIdx() != exclude.GetIdx())


def relative_winding(mol: Molecule, axis: Bond, sense: AxialWinding) -> AxialWinding:
    """Convert between RDKit's lower atom index and our persistent bond order."""
    for end in (axis.GetBeginAtomIdx(), axis.GetEndAtomIdx()):
        ligands = [b.GetOtherAtomIdx(end) for b in neighbors(mol, end, axis)]
        if len(ligands) not in (1, 2):
            raise ValueError(f"invalid atropisomeric axis at bond {axis.GetIdx()}")
        if len(ligands) == 2 and ligands[0] > ligands[1]:
            sense = sense.flipped()
    return sense


def _strokes(
    left: tuple[int, tuple[Bond, ...]],
    right: tuple[int, tuple[Bond, ...]],
    clockwise: bool,
    points: tuple[Point, ...],
) -> Iterator[tuple[Bond, int, BondStyle]]:
    """Read the depth of one end against the in-plane side of the other."""
    for (near, edges), (far, opposite) in ((left, right), (right, left)):
        x, y = points[far]
        dx, dy = x - points[near][0], y - points[near][1]
        sides: list[bool] = []
        for other in opposite:
            rx, ry = points[other.GetOtherAtomIdx(far)]
            cross = dx * (ry - y) - dy * (rx - x)
            if abs(cross) <= 1e-8 or (cross > 0) in sides:
                raise ValueError("2D coordinates contradict axial stereochemistry")
            sides.append(cross > 0)
        # Screen y grows down. Exchanging the two ligands on either
        # end inverts the sense, viewing the axis from the other end does not.
        for index, edge in enumerate(edges):
            front = (sides[0] == clockwise) != bool(index)
            yield edge, near, BondStyle.WEDGE if front else BondStyle.HASHED_WEDGE


def _flanks(
    strokes: Iterator[tuple[Bond, int, BondStyle]],
    bonds: tuple[DepictionBond, ...],
    styles: dict[int, tuple[int, BondStyle]],
) -> None:
    candidate: tuple[int, int, BondStyle] | None = None
    marked = False
    for edge, near, expected in strokes:
        j = edge.GetIdx()
        row = bonds[j]
        if row.style is BondStyle.WAVY and row.order != 2:
            raise ValueError(f"conflicting axial stereochemistry on bond {j}")
        if row.begin == near and row.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE):
            if row.style is not expected:
                raise ValueError(f"wedge and axial stereochemistry disagree on bond {j}")
            marked = True
        elif (
            candidate is None
            and row.order == 1
            and row.style is BondStyle.SOLID
            and j not in styles
        ):
            candidate = (j, near, expected)
    if not marked:
        if candidate is None:
            raise ValueError("cannot assign a wedge to the stereogenic axis")
        j, near, expected = candidate
        styles[j] = (near, expected)


def prepare_axes(
    chem: Chemistry,
    mol: Molecule,
    requested: dict[int, str],
    points: tuple[Point, ...] | None,
) -> None:
    """Check original directions before aromatic edges become single or double."""
    for index, tag in requested.items():
        axis = mol.GetBondWithIdx(index)
        a, b = axis.GetBeginAtomIdx(), axis.GetEndAtomIdx()
        left, right = neighbors(mol, a, axis), neighbors(mol, b, axis)
        if (
            str(axis.GetStereo()) != tag
            or not axis.HasProp("_CIPCode")
            or any(str(mol.GetAtomWithIdx(i).GetHybridization()) != "SP2" for i in (a, b))
            or any(axis.IsInRingSize(n) for n in range(3, 8))
            or any(
                str(e.GetBondType()) not in ("SINGLE", "DOUBLE", "AROMATIC")
                for e in (*left, *right)
            )
        ):
            raise ValueError(f"invalid atropisomeric axis at bond {index}")
        winding = relative_winding(mol, axis, ATROP[tag])
        if points is not None:
            for edge, near, style in _strokes(
                (a, left), (b, right), winding is AxialWinding.CLOCKWISE, points
            ):
                if edge.GetBeginAtomIdx() != near:
                    continue
                direction = edge.GetBondDir()
                if direction in (chem.BondDir.BEGINWEDGE, chem.BondDir.BEGINDASH) and (
                    (direction == chem.BondDir.BEGINWEDGE) != (style is BondStyle.WEDGE)
                ):
                    raise ValueError(
                        f"wedge and axial stereochemistry disagree on bond {edge.GetIdx()}"
                    )
        for edge in (*left, *right):
            # Older RDKit versions may wedge the aromatic edge that becomes
            # a double bond. Choose a legal stroke again after kekulization.
            if (
                edge.GetIsAromatic()
                and edge.GetBeginAtomIdx() in (a, b)
                and (edge.GetBondDir() in (chem.BondDir.BEGINWEDGE, chem.BondDir.BEGINDASH))
            ):
                edge.SetBondDir(chem.BondDir.NONE)


def allene_ends(
    mol: Molecule, i: int
) -> tuple[tuple[int, tuple[int, ...]], tuple[int, tuple[int, ...]]]:
    def contacts(vertex: int) -> Iterator[tuple[int, int, object]]:
        for link in mol.GetAtomWithIdx(vertex).GetBonds():
            order = {"SINGLE": 1, "DOUBLE": 2}.get(str(link.GetBondType()))
            yield link.GetIdx(), link.GetOtherAtomIdx(vertex), order

    return terminals(i, contacts)


def _allene(
    mol: Molecule,
    i: int,
    center: StereoCenter,
    points: tuple[Point, ...],
    bonds: tuple[DepictionBond, ...],
    styles: dict[int, tuple[int, BondStyle]],
) -> None:
    (a, near), (b, far) = allene_ends(mol, i)
    left = tuple(mol.GetBondWithIdx(j) for j in near)
    right = tuple(mol.GetBondWithIdx(j) for j in far)
    if not center.permutation:
        return
    # Superimpose the terminal substituents as in SMILES. With one H
    # on each end their order is [left, H, H, right]. Screen y grows down.
    clockwise = (center.permutation == 1) != (len(right) == 1)
    _flanks(_strokes((a, left), (b, right), clockwise, points), bonds, styles)


def project(
    mol: Molecule,
    centers: dict[int, StereoCenter],
    points: tuple[Point, ...],
    bonds: tuple[DepictionBond, ...],
    *,
    replay: bool = False,
) -> tuple[DepictionBond, ...]:
    """Capture only the local order involved in a non-tetrahedral configuration."""
    styles = coordination.styles(mol, centers, points, bonds, replay=replay)
    ordered: set[int] = set()
    axes: dict[int, AxialWinding] = {}
    for i, center in centers.items():
        if center.geometry is StereoClass.ALLENE:
            _allene(mol, i, center, points, bonds, styles)
        else:
            ordered.update(b.GetIdx() for b in mol.GetAtomWithIdx(i).GetBonds())
    for axis in mol.GetBonds():
        if direction := ATROP.get(str(axis.GetStereo())):
            if bonds[axis.GetIdx()].order != 1 or bonds[axis.GetIdx()].style is not BondStyle.SOLID:
                raise ValueError(f"invalid atropisomeric bond {axis.GetIdx()}")
            winding = relative_winding(mol, axis, direction)
            axes[axis.GetIdx()] = winding
            ordered.add(axis.GetIdx())
            a, b = axis.GetBeginAtomIdx(), axis.GetEndAtomIdx()
            left, right = neighbors(mol, a, axis), neighbors(mol, b, axis)
            ordered.update(edge.GetIdx() for edge in (*left, *right))
            strokes = _strokes((a, left), (b, right), winding is AxialWinding.CLOCKWISE, points)
            _flanks(strokes, bonds, styles)
    if not ordered and not styles:
        return bonds
    result = list(bonds)
    for j, (start, style) in styles.items():
        row = bonds[j]
        end = row.end if start == row.begin else row.begin
        result[j] = replace(row, begin=start, end=end, style=style)
    for rank, j in enumerate(sorted(ordered), 1):
        result[j] = replace(result[j], stereo_order=rank, atropisomer=axes.get(j))
    return tuple(result)
