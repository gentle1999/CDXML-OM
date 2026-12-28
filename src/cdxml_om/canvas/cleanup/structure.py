"""Re-depict an editable molecular graph without replacing any of its vertices."""

from __future__ import annotations

from math import dist
from statistics import median

from ..chemistry import BondStyle, LabelSource
from ..coordinates import positive
from ..importers._rdkit import Molecule as RDMolecule
from ..importers.placement import view_selector
from ..importers.rdkit import depict
from ..importers.readback import restore
from ..structure import Molecule
from .geometry import center, fit


def _stereo(graph: RDMolecule) -> tuple[object, ...]:
    """Compare configurations in the same atom and bond order, including mapped ties."""
    atoms = (graph.GetAtomWithIdx(i) for i in range(graph.GetNumAtoms()))
    return (
        tuple(
            (
                str(a.GetChiralTag()),
                a.GetProp("_chiralPermutation") if a.HasProp("_chiralPermutation") else "",
            )
            for a in atoms
        ),
        tuple((str(b.GetStereo()), tuple(b.GetStereoAtoms())) for b in graph.GetBonds()),
    )


def _fit_existing(molecule: Molecule, anchor: complex, length: float) -> None:
    """Keep all the evidence of a partially resolved coordination shell."""
    factor = length / median(
        dist(b.start.page_position, b.end.page_position) for b in molecule.bonds
    )
    for atom in molecule.atoms:
        target = anchor + (complex(*atom.page_position) - anchor) * factor
        atom.page_position = target.real, target.imag
        if atom.spec and (xyz := atom.spec.spatial) and xyz.depth_origin_cm is not None:
            scale = molecule.world.zoom / atom.spec.inherited_zoom
            atom.__cdxml_project_depth__((xyz.depth_cm - xyz.depth_origin_cm) * scale * factor)


def arrange(molecule: Molecule, bond_length: float | None) -> None:
    units = molecule.units
    length = (
        units.stylesheet.bond_length_in(units.unit)
        if bond_length is None
        else positive(bond_length)
    )
    molecule.__cdxml_require_concrete_graph__()
    atoms = molecule.atoms
    if not atoms:
        raise ValueError("cannot clean up an empty molecule")
    if any(
        not b.visible or b.style in (None, BondStyle.HOLLOW_WEDGE, BondStyle.WAVY_WEDGE)
        for b in molecule.bonds
    ):
        raise ValueError("cannot clean up invisible or unsupported stereochemical bonds")
    graph = restore(molecule, for_layout=True)
    # Check against the original contact before moving either end. A manually
    # displaced formula is not an invitation to re-anchor it to a new bond.
    labels = {
        atom: (spec.letters[0], units.measure.attached_formula(atom) is not None)
        for atom in atoms
        if (spec := atom.spec)
        and spec.needs_clean
        and spec.label_source in (LabelSource.EXPLICIT, LabelSource.POSITIONED)
        and not atom.substituted
        and len(spec.letters) == 1
        and (spec.hydrogens or len(molecule.visible_incident(atom)) == 1)
    }
    _arrange(molecule, length, graph)
    for atom, (original, anchored) in labels.items():
        caption = units.measure.attached_formula(atom, check=False) if anchored else None
        atom.__cdxml_place_label__(caption or original)


def _arrange(molecule: Molecule, length: float, graph: RDMolecule) -> None:
    units = molecule.units
    atoms = molecule.atoms
    expected = _stereo(graph)
    original = tuple(complex(*a.page_position) for a in atoms)
    anchor = center(original)
    alternatives = tuple(a.coordination_candidates for a in atoms)
    if any(len(row) > 1 for row in alternatives):
        # An unspecified RDKit tag cannot encode a proper subset of the
        # allowed shapes or arrangements of bracket H and vacant sites.
        _fit_existing(molecule, anchor, length)
        if tuple(a.coordination_candidates for a in atoms) != alternatives or (
            _stereo(molecule.to_rdkit()) != expected
        ):
            raise ValueError("clean up would change the possible coordination configurations")
        return
    graph.RemoveAllConformers()
    select = view_selector(molecule, length, zoom=molecule.world.zoom)
    drawing = depict(graph, select_view=select)
    # Roll was already scored with upright labels at this physical scale.
    projected = any(a.depth is not None or a.stereo_center for a in drawing.atoms)
    reflect = (
        not projected
        and any(b.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE) for b in molecule.bonds)
        and not any(b.atropisomer for b in molecule.bonds)
    )
    for mirrored in (False, True) if reflect else (False,):
        trial = fit(
            drawing,
            units.stylesheet.chain_angle,
            original=original,
            mirror=mirrored,
            select_view=select,
        )
        for atom, row in zip(atoms, trial.atoms, strict=True):
            target = anchor + length * complex(*row.position)
            atom.page_position = target.real, target.imag
            if row.depth is not None:
                atom.__cdxml_project_depth__(units.length(length * row.depth))
        # Wedges on the input graph can be on different edges from a newly
        # generated drawing. Keep those live bonds only if their geometry
        # still describes exactly the same centres and double-bond stereo.
        try:
            if _stereo(molecule.to_rdkit()) == expected:
                return
        except ValueError:
            if mirrored or not reflect:
                raise
    raise ValueError("clean up would change stereochemistry")
