"""Construct ordinary editable handles from an index-addressed molecular drawing."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..chemistry import (
    AtomSpec,
    AtomText,
    BondSpec,
    Glyph,
    RadicalState,
    Spatial,
    TypeStyle,
)
from ..coordinates import ORIGIN, Point, Space, Unit, number, positive
from ..structure import Atom, Bond, Molecule
from ..style import FontFace
from ..stylesheet import StyleSettings
from .model import Depiction, DepictionAtom, ViewSelector


def view_selector(parent: Space, bond_length: float | None, *, zoom: float = 1.0) -> ViewSelector:
    """Measure candidate drawings at their actual printed scale, in points."""
    units = parent.units
    sheet = units.stylesheet
    if bond_length is not None:
        sheet = replace(sheet, bond_length=units.unit.convert(positive(bond_length), Unit.PT))
    if zoom != 1:
        # Explicit re-layout uses a page length but retains scaled labels and pens.
        sheet = replace(
            sheet,
            label_size=sheet.label_size * zoom,
            margin_width=sheet.margin_width * zoom,
            line_width=sheet.line_width * zoom,
            hash_spacing=sheet.hash_spacing * zoom,
        )
    return lambda views: units.select_view(views, sheet)


def labeled_atoms(
    drawing: Depiction, sheet: StyleSettings
) -> Iterator[tuple[DepictionAtom, int, bool]]:
    """Share the label decision between reaction spacing and participant creation."""
    degrees = [0] * len(drawing.atoms)
    doubles = [0] * len(drawing.atoms)
    for bond in drawing.bonds:
        for endpoint in (bond.begin, bond.end):
            degrees[endpoint] += 1
            if bond.order == 2:
                doubles[endpoint] += 1
    for row, degree, count in zip(drawing.atoms, degrees, doubles, strict=True):
        show = (
            sheet.show_terminal_carbon_labels
            if degree == 1
            else sheet.show_non_terminal_carbon_labels
        )
        # Two consecutive double bonds would otherwise look like one long
        # double bond. Label every internal cumulene carbon (IUPAC GR-2.1.2).
        yield row, degree, not row.plain_carbon or not degree or count == 2 or bool(show)


def _carbon_label(row: DepictionAtom, sheet: StyleSettings) -> AtomText:
    """ChemDraw reads carbon display defaults but needs a formula on imported vertices."""
    formula = row.symbol
    if row.hydrogens and not sheet.hide_implicit_hydrogens:
        formula += "H" + (str(row.hydrogens) if row.hydrogens > 1 else "")
    style = TypeStyle(
        # A run without a font can lose its chemical face on a ChemDraw
        # resave when the sheet has no explicit LabelFace.
        font=sheet.label_font,
        size_cm=Unit.PT.convert(sheet.label_size, Unit.CM),
        face=(sheet.label_face or 0) | FontFace.CHEMICAL,
    )
    return AtomText(glyphs=(Glyph(formula, style, inherited_size=True),), interpret_chemically=True)


def place(parent: Space, drawing: Depiction, at: Point, bond_length: float | None) -> Molecule:
    units = parent.units
    sheet = units.stylesheet
    scale = sheet.bond_length_in(units.unit) if bond_length is None else positive(bond_length)
    # Resolve the complete input before registering any logical handle. A
    # failure in the source or the units must leave the parent untouched.
    positions = [
        (number(x * scale), number(y * scale)) for x, y in (row.position for row in drawing.atoms)
    ]
    molecule = Molecule(parent, at)
    atoms: list[Atom] = []
    for (row, degree, label), position in zip(
        labeled_atoms(drawing, sheet), positions, strict=True
    ):
        letters = (_carbon_label(row, sheet),) if label and degree and row.plain_carbon else ()
        spec = AtomSpec(
            element=row.atomic_number,
            hydrogens=row.hydrogens,
            isotope=row.isotope or None,
            charge=row.charge or None,
            radical=RadicalState.DOUBLET if row.radical_electrons else None,
            atom_id=row.atom_map or None,
            atom_map=row.atom_map or None,
            stereochemistry=row.cip,
            winding=row.winding,
            stereo_center=row.stereo_center,
            spatial=Spatial(ORIGIN, units.length(scale * row.depth), True, depth_origin_cm=0.0)
            if row.depth is not None
            else None,
            letters=letters,
            needs_clean=True if letters else None,
            inherited_color=sheet.atom_ink,
        )
        atom = Atom(molecule, position, spec.symbol, sheet.atom_ink, "left", spec=spec)
        molecule.add_atom(atom)
        atoms.append(atom)
    for edge in drawing.bonds:
        detail = BondSpec(
            stereochemistry=edge.cip,
            inherited_color=sheet.ink,
            atropisomer=edge.atropisomer,
            stereo_order=edge.stereo_order,
        )
        molecule.connect(
            Bond(
                atoms[edge.begin],
                atoms[edge.end],
                edge.order,
                edge.style,
                sheet.ink,
                spec=detail,
            )
        )
    return molecule
