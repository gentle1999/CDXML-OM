"""Translate between RDKit graph stereochemistry and one concrete 2D drawing."""

from __future__ import annotations

from enum import Enum, auto
from math import hypot

from ..chemistry import TetrahedralWinding
from ..coordinates import Point
from ._rdkit import Bond, Chemistry, Conformer, Molecule

TETRAHEDRAL = {
    "CHI_TETRAHEDRAL_CW": TetrahedralWinding.CLOCKWISE,
    "CHI_TETRAHEDRAL_CCW": TetrahedralWinding.COUNTERCLOCKWISE,
}
_WEDGES = {"BEGINWEDGE", "BEGINDASH"}


class Pose(Enum):
    """The input geometry determines which wedge decisions can be retained."""

    SUPPLIED = auto()
    REDRAWN = auto()
    GENERATED = auto()


def _axis_ends(mol: Molecule) -> set[int]:
    return {
        i
        for b in mol.GetBonds()
        if str(b.GetStereo()) in ("STEREOATROPCW", "STEREOATROPCCW")
        for i in (b.GetBeginAtomIdx(), b.GetEndAtomIdx())
    }


def _restore_directions(chem: Chemistry, mol: Molecule, conf: Conformer) -> None:
    """Recover the original MDL strokes without clearing live directions or E/Z."""
    if not any(
        b.HasProp("_MolFileBondStereo") or b.HasProp("_MolFileBondCfg") for b in mol.GetBonds()
    ):
        return
    # ReapplyMolBlockWedging also resets stereo on other bonds. Read its
    # result on a disposable copy and prefer an explicitly rewedged centre.
    saved = chem.Mol(mol)
    chem.ReapplyMolBlockWedging(saved)
    directed = {
        b.GetBeginAtomIdx() for b in mol.GetBonds() if str(b.GetBondDir()) in _WEDGES | {"UNKNOWN"}
    }
    axial_ends = _axis_ends(mol)
    for bond in saved.GetBonds():
        direction = str(bond.GetBondDir())
        if direction not in _WEDGES | {"UNKNOWN", "EITHERDOUBLE"}:
            continue
        live = mol.GetBondWithIdx(bond.GetIdx())
        if live.GetBondDir() != chem.BondDir.NONE:
            continue
        if direction in _WEDGES:
            i = live.GetBeginAtomIdx()
            if i in directed or i in axial_ends:
                # An axial flank depends on the selected view. WedgeMolBonds
                # will choose its direction from the axis itself.
                continue
            if str(mol.GetAtomWithIdx(i).GetChiralTag()) in TETRAHEDRAL:
                # Keep the MDL choice of edge. A different or reflected 2D
                # conformer can require the opposite stroke on that edge.
                chem.WedgeBond(live, i, conf)
                continue
        live.SetBondDir(bond.GetBondDir())


def _read_selenoxides(chem: Chemistry, mol: Molecule, conf: Conformer) -> None:
    """Recover pyramidal Se(IV) when RDKit's wedge reader skips the lone pair."""
    for bond in mol.GetBonds():
        if str(bond.GetBondDir()) not in _WEDGES:
            continue
        i = bond.GetBeginAtomIdx()
        atom = mol.GetAtomWithIdx(i)
        if (
            atom.GetAtomicNum() != 34
            or atom.GetFormalCharge()
            or atom.GetDegree() != 3
            or atom.GetChiralTag() != chem.ChiralType.CHI_UNSPECIFIED
            or not any(str(b.GetBondType()) == "DOUBLE" for b in atom.GetBonds())
        ):
            continue
        # Ask the forward writer which stroke the same bond and conformer
        # require for clockwise winding. CIP priority is independent of this.
        direction = bond.GetBondDir()
        atom.SetChiralTag(chem.ChiralType.CHI_TETRAHEDRAL_CW)
        bond.SetBondDir(chem.BondDir.NONE)
        chem.WedgeBond(bond, i, conf)
        if str(bond.GetBondDir()) not in _WEDGES:
            raise ValueError(f"cannot read a selenium wedge at atom {i}")
        if bond.GetBondDir() != direction:
            atom.SetChiralTag(chem.ChiralType.CHI_TETRAHEDRAL_CCW)
        bond.SetBondDir(direction)


def read_directions(chem: Chemistry, mol: Molecule, conf: Conformer) -> None:
    _restore_directions(chem, mol, conf)
    # On an amide axis the same stroke can otherwise create an additional
    # tetrahedral nitrogen. Only the restricted single bond owns this depth.
    axial = {i: mol.GetAtomWithIdx(i).GetChiralTag() for i in _axis_ends(mol)}
    chem.AssignChiralTypesFromBondDirs(mol, conf.GetId(), replaceExistingTags=False)
    for i, tag in axial.items():
        mol.GetAtomWithIdx(i).SetChiralTag(tag)
    _read_selenoxides(chem, mol, conf)


def assign_cip(chem: Chemistry, mol: Molecule) -> None:
    """Discard cached and map-dependent legacy labels before assigning chemical CIP."""
    for i in range(mol.GetNumAtoms()):
        mol.GetAtomWithIdx(i).ClearProp("_CIPCode")
    for bond in mol.GetBonds():
        bond.ClearProp("_CIPCode")
    chem.AssignCIPLabels(mol)


def wedges(chem: Chemistry, mol: Molecule, conf: Conformer, *, pose: Pose) -> None:
    tags = {
        i: tag
        for i in range(mol.GetNumAtoms())
        if (tag := str(mol.GetAtomWithIdx(i).GetChiralTag())) in TETRAHEDRAL
    }
    if pose is not Pose.SUPPLIED and tags:
        # A wedge copied from another view can point the wrong way after
        # layout. Its graph tag is independent of those old coordinates.
        for bond in mol.GetBonds():
            if str(bond.GetBondDir()) in _WEDGES and (
                bond.GetBeginAtomIdx() in tags or bond.GetEndAtomIdx() in tags
            ):
                bond.SetBondDir(chem.BondDir.NONE)
                # A wedge from a real 2D pose identifies the preferred edge.
                # Without that pose only the graph tag is trustworthy.
                if pose is Pose.REDRAWN and (start := bond.GetBeginAtomIdx()) in tags:
                    chem.WedgeBond(bond, start, conf)
    directed = {
        b.GetIdx(): b.GetBondDir() for b in mol.GetBonds() if str(b.GetBondDir()) in _WEDGES
    }
    # Axial strokes have their own projection. In particular, an amide
    # nitrogen can sit between two different candidate axes.
    if tags:
        axes = [
            (b, b.GetStereo())
            for b in mol.GetBonds()
            if str(b.GetStereo()) in ("STEREOATROPCW", "STEREOATROPCCW")
        ]
        for axis, _ in axes:
            axis.SetStereo(chem.BondStereo.STEREONONE)
        chem.WedgeMolBonds(mol, conf)
        for axis, sense in axes:
            axis.SetStereo(sense)
    if pose is Pose.SUPPLIED:
        for index, direction in directed.items():
            if mol.GetBondWithIdx(index).GetBondDir() != direction:
                raise ValueError(f"wedge and stereochemistry disagree on bond {index}")
    drawn = {b.GetBeginAtomIdx() for b in mol.GetBonds() if str(b.GetBondDir()) in _WEDGES}
    drawn.difference_update(_axis_ends(mol))
    if tags.keys() - drawn:
        raise ValueError("cannot assign a wedge to every tetrahedral stereocentre")
    if not drawn:
        return
    # Read only the drawing. Leave the source graph tags and CIP labels intact.
    check = chem.Mol(mol)
    for i in drawn:
        check.GetAtomWithIdx(i).SetChiralTag(chem.ChiralType.CHI_UNSPECIFIED)
    chem.AssignChiralTypesFromBondDirs(check, conf.GetId(), replaceExistingTags=True)
    _read_selenoxides(chem, check, check.GetConformer(conf.GetId()))
    for i in drawn:
        if str(check.GetAtomWithIdx(i).GetChiralTag()) != tags.get(i, "CHI_UNSPECIFIED"):
            raise ValueError(f"wedge and stereochemistry disagree at atom {i}")


def crossed_bonds(chem: Chemistry, mol: Molecule) -> set[int]:
    """Cross unassigned stereogenic doubles unless a wavy neighbour marks them."""
    crossed = {
        info.centeredOn
        for info in chem.FindPotentialStereo(mol)
        if str(info.type) == "Bond_Double" and str(info.specified) == "Unspecified"
    }
    wavy = {
        i
        for b in mol.GetBonds()
        if str(b.GetBondType()) == "SINGLE" and str(b.GetBondDir()) == "UNKNOWN"
        for i in (b.GetBeginAtomIdx(), b.GetEndAtomIdx())
    }
    ranks = None
    for bond in mol.GetBonds():
        if str(bond.GetBondType()) != "DOUBLE":
            continue
        index = bond.GetIdx()
        stereo = str(bond.GetStereo())
        if stereo not in ("STEREONONE", "STEREOANY") and not bond.HasProp("_CIPCode"):
            # Only graph-distinguishable groups (including atom maps) can
            # support relative sides without a chemical E/Z descriptor.
            if ranks is None:
                ranks = chem.CanonicalRankAtoms(mol, breakTies=False)
            for i in (bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()):
                atom = mol.GetAtomWithIdx(i)
                sides = {
                    ranks[e.GetOtherAtomIdx(i)] for e in atom.GetBonds() if e.GetIdx() != index
                }
                if len(sides) != atom.GetDegree() - 1:
                    raise ValueError(f"non-stereogenic double bond at index {index}")
        # Some RDKit releases report each edge of a cumulene as an
        # unassigned alkene. An individual edge has no independent E/Z.
        if index in crossed and any(
            other.GetIdx() != index and str(other.GetBondType()) == "DOUBLE"
            for end in (bond.GetBeginAtomIdx(), bond.GetEndAtomIdx())
            for other in mol.GetAtomWithIdx(end).GetBonds()
        ):
            crossed.discard(index)
        if str(bond.GetBondDir()) in ("UNKNOWN", "EITHERDOUBLE"):
            crossed.add(index)
        elif bond.GetBeginAtomIdx() in wavy or bond.GetEndAtomIdx() in wavy:
            if stereo not in ("STEREONONE", "STEREOANY"):
                raise ValueError(f"conflicting double bond stereochemistry at index {index}")
            crossed.discard(index)
        elif stereo == "STEREOANY":
            crossed.add(index)
        if index in crossed and (
            stereo not in ("STEREONONE", "STEREOANY") or bond.HasProp("_CIPCode")
        ):
            raise ValueError(f"conflicting double bond stereochemistry at index {index}")
    return crossed


def validate_geometry(mol: Molecule, bond: Bond, points: tuple[Point, ...]) -> None:
    """Check both substituents at each end against RDKit's actual stereo references."""
    begin, end = bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()
    x, y = points[begin]
    dx, dy = points[end][0] - x, points[end][1] - y
    error = f"2D coordinates contradict stereochemistry on bond {bond.GetIdx()}"

    def side(endpoint: int, i: int) -> bool:
        vx, vy = points[i][0] - points[endpoint][0], points[i][1] - points[endpoint][1]
        cross = dx * vy - dy * vx
        if abs(cross) <= 1e-6 * hypot(dx, dy) * hypot(vx, vy):
            raise ValueError(error)
        return cross > 0

    left, right = bond.GetStereoAtoms()
    opposite = str(bond.GetStereo()) in ("STEREOE", "STEREOTRANS")
    if (side(begin, left) != side(end, right)) != opposite:
        raise ValueError(error)
    for center, reference in ((begin, left), (end, right)):
        for edge in mol.GetAtomWithIdx(center).GetBonds():
            a, b = edge.GetBeginAtomIdx(), edge.GetEndAtomIdx()
            neighbor = b if a == center else a
            if neighbor not in (begin, end, reference) and side(center, neighbor) == side(
                center, reference
            ):
                raise ValueError(error)
