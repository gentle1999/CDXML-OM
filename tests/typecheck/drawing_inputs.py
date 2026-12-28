"""The optional chemistry boundary returns the same editable types on both surfaces."""

from pathlib import Path
from typing import assert_type

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import (
    Atom,
    BondKind,
    Canvas,
    Drawing,
    Group,
    Molecule,
    Page,
    Reaction,
    StyleSheet,
)


def new_drawing(template: CDXMLDocument) -> Canvas:
    style = assert_type(StyleSheet.from_document(template), StyleSheet)
    canvas = Canvas(stylesheet=style)
    assert_type(canvas.stylesheet, StyleSheet)
    assert_type(style.bond_length_in(canvas.unit), float)
    return canvas


def from_stationery(path: Path, data: bytes) -> Canvas:
    sheet = assert_type(StyleSheet.from_file(path), StyleSheet)
    assert_type(StyleSheet.from_string(data), StyleSheet)
    assert_type(sheet.bond_spacing, float | None)
    assert_type(sheet.chain_angle, float | None)
    assert_type(Canvas.from_file(path), Canvas)
    return assert_type(Canvas.from_stylesheet(path, unit="mm"), Canvas)


def draw(page: Page | Group, mol: object, rxn: object, text: str, block: str) -> None:
    assert_type(page.molecule_from_smiles(text), Molecule)
    assert_type(page.molecule_from_molblock(block, at=(4, 2)), Molecule)
    assert_type(page.molecule_from_inchi(text, bond_length=0.5), Molecule)
    source = assert_type(page.molecule_from_rdkit(mol, conformer=2), Molecule)
    for edge in source.bonds:
        assert_type(edge.order, int | BondKind | None)
    reaction = assert_type(page.reaction_from_rdkit(rxn, at=(5, 7)), Reaction)
    assert_type(page.reaction_from_smiles(text), Reaction)
    assert_type(page.reaction_from_rxnblock(block), Reaction)
    assert_type(reaction.group.reaction, Reaction | None)
    assert_type(page.reactions, tuple[Reaction, ...])
    assert_type(reaction.atom_map, tuple[tuple[Atom, Atom], ...])
    assert_type(reaction.reactants, tuple[Molecule, ...])


def preview(canvas: Canvas) -> Drawing:
    with canvas.transaction() as root:
        with canvas.begin_nested() as draft:
            canvas.pages[0].molecule_from_smiles("CCO")
            assert_type(draft.flush(), Drawing)
        return root.flush()
