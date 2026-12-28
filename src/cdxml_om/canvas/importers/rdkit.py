"""Read a molecule into immutable drawing inputs without retaining RDKit objects."""

from __future__ import annotations

from collections.abc import Iterator

from ..chemistry import AtomConfiguration, BondConfiguration, BondKind, BondStyle
from ..cleanup.geometry import fit
from ..coordinates import Point
from ..perspective import SpatialProjection
from ..stereochemistry import StereoCenter, StereoClass
from . import axial, conformers, coordination, ligands, stereo
from ._rdkit import Atom, Bond, Chemistry, Conformer, Depictor, Molecule, load
from .identifiers import check_atom
from .model import Depiction, DepictionAtom, DepictionBond, ViewSelector

_ORDERS: dict[str, int | BondKind] = {
    "SINGLE": 1,
    "DOUBLE": 2,
    "TRIPLE": 3,
    "DATIVE": BondKind.DATIVE,
}
_STYLES = {
    "NONE": BondStyle.SOLID,
    "BEGINWEDGE": BondStyle.WEDGE,
    "BEGINDASH": BondStyle.HASHED_WEDGE,
    "UNKNOWN": BondStyle.WAVY,
    "EITHERDOUBLE": BondStyle.WAVY,
    # Slashes adjoining an alkene describe its double bond, not wedges.
    "ENDUPRIGHT": BondStyle.SOLID,
    "ENDDOWNRIGHT": BondStyle.SOLID,
}


def _validate(chem: Chemistry, mol: Molecule, centers: dict[int, StereoCenter]) -> dict[int, str]:
    if not mol.GetNumAtoms():
        raise ValueError("cannot draw an empty RDKit molecule")
    if mol.HasQuery():
        raise ValueError("query atoms and bonds cannot be imported as ordinary elements")
    if mol.GetStereoGroups():
        raise ValueError("enhanced stereo groups are not supported")
    if chem.GetMolSubstanceGroups(mol):
        raise ValueError("RDKit substance groups are not supported")
    for i in range(mol.GetNumAtoms()):
        atom = mol.GetAtomWithIdx(i)
        if not 1 <= atom.GetAtomicNum() <= 118:
            raise ValueError(f"unsupported dummy or non-element atom at index {i}")
        check_atom(atom.GetIsotope(), atom.GetAtomMapNum(), f"atom {i}")
        if any(atom.HasProp(key) for key in ("molFileAlias", "atomLabel", "_MolFileRLabel")):
            raise ValueError(f"atom aliases and R groups are not supported at index {i}")
        tag = str(atom.GetChiralTag())
        if i not in centers and tag != "CHI_UNSPECIFIED" and tag not in stereo.TETRAHEDRAL:
            raise ValueError(f"unsupported stereochemistry {tag} on atom {i}")
    axes: dict[int, str] = {}
    for bond in mol.GetBonds():
        kind = str(bond.GetBondType())
        if kind not in _ORDERS and kind != "AROMATIC":
            raise ValueError(f"unsupported RDKit bond type {kind} at index {bond.GetIdx()}")
        direction = str(bond.GetBondDir())
        if direction not in _STYLES or (direction == "EITHERDOUBLE" and kind != "DOUBLE"):
            raise ValueError(f"unsupported {kind} bond direction {direction}")
        configuration = str(bond.GetStereo())
        if configuration == "STEREONONE":
            continue
        if configuration in axial.ATROP and kind == "SINGLE":
            axes[bond.GetIdx()] = configuration
            continue
        if kind != "DOUBLE" or configuration not in (
            "STEREOANY",
            "STEREOE",
            "STEREOZ",
            "STEREOCIS",
            "STEREOTRANS",
        ):
            raise ValueError(f"unsupported {kind} bond stereochemistry {configuration}")
        if configuration != "STEREOANY" and len(tuple(bond.GetStereoAtoms())) != 2:
            raise ValueError(f"incomplete double bond stereochemistry at index {bond.GetIdx()}")
    return axes


def _atom(
    atom: Atom, position: Point, center: StereoCenter | None, depth: float | None
) -> DepictionAtom:
    radicals = atom.GetNumRadicalElectrons()
    if radicals not in (0, 1):
        raise ValueError("multiple radical electrons require an explicit spin multiplicity")
    code = (
        AtomConfiguration(atom.GetProp("_CIPCode"))
        if center is None and atom.HasProp("_CIPCode")
        else None
    )
    return DepictionAtom(
        symbol=atom.GetSymbol(),
        atomic_number=atom.GetAtomicNum(),
        charge=atom.GetFormalCharge(),
        isotope=atom.GetIsotope(),
        hydrogens=atom.GetTotalNumHs(),
        radical_electrons=radicals,
        position=position,
        atom_map=atom.GetAtomMapNum(),
        cip=code,
        winding=stereo.TETRAHEDRAL.get(str(atom.GetChiralTag())) if code else None,
        stereo_center=center,
        depth=depth,
    )


def _bond(mol: Molecule, bond: Bond, points: tuple[Point, ...], crossed: set[int]) -> DepictionBond:
    begin, end = bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()
    order = _ORDERS.get(str(bond.GetBondType()))
    if order is None:
        raise ValueError(f"unsupported bond type after normalization at index {bond.GetIdx()}")
    style = _STYLES[str(bond.GetBondDir())]
    if str(bond.GetStereo()) in axial.ATROP:
        if order != 1 or style is not BondStyle.SOLID:
            raise ValueError(f"invalid atropisomeric bond {bond.GetIdx()}")
        return DepictionBond(begin, end, order, style)
    code = BondConfiguration(bond.GetProp("_CIPCode")) if bond.HasProp("_CIPCode") else None
    if order == 2 and style in (BondStyle.SOLID, BondStyle.WAVY):
        if bond.GetIdx() in crossed:
            return DepictionBond(begin, end, order, BondStyle.WAVY)
    elif order != 1 and style is not BondStyle.SOLID:
        raise ValueError(f"unsupported bond direction for order {order} at index {bond.GetIdx()}")
    if str(bond.GetStereo()) not in ("STEREONONE", "STEREOANY"):
        # Atom maps can distinguish otherwise identical ligands. Preserve
        # the relative drawing even when no chemical E/Z label exists.
        if order != 2 or len(tuple(bond.GetStereoAtoms())) != 2:
            raise ValueError(f"cannot depict stereochemistry on bond {bond.GetIdx()}")
        stereo.validate_geometry(mol, bond, points)
    return DepictionBond(begin, end, order, style, code)


def _prepare(
    chem: Chemistry,
    depictor: Depictor,
    mol: Molecule,
    conformer: int | None,
    explicit_metal_hydrogens: bool,
    select_view: ViewSelector | None,
    redraw: bool,
) -> Depiction:
    centers = coordination.centers(mol)
    axes = _validate(chem, mol, centers)
    for i, center in centers.items():
        if center.geometry is StereoClass.ALLENE:
            mol.GetAtomWithIdx(i).SetChiralTag(chem.ChiralType.CHI_UNSPECIFIED)
    conf = conformers.select(mol, conformer)
    pose = stereo.Pose.GENERATED
    if redraw and conf is not None:
        # Read the chemical meaning of any MDL or live wedges before dropping
        # the input drawing, including when metal H will gain new vertices.
        mol.UpdatePropertyCache(strict=False)
        stereo.read_directions(chem, mol, conf)
        pose = stereo.Pose.REDRAWN
        conf = None
        mol.RemoveAllConformers()
    if explicit_metal_hydrogens:
        mol, conf = coordination.expand_hydrogens(chem, mol, centers, conf)
    charges = [mol.GetAtomWithIdx(i).GetFormalCharge() for i in range(mol.GetNumAtoms())]
    chem.SanitizeMol(mol)
    if any(mol.GetAtomWithIdx(i).GetFormalCharge() != charge for i, charge in enumerate(charges)):
        raise ValueError("RDKit normalization changed charges, provide a sanitized molecule")
    points = None
    if conf is not None:
        points = conformers.coordinates(mol, conf)
        stereo.read_directions(chem, mol, conf)
    chem.AssignStereochemistry(mol, cleanIt=False, force=True)
    stereo.assign_cip(chem, mol)
    axial.prepare_axes(chem, mol, axes, points)
    # Inspect before kekulization so aromatic edges stay ordinary.
    crossed = stereo.crossed_bonds(chem, mol)
    chem.Kekulize(mol, clearAromaticFlags=True)
    if conf is not None and points is not None:
        return _drawing(chem, mol, conf, points, centers, crossed, pose=stereo.Pose.SUPPLIED)

    def candidates() -> Iterator[Depiction]:
        templates = None
        for view in coordination.cameras(mol, centers):
            if templates is None:
                templates = ligands.templates(chem, depictor, mol, next(iter(centers)))
            # Rebuild the ligands around each new first shell. Reusing the
            # previous conformer would leak its wedges or move only the metal.
            trial = chem.Mol(mol)
            pins = coordination.anchors(chem, trial, centers, view, templates)
            try:
                layout, positions = conformers.generate(chem, depictor, trial, anchors=pins)
                yield _drawing(
                    chem, trial, layout, positions, centers, crossed, pose=pose, view=view
                )
            except ValueError:
                # A particular view can collapse a chelate or invert a distal
                # E/Z pair. Fall back to normal validation if none survives.
                continue

    choice = select_view(candidates()) if select_view else next(candidates(), None)
    if choice is not None:
        return choice
    pins = coordination.anchors(chem, mol, centers)
    conf, points = conformers.generate(chem, depictor, mol, anchors=pins)
    return _drawing(chem, mol, conf, points, centers, crossed, pose=pose)


def _drawing(
    chem: Chemistry,
    mol: Molecule,
    conf: Conformer,
    points: tuple[Point, ...],
    centers: dict[int, StereoCenter],
    crossed: set[int],
    *,
    pose: stereo.Pose,
    view: SpatialProjection | None = None,
) -> Depiction:
    stereo.wedges(chem, mol, conf, pose=pose)
    heights = coordination.spatial_depths(mol, centers, points, view)
    atoms = tuple(
        _atom(mol.GetAtomWithIdx(i), point, centers.get(i), heights.get(i))
        for i, point in enumerate(points)
    )
    bonds = tuple(
        _bond(mol, b, points, crossed) for b in sorted(mol.GetBonds(), key=lambda b: b.GetIdx())
    )
    return Depiction(atoms, axial.project(mol, centers, points, bonds))


def depict(
    mol: object,
    *,
    conformer: int | None = None,
    explicit_metal_hydrogens: bool = False,
    select_view: ViewSelector | None = None,
    clean_up: bool = False,
    chain_angle: float | None = None,
) -> Depiction:
    """Copy an RDKit Mol and adapt its graph and chosen 2D conformer for drawing.

    Reuse the first 2D conformer unless cleanup was requested. An explicitly
    selected conformer always wins. The caller's conformer IDs, coordinates,
    bond directions, aromatic flags and computed properties are left intact.
    """
    chem, depictor = load()
    if not isinstance(mol, chem.Mol):
        raise TypeError("expected an RDKit Mol or RWMol")
    try:
        redraw = clean_up and conformer is None
        drawing = _prepare(
            chem, depictor, chem.Mol(mol), conformer, explicit_metal_hydrogens, select_view, redraw
        )
        return fit(drawing, chain_angle, select_view=select_view) if redraw else drawing
    except RuntimeError as error:
        raise ValueError(f"cannot depict RDKit molecule: {error}") from error
