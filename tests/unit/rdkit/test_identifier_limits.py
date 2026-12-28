"""Detect lossy numeric input before RDKit or a fixed-width field narrows it."""

from __future__ import annotations

import pytest

from cdxml_om import Node
from cdxml_om.canvas import Atom, Canvas
from cdxml_om.canvas.importers.formats import molecule_from_molblock, reaction_from_rxnblock

chem = pytest.importorskip("rdkit.Chem")
rx = pytest.importorskip("rdkit.Chem.rdChemReactions")


@pytest.mark.parametrize("mass", [0, 1, 12, 13, 32767])
@pytest.mark.parametrize("number", [0, 1, 999, 1000, 65536, 2147483647])
def test_representable_fields_retain_the_exact_source_integers(mass, number):
    mol = chem.MolFromSmiles("C")
    atom = mol.GetAtomWithIdx(0)
    atom.SetIsotope(mass)
    atom.SetAtomMapNum(number)
    board = Canvas()
    page = board.add_page(width=12, height=5)
    page.molecule_from_rdkit(mol, at=(6, 2))
    for view in (board, Canvas.from_string(board.to_cdxml())):
        (result,) = view.find(Atom)
        (native,) = view.to_document().find(Node)
        assert native.isotope == mass and native.is_explicit(Node.isotope) == bool(mass)
        assert native.atom_id == (number or None)
        assert result.atom_map == (number or None)
        assert result.isotope == (mass or None)
        assert ("cdxml-om.atom-map" in view.to_cdxml()) == bool(number)
    assert (atom.GetIsotope(), atom.GetAtomMapNum()) == (mass, number)


@pytest.mark.parametrize("field", ["isotope", "atom_map"])
@pytest.mark.parametrize("role", ["molecule", "reactant", "product", "agent"])
def test_invalid_rdkit_input_cannot_partially_attach_a_participant(field, role):
    mol = chem.MolFromSmiles("CO")
    rxn = rx.ReactionFromSmarts("CO>CO>CO", useSmiles=True)
    if role == "reactant":
        mol = rxn.GetReactants()[0]
    elif role == "product":
        mol = rxn.GetProducts()[0]
    elif role == "agent":
        mol = rxn.GetAgents()[0]
    if field == "isotope":
        mol.GetAtomWithIdx(1).SetIsotope(32768)
    else:
        mol.GetAtomWithIdx(1).SetAtomMapNum(-3)
    before = mol.ToBinary(chem.PropertyPickleOptions.AllProps)
    board = Canvas()
    page = board.add_page(width=12, height=5)
    with board.transaction() as tx:
        initial = tx.flush()
        with pytest.raises(ValueError, match=field.replace("_", " ")):
            if role == "molecule":
                page.molecule_from_rdkit(mol)
            else:
                page.reaction_from_rdkit(rxn)
        assert tx.flush() is initial and not page.children
        page.molecule_from_smiles("[13CH4:8]", at=(5, 2))
    assert mol.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    assert [(a.isotope, a.atom_map) for a in board.find(Atom)] == [(13, 8)]


@pytest.mark.parametrize("mass", [32768, 65535, 65536, 65549, 100000])
def test_overflowing_smiles_cannot_become_natural_abundance_or_another_isotope(mass):
    board = Canvas()
    page = board.add_page(width=12, height=5)
    token = f"[{mass}CH4:3]"
    with pytest.raises(ValueError, match="isotope"):
        page.molecule_from_smiles(token)
    with pytest.raises(ValueError, match="isotope"):
        page.reaction_from_smiles("C>>" + token)
    assert not page.children


@pytest.mark.parametrize("reaction", [False, True])
@pytest.mark.parametrize("field", ["mass", "mapping"])
def test_v2000_overflow_is_rejected_instead_of_silently_reading_the_first_digits(reaction, field):
    if reaction:
        obj = rx.ReactionFromSmarts("[13CH3:999]O>>[13CH2:999]=O", useSmiles=True)
        block = rx.ReactionToRxnBlock(obj)
        read = reaction_from_rxnblock
    else:
        block = chem.MolToMolBlock(chem.MolFromSmiles("[13CH3:999]O"))
        read = molecule_from_molblock
    read(block)
    if field == "mapping":
        broken = block.replace("999  0  0\n", "1000  0  0\n", 1)
    else:
        broken = block.replace("   1  13\n", "   165536\n", 1)
    assert broken != block
    with pytest.raises(ValueError, match="V3000"):
        read(broken)


@pytest.mark.parametrize("reaction", [False, True])
@pytest.mark.parametrize(
    "replacement",
    [
        "-1 MASS=13",
        "2147483648 MASS=13",
        "70000 MASS=65536",
        "70000 MASS=13.5",
        "70000 MASS=655-\nM  V30 36",
    ],
)
def test_v3000_checks_whole_fields_before_reading_molecules_or_templates(reaction, replacement):
    if reaction:
        obj = rx.ReactionFromSmarts("[13CH3:70000]O>>[13CH2:70000]=O", useSmiles=True)
        block = rx.ReactionToRxnBlock(obj, forceV3000=True)
        method = "reaction_from_rxnblock"
    else:
        block = chem.MolToMolBlock(chem.MolFromSmiles("[13CH3:70000]O"), forceV3000=True)
        method = "molecule_from_molblock"
    marker = "70000 MASS=13"
    assert marker in block
    board = Canvas()
    page = board.add_page(width=12, height=5)
    with pytest.raises(ValueError, match="atom map|isotope"):
        getattr(page, method)(block.replace(marker, replacement, 1))
    assert not page.children
    getattr(page, method)(block, at=(6, 2))
    mapped = [(a.atom_map, a.isotope) for a in board.find(Atom) if a.atom_map]
    assert mapped == [(70000, 13)] * (2 if reaction else 1)
