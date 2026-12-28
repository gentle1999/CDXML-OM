"""Absolute mass, chemical lettering and atom map values at each input boundary."""

from __future__ import annotations

from math import sqrt

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om import Node
from cdxml_om.canvas import Atom, Canvas, StyleSheet

chem = pytest.importorskip("rdkit.Chem")
rx = pytest.importorskip("rdkit.Chem.rdChemReactions")


@pytest.mark.parametrize(
    ("smiles", "elements", "masses", "symbols"),
    [
        ("[2H:21][18O:22][3H:23]", [1, 8, 1], [2, 18, 3], ["D", "O", "T"]),
        ("[2H-:21].[3H+:22]", [1, 1], [2, 3], ["D", "T"]),
        ("[1H:21][2H:22]", [1, 1], [1, 2], ["H", "D"]),
        ("[12CH3:21][15NH2:22]", [6, 7], [12, 15], ["C", "N"]),
        ("[13CH3:21][18OH:22]", [6, 8], [13, 18], ["C", "O"]),
        ("[15NH4+:21].[37Cl-:22]", [7, 17], [15, 37], ["N", "Cl"]),
    ],
)
def test_isotope_and_map_are_orthogonal_to_element_and_charge(smiles, elements, masses, symbols):
    board = Canvas()
    page = board.add_page(width=15, height=9)
    page.molecule_from_smiles(smiles, at=(7, 4))
    source = chem.MolFromSmiles(smiles)
    for view in (board, Canvas.from_string(board.to_cdxml())):
        atoms = view.find(Atom)
        assert [a.atom_map for a in atoms] == list(range(21, 21 + len(atoms)))
        assert [a.symbol for a in atoms] == symbols
        assert [a.isotope for a in atoms] == masses
        for drawing in (view.flush(), view.rebuild()):
            nodes = drawing.to_document().find(Node)
            assert [n.element for n in nodes] == elements
            assert [n.isotope for n in nodes] == masses
            assert [n.charge for n in nodes] == [a.GetFormalCharge() for a in source.GetAtoms()]
            assert [n.num_hydrogens for n in nodes] == [
                a.GetTotalNumHs() for a in source.GetAtoms()
            ]
            (mol,) = chem.MolsFromCDXML(drawing.to_cdxml(), removeHs=False)
            assert [a.GetIsotope() for a in mol.GetAtoms()] == masses
            assert ink(drawing.to_svg()) == ink(board.to_svg())
    svg = etree.fromstring(board.to_svg().encode())
    if "T" in symbols:
        assert "D" in "".join(svg.itertext()) and "T" in "".join(svg.itertext())
    if smiles.startswith("[13CH3"):
        left, right = svg.findall(".//{*}text")
        assert list(left.itertext()) == ["H", "3", "13", "C"]
        assert list(right.itertext()) == ["18", "O", "H"]
        assert float(left[1].get("dy")) > 0 and float(left[2].get("dy")) < 0
        assert float(right[0].get("dy")) < 0


@pytest.mark.parametrize("state", ["new", "preview", "reopen"])
@pytest.mark.parametrize("source", ["[13CH3:8]CO", "[18OH-:8]", "[2H:8]O", "[3H:8]O"])
def test_element_change_cannot_carry_an_unrelated_mass_through_an_intermediate_flush(state, source):
    board = Canvas()
    board.add_page(width=16, height=8).molecule_from_smiles(source, at=(7, 4))
    if state == "preview":
        board.flush()
    if state == "reopen":
        board = Canvas.from_string(board.to_cdxml())
    atom = board.find(Atom)[0]
    first = atom.symbol, atom.isotope
    for symbol, mass in (("F", None), ("Cl", None), ("T", 3), first):
        atom.symbol = symbol
        assert atom.isotope == mass and atom.atom_map == 8
        for drawing in (board.flush(), board.rebuild()):
            node = drawing.to_document().find(Node)[0]
            assert node.isotope == (mass or 0)
            assert node.is_explicit(Node.isotope) == bool(mass)
            restored = Canvas.from_string(drawing.to_cdxml()).find(Atom)[0]
            assert (restored.symbol, restored.isotope, restored.atom_map) == (symbol, mass, 8)
            assert ink(drawing.to_svg()) == ink(board.to_svg())


# Alignment on native open, measured at 15-degree intervals in ChemDraw 25.5.
# Each letter is the first character of the saved LabelAlignment of one atom.
_BENT = (
    "RAL RAL RLL RLL RLL RLR RLR RLR LLR LLR LLR LBR "
    "LBR LBR LRR LRR LRL LRL LRL LRL LRL RRL RRL RAL"
).split()
_PAIR = "RL RL RL RL RL RL LL LR LR LR LR LR LR LR LR LR LR LR LL RL RL RL RL RL".split()


def _alignment(group):
    rows = group.findall(".//{*}text")
    if len(rows) == 2:
        return "A" if float(rows[1].get("y")) < float(rows[0].get("y")) else "B"
    (row,) = rows
    return {"end": "R", "start": "L"}[row.get("text-anchor")]


@pytest.mark.parametrize("smiles", ["CCO", "CNC", "C[13CH2]O", "[13CH3:47][18OH:8]"])
@pytest.mark.parametrize("index", range(24))
def test_isotopic_and_hydrogen_labels_follow_native_alignment_without_hiding_a_bond(smiles, index):
    mol = chem.MolFromSmiles(smiles)
    pair = mol.GetNumAtoms() == 2
    points = [(0, 0), (1, 0)] if pair else [(-sqrt(3), -1), (0, 0), (sqrt(3), -1)]
    conf = chem.Conformer(len(points))
    conf.Set3D(False)
    for i, (x, y) in enumerate(points):
        conf.SetAtomPosition(i, (x, y, 0))
    mol.AddConformer(conf)
    sheet = StyleSheet(show_terminal_carbon_labels=True, show_non_terminal_carbon_labels=True)
    board = Canvas(unit="pt", stylesheet=sheet)
    drawing = board.add_page(width=200, height=140).molecule_from_rdkit(mol, at=(100, 70))
    board.to_svg()
    drawing.rotate(index * 15)
    svg = board.to_svg()
    tree = etree.fromstring(svg.encode())
    groups = tree.findall('.//*[@data-cdxml-tag="n"]')
    assert "".join(map(_alignment, groups)) == (_PAIR if pair else _BENT)[index]
    assert len(tree.findall('.//*[@data-cdxml-tag="b"]')) == mol.GetNumBonds()
    assert ink(board.rebuild().to_svg()) == ink(svg)
    assert ink(Canvas.from_string(board.to_cdxml()).to_svg()) == ink(svg)


@pytest.mark.parametrize(
    "smiles",
    [
        "[13CH3][13CH]([15NH2])[13C](=[18O])[18OH]",
        "[15NH2][13C@@H]([13CH3])[13C](=[18O])[18OH]",
        "[2H][18O][13C]([2H])([2H])[2H]",
        "[13cH]1[13cH][13cH][13cH][13cH][13cH]1",
    ],
)
@pytest.mark.parametrize("angle", range(0, 360, 15))
def test_adjacent_isotopes_keep_every_bond_after_rotation_and_reopen(smiles, angle):
    source = chem.MolFromSmiles(smiles)
    for index, atom in enumerate(source.GetAtoms()):
        atom.SetAtomMapNum(709 - index * 7)
    board = Canvas(unit="pt")
    molecule = board.add_page(width=180, height=180).molecule_from_rdkit(source, at=(90, 90))
    molecule.rotate(angle)
    cdxml = board.to_cdxml()
    expected = {bond.get("id") for bond in etree.fromstring(cdxml.encode()).iter("b")}
    assert len(expected) == source.GetNumBonds()
    svg = board.to_svg()
    bonds = etree.fromstring(svg.encode()).findall('.//*[@data-cdxml-tag="b"]')
    assert {bond.get("data-cdxml-id") for bond in bonds} == expected
    assert all(len(bond) for bond in bonds)
    reopened = Canvas.from_string(cdxml)
    assert [(a.isotope, a.atom_map) for a in reopened.find(Atom)] == [
        (a.GetIsotope(), a.GetAtomMapNum()) for a in source.GetAtoms()
    ]
    assert ink(reopened.to_svg()) == ink(board.rebuild().to_svg()) == ink(svg)
    assert board.to_cdxml() == cdxml
