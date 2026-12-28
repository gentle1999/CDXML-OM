"""Project a coordination sphere without conflating permutation, CIP and bond direction."""

from __future__ import annotations

from collections.abc import Iterator
from math import dist
from statistics import median

from ..chemistry import BondStyle
from ..coordinates import Point
from ..coordination import (
    complete_rays,
    depths,
    fit,
    is_coordination_metal,
    projection,
    spatial_projection,
    tilt,
)
from ..perspective import SpatialProjection, camera
from ..stereochemistry import StereoCenter, StereoClass
from ._rdkit import Bond, Chemistry, Conformer, Molecule
from .ligands import Ligand
from .model import DepictionBond

_TAGS = {
    "CHI_SQUAREPLANAR": StereoClass.SQUARE_PLANAR,
    "CHI_TRIGONALBIPYRAMIDAL": StereoClass.TRIGONAL_BIPYRAMIDAL,
    "CHI_OCTAHEDRAL": StereoClass.OCTAHEDRAL,
    "CHI_ALLENE": StereoClass.ALLENE,
}


def centers(mol: Molecule) -> dict[int, StereoCenter]:
    """Capture RDKit's graph-local permutation before normalization can erase it."""
    result: dict[int, StereoCenter] = {}
    for i in range(mol.GetNumAtoms()):
        atom = mol.GetAtomWithIdx(i)
        tag = str(atom.GetChiralTag())
        kind = _TAGS.get(tag)
        recorded = atom.HasProp("_chiralPermutation")
        permutation = int(atom.GetProp("_chiralPermutation")) if recorded else 0
        if (
            kind is None
            and atom.GetDegree() == 2
            and all(str(b.GetBondType()) == "DOUBLE" for b in atom.GetBonds())
        ):
            # Sanitized RDKit allenes retain the permutation but lose CHI_ALLENE.
            if recorded and tag == "CHI_UNSPECIFIED":
                kind = StereoClass.ALLENE
            elif tag in ("CHI_TETRAHEDRAL_CCW", "CHI_TETRAHEDRAL_CW"):
                kind = StereoClass.ALLENE
                permutation = 1 if tag.endswith("_CCW") else 2
        if kind is not None:
            center = StereoCenter(kind, permutation, atom.GetDegree())
            result[i] = center.normalized(atom.GetNumExplicitHs())
        elif recorded and permutation and tag == "CHI_UNSPECIFIED":
            raise ValueError(f"unrecognized stereo permutation at atom {i}")
    return result


def _ordered(mol: Molecule, i: int, center: StereoCenter) -> tuple[Bond | None, ...]:
    bonds = tuple(mol.GetAtomWithIdx(i).GetBonds())
    return tuple(bonds[j] if j is not None else None for j in center.ligand_order)


def _incoming(sites: tuple[Bond | None, ...], i: int) -> bool:
    return all(
        b is None or (str(b.GetBondType()) == "DATIVE" and b.GetEndAtomIdx() == i) for b in sites
    )


def _hydrogen_positions(
    mol: Molecule, conf: Conformer, i: int, center: StereoCenter, count: int
) -> list[tuple[float, float, float]]:
    """Fit the occupied rays to a supplied 2D view without moving existing atoms."""
    origin = conf.GetAtomPosition(i)
    point = complex(origin.x, origin.y)
    vectors: dict[int, complex] = {}
    for slot, bond in enumerate(_ordered(mol, i, center)):
        if bond is not None:
            p = conf.GetAtomPosition(bond.GetOtherAtomIdx(i))
            vectors[slot] = complex(p.x, p.y) - point
    directions = complete_rays(center, vectors, count)
    if not directions:
        raise ValueError(
            f"cannot place explicit metal hydrogens in the supplied 2D view at atom {i}. "
            "Use a copy without 2D conformers to generate a new projection."
        )
    length = median(abs(v) for v in vectors.values())
    positions = (point + length * ray for ray in directions)
    return [(h.real, h.imag, origin.z) for h in positions]


def expand_hydrogens(
    chem: Chemistry,
    mol: Molecule,
    centers: dict[int, StereoCenter],
    conf: Conformer | None,
) -> tuple[Molecule, Conformer | None]:
    """Append only bracket H of specified metal centres, in virtual site order."""
    editable = None
    for i, center in centers.items():
        atom = mol.GetAtomWithIdx(i)
        count = atom.GetNumExplicitHs()
        if not count or not center.site_order or not is_coordination_metal(atom.GetAtomicNum()):
            continue
        if editable is None:
            editable = chem.RWMol(mol)
        target = editable.GetAtomWithIdx(i)
        target.SetNumExplicitHs(0)
        target.SetNoImplicit(True)
        positions = _hydrogen_positions(mol, conf, i, center, count) if conf is not None else []
        for j in range(count):
            h = editable.AddAtom(chem.Atom("H"))
            editable.AddBond(i, h, chem.BondType.SINGLE)
            if conf is not None:
                editable.GetConformer(conf.GetId()).SetAtomPosition(h, positions[j])
        # Real neighbours already precede H and then vacancies. Appending
        # the bonds in that order leaves the graph-local permutation intact.
        centers[i] = StereoCenter(center.geometry, center.permutation, center.degree + count)
        target.SetIntProp("_chiralPermutation", center.permutation)
    if editable is None:
        return mol, conf
    expanded = editable.GetMol()
    return expanded, expanded.GetConformer(conf.GetId()) if conf is not None else None


def cameras(mol: Molecule, centers: dict[int, StereoCenter]) -> Iterator[SpatialProjection]:
    """Change the line of sight only for one complete, specified all-dative shell."""
    if len(centers) != 1:
        return
    ((i, center),) = centers.items()
    if not center.site_order or center.degree != center.capacity or center.degree < 5:
        return
    if not _incoming(_ordered(mol, i, center), i):
        return
    # View both poles and all equatorial sectors. Avoid grazing directions
    # where the projection collapses a ligand onto the metal or an axial ray.
    angles: tuple[tuple[float, float], ...]
    if center.geometry is StereoClass.TRIGONAL_BIPYRAMIDAL:
        angles = ((39, 0), (32, 11), (46, -13), (46, 13), (32, -11))
        step = 120
    else:
        angles = ((35.2644, 45), (27, 45), (43, 45), (35, 32), (35, 58))
        step = 90
    for pitch, yaw in angles:
        for sector in range(0, 360, step):
            for sign in (1, -1):
                yield camera(center.geometry, sign * pitch, yaw + sector)


def anchors(
    chem: Chemistry,
    mol: Molecule,
    centers: dict[int, StereoCenter],
    view: SpatialProjection | None = None,
    ligands: tuple[Ligand, ...] = (),
) -> dict[int, object]:
    """Constrain the first coordination sphere. RDKit lays out the remaining ligands."""
    result: dict[int, complex] = {}
    for i, center in centers.items():
        if not center.ligand_order:
            continue
        sites = _ordered(mol, i, center)
        template = view.perspective() if view else projection(center)
        # The general 2D engine handles connected multinuclear systems.
        # A partial set of conflicting pins could collapse bridging atoms.
        if result:
            return {}
        result[i] = 0j
        for bond, (x, y) in zip(sites, template, strict=True):
            if bond is not None:
                result[bond.GetOtherAtomIdx(i)] = 1.5 * complex(x, y)
    for ligand in ligands:
        ligand.place(result)
    return {j: chem.rdGeometry.Point2D(p.real, p.imag) for j, p in result.items()}


def _vectors(
    sites: tuple[Bond | None, ...], i: int, points: tuple[Point, ...]
) -> dict[int, complex]:
    """Measure the actual placement, including the orientation of an existing conformer."""
    x, y = points[i]
    result: dict[int, complex] = {}
    for slot, bond in enumerate(sites):
        if bond is not None:
            u, v = points[bond.GetOtherAtomIdx(i)]
            result[slot] = complex(u - x, y - v)
    return result


def spatial_depths(
    mol: Molecule,
    centers: dict[int, StereoCenter],
    points: tuple[Point, ...],
    perspective: SpatialProjection | None = None,
) -> dict[int, float]:
    """Give an all-dative projection true spatial ligand directions.

    Keep native xyz as independent spatial evidence, also for older
    equal-length views and partial squares without a perspective cue.
    """
    if sum(bool(c.site_order) for c in centers.values()) != 1:
        # A shared ligand cannot be assigned two independent depths.
        return {}
    result: dict[int, float] = {}
    for i, center in centers.items():
        view = perspective or spatial_projection(center.geometry, center.degree)
        if not view or not center.site_order:
            continue
        sites = _ordered(mol, i, center)
        if not _incoming(sites, i):
            continue
        match = fit(view.points, _vectors(sites, i, points))
        if not match:
            continue
        face, _ = match
        result[i] = 0.0
        for bond, z in zip(sites, view.ratios, strict=True):
            if bond is None:
                continue
            j = bond.GetOtherAtomIdx(i)
            result[j] = face * z * dist(points[i], points[j])
    return result


def styles(
    mol: Molecule,
    centers: dict[int, StereoCenter],
    points: tuple[Point, ...],
    bonds: tuple[DepictionBond, ...],
    *,
    replay: bool,
) -> dict[int, tuple[int, BondStyle]]:
    result: dict[int, tuple[int, BondStyle]] = {}
    for i, center in centers.items():
        if not center.ligand_order:
            continue
        sites = _ordered(mol, i, center)
        vectors = _vectors(sites, i, points)
        rays = [vectors.get(j, 0j) for j in range(len(sites))]
        expected = depths(
            center.geometry,
            [(v.real / abs(v), v.imag / abs(v)) if v else (0, 0) for v in rays],
        )
        view = tilt(center.geometry, tuple(vectors))
        # When replaying a marked drawing recognise inclined views, while
        # retaining the plain strokes of a caller's original flat conformer.
        if (
            view
            and fit(view.points, vectors)
            and (
                not replay
                or any(
                    edge
                    and bonds[edge.GetIdx()].begin == i
                    and bonds[edge.GetIdx()].style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE)
                    for edge in sites
                )
            )
        ):
            expected = view.strokes
        for edge, z in zip(sites, expected, strict=True):
            # A dative arrow has chemical direction. ChemDraw drops a wedge
            # on it and some readers reverse its endpoints on WedgeEnd.
            if edge is None:
                continue
            j = edge.GetIdx()
            row = bonds[j]
            style = BondStyle.WEDGE if z > 0 else BondStyle.HASHED_WEDGE
            if row.style is BondStyle.WAVY:
                raise ValueError(f"conflicting coordination stereochemistry on bond {j}")
            if row.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE):
                # A narrow end on a ligand can describe its own stereocentre.
                if row.begin == i and (not z or row.order != 1 or row.style is not style):
                    raise ValueError(f"wedge and coordination stereochemistry disagree on bond {j}")
                continue
            if z and row.order == 1 and edge.GetOtherAtomIdx(i) not in centers:
                result[j] = (i, style)
    return result
