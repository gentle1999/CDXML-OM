"""Build a new RDKit graph from editable molecular handles, without serializing a document."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..chemistry import BondKind, BondStyle, RadicalState, TetrahedralWinding
from ..stereochemistry import AxialWinding, StereoCenter, StereoClass
from . import axial, conformers, stereo
from ._rdkit import Atom as RDAtom
from ._rdkit import Chemistry, load
from ._rdkit import Molecule as RDMolecule
from .model import DepictionBond, normalize

if TYPE_CHECKING:
    from ..structure import Atom, Bond, Molecule


def _element(chem: Chemistry, atom: Atom) -> RDAtom:
    spec = atom.spec
    if spec and (
        spec.kind not in (None, "Unspecified", "Element") or spec.elements or spec.alternatives
    ):
        raise ValueError("only concrete elemental atoms can be converted to RDKit")
    symbol = atom.symbol
    result = chem.Atom("H" if symbol in ("D", "T") else symbol)
    if atom.isotope:
        result.SetIsotope(atom.isotope)
    if atom.atom_map:
        result.SetAtomMapNum(atom.atom_map, strict=False)
    if spec and not atom.substituted:
        result.SetFormalCharge(spec.charge or 0)
        if spec.hydrogens is not None:
            result.SetNumExplicitHs(spec.hydrogens)
            result.SetNoImplicit(True)
        if spec.radical is RadicalState.DOUBLET:
            result.SetNumRadicalElectrons(1)
        elif spec.radical not in (None, RadicalState.NONE):
            raise ValueError("cannot restore a specific spin multiplicity in RDKit")
        if spec.enhanced_stereo_type is not None:
            raise ValueError("enhanced stereo groups are not supported")
    return result


def _ordered(molecule: Molecule) -> tuple[Bond, ...]:
    """Reorder only stereo-relevant edges, independent of file order and public IDs."""
    bonds = molecule.bonds
    ranks: dict[int, Bond] = {}
    for edge in bonds:
        if edge.spec and (key := edge.spec.stereo_order):
            if key in ranks:
                raise ValueError("duplicate stereo ligand order")
            ranks[key] = edge
    if ranks and set(ranks) != set(range(1, len(ranks) + 1)):
        raise ValueError("incomplete stereo ligand order")
    participating = set(ranks.values())
    for atom in molecule.atoms:
        if atom.spec and (center := atom.spec.stereo_center):
            incident = molecule.incident(atom)
            if len(incident) != center.degree or (
                center.geometry is not StereoClass.ALLENE and not participating.issuperset(incident)
            ):
                raise ValueError(f"changed or incomplete ligand order at {center.tag}")
    for axis in bonds:
        if axis.atropisomer and any(
            not participating.issuperset(molecule.incident(atom)) for atom in (axis.start, axis.end)
        ):
            raise ValueError("incomplete atropisomer ligand order")
    ordered = iter(ranks[i] for i in sorted(ranks))
    return tuple(next(ordered) if edge in participating else edge for edge in bonds)


def _build(
    chem: Chemistry, molecule: Molecule, bonds: tuple[Bond, ...], *, coordinates: bool
) -> RDMolecule:
    graph = chem.RWMol()
    atoms = molecule.atoms
    kind = chem.BondType
    orders = {1: kind.SINGLE, 2: kind.DOUBLE, 3: kind.TRIPLE, BondKind.DATIVE: kind.DATIVE}
    indices = {atom: graph.AddAtom(_element(chem, atom)) for atom in atoms}
    ends = tuple((indices[b.start], indices[b.end]) for b in bonds)
    if coordinates:
        points = normalize(tuple(a.world.origin for a in atoms), ends)
        conf = chem.Conformer(len(atoms))
        conf.Set3D(False)
        for i, (x, y) in enumerate(points):
            conf.SetAtomPosition(i, (1.5 * x, -1.5 * y, 0.0))
        graph.AddConformer(conf)
    for i, (edge, (a, b)) in enumerate(zip(bonds, ends, strict=True)):
        if edge.order is None or edge.order not in orders:
            raise ValueError(f"unsupported bond order at index {i}")
        graph.AddBond(a, b, orders[edge.order])
        bond = graph.GetBondWithIdx(i)
        if edge.style is BondStyle.WAVY:
            if edge.order == 2:
                bond.SetStereo(chem.BondStereo.STEREOANY)
                bond.SetBondDir(chem.BondDir.EITHERDOUBLE)
            else:
                bond.SetBondDir(chem.BondDir.UNKNOWN)
        elif edge.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE):
            spec = edge.start.spec
            if spec and (
                spec.stereo_center or (spec.coordination_projections and not spec.winding)
            ):
                # A metal depth stroke is insufficient for tetrahedral stereo,
                # even when an edit has moved the ligand off the projection.
                continue
            if any(link.atropisomer for link in molecule.incident(edge.start)):
                continue
            if edge.start.symbol == "C" and any(
                link.order == 2 for link in molecule.incident(edge.start)
            ):
                # Includes terminal substituents of longer cumulenes.
                continue
            direction = (
                chem.BondDir.BEGINWEDGE if edge.style is BondStyle.WEDGE else chem.BondDir.BEGINDASH
            )
            bond.SetBondDir(direction)
    return graph.GetMol()


def _restore_tetrahedra(
    chem: Chemistry, mol: RDMolecule, molecule: Molecule, bonds: tuple[Bond, ...]
) -> None:
    indices = {edge: j for j, edge in enumerate(bonds)}
    for i, atom in enumerate(molecule.atoms):
        if not atom.spec or not atom.spec.winding:
            continue
        local = molecule.incident(atom)
        if len(local) not in (3, 4) or any(b.style is BondStyle.WAVY for b in local):
            raise ValueError(f"conflicting tetrahedral configuration at atom {i}")
        expected = atom.spec.winding.reordered(tuple(indices[e] for e in local))
        target = mol.GetAtomWithIdx(i)
        observed = stereo.TETRAHEDRAL.get(str(target.GetChiralTag()))
        if observed is not None and observed != expected:
            raise ValueError(f"wedge and tetrahedral order disagree at atom {i}")
        target.SetChiralTag(
            chem.ChiralType.CHI_TETRAHEDRAL_CW
            if expected is TetrahedralWinding.CLOCKWISE
            else chem.ChiralType.CHI_TETRAHEDRAL_CCW
        )


def _restore_special(
    chem: Chemistry, mol: RDMolecule, molecule: Molecule, bonds: tuple[Bond, ...]
) -> None:
    tags = chem.ChiralType
    kinds = {
        StereoClass.SQUARE_PLANAR: tags.CHI_SQUAREPLANAR,
        StereoClass.TRIGONAL_BIPYRAMIDAL: tags.CHI_TRIGONALBIPYRAMIDAL,
        StereoClass.OCTAHEDRAL: tags.CHI_OCTAHEDRAL,
        StereoClass.ALLENE: tags.CHI_ALLENE,
    }
    centers: dict[int, StereoCenter] = {}
    for i, atom in enumerate(molecule.atoms):
        if center := atom.stereo_center:
            # Only authored configurations come with ligand ranks to replay.
            if atom.spec and atom.spec.stereo_center:
                centers[i] = center
            target = mol.GetAtomWithIdx(i)
            target.SetChiralTag(kinds[center.geometry])
            target.SetIntProp("_chiralPermutation", center.permutation)
    if not centers and not any(b.atropisomer or (b.spec and b.spec.stereo_order) for b in bonds):
        return
    rows: list[DepictionBond] = []
    for i, edge in enumerate(bonds):
        bond = mol.GetBondWithIdx(i)
        assert edge.order is not None
        rows.append(
            DepictionBond(
                bond.GetBeginAtomIdx(),
                bond.GetEndAtomIdx(),
                edge.order,
                edge.style or BondStyle.SOLID,
            )
        )
        if edge.atropisomer:
            winding = axial.relative_winding(mol, bond, edge.atropisomer)
            bond.SetStereo(
                chem.BondStereo.STEREOATROPCW
                if winding is AxialWinding.CLOCKWISE
                else chem.BondStereo.STEREOATROPCCW
            )
    # Replay the forward projection on the current graph. An annotation
    # alone must not resurrect a deleted ligand, wedge or stereocentre.
    points = conformers.coordinates(mol, mol.GetConformer(-1))
    expected = axial.project(mol, centers, points, tuple(rows), replay=True)
    for i, (edge, row) in enumerate(zip(bonds, expected, strict=True)):
        if (edge.spec.stereo_order if edge.spec else None) != row.stereo_order:
            raise ValueError(f"changed or incomplete stereo ligand order at bond {i}")
        if rows[i].style != row.style or rows[i].begin != row.begin:
            raise ValueError(f"missing wedge for stereo configuration at bond {i}")


def _needs_drawing(molecule: Molecule, bonds: tuple[Bond, ...]) -> bool:
    """Read even a poor old layout if it can carry stereochemical evidence."""
    return any(
        b.order != 1 or b.style is not BondStyle.SOLID or b.atropisomer for b in bonds
    ) or any(
        a.spec and (a.spec.winding or a.spec.stereo_center or a.spec.coordination_projections)
        for a in molecule.atoms
    )


def restore(molecule: Molecule, *, for_layout: bool = False) -> RDMolecule:
    chem, _ = load()
    bonds = _ordered(molecule)
    try:
        coordinates = not for_layout or _needs_drawing(molecule, bonds)
        mol = _build(chem, molecule, bonds, coordinates=coordinates)
        chem.SanitizeMol(mol)
        if not coordinates:
            return mol
        stereo.read_directions(chem, mol, mol.GetConformer(-1))
        _restore_tetrahedra(chem, mol, molecule, bonds)
        chem.DetectBondStereochemistry(mol, -1)
        chem.AssignStereochemistry(mol, cleanIt=True, force=True)
        _restore_special(chem, mol, molecule, bonds)
        stereo.assign_cip(chem, mol)
        return mol
    except RuntimeError as error:
        raise ValueError(f"cannot restore RDKit molecule: {error}") from error
