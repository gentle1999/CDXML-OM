"""Single-record input boundaries and conversion of concrete reaction templates."""

import subprocess
import sys

import pytest

from cdxml_om.canvas import BondStyle
from cdxml_om.canvas.chemistry import AtomConfiguration, BondConfiguration
from cdxml_om.canvas.importers import ReactionDepiction, depict, depict_reaction
from cdxml_om.canvas.importers.formats import (
    molecule_from_inchi,
    molecule_from_molblock,
    molecule_from_smiles,
    reaction_from_rxnblock,
    reaction_from_smiles,
)


@pytest.fixture(scope="module")
def chem():
    return pytest.importorskip("rdkit.Chem")


@pytest.fixture(scope="module")
def reactions():
    return pytest.importorskip("rdkit.Chem.rdChemReactions")


@pytest.fixture(scope="module")
def layout():
    return pytest.importorskip("rdkit.Chem.rdDepictor")


def _graph_snapshot(chem, reaction):
    flags = chem.PropertyPickleOptions
    members = (*reaction.GetReactants(), *reaction.GetProducts(), *reaction.GetAgents())
    return tuple(mol.ToBinary(flags.AllProps | flags.CoordsAsDouble) for mol in members)


def _assert_shape(source, actual):
    assert source.GetNumAtoms() == actual.GetNumAtoms()
    assert source.GetNumBonds() == actual.GetNumBonds()
    for i in range(source.GetNumAtoms()):
        before = tuple(source.GetConformer().GetAtomPosition(i))
        after = tuple(actual.GetConformer().GetAtomPosition(i))
        assert before == pytest.approx(after, abs=0.0001)


def test_input_modules_and_reactions_have_no_eager_rdkit_dependency():
    script = """
import sys
from cdxml_om.canvas.importers import depict_reaction
from cdxml_om.canvas.importers.formats import (
    molecule_from_smiles, molecule_from_inchi, reaction_from_smiles
)
assert 'rdkit' not in sys.modules
sys.modules['rdkit'] = None
for read, sample in (
    (molecule_from_smiles, 'CC'),
    (molecule_from_inchi, 'InChI=1S/H2O/h1H2'),
    (reaction_from_smiles, 'CC>>CO'),
    (depict_reaction, object()),
):
    try:
        read(sample)
    except ImportError as exc:
        assert 'cdxml-om[rdkit]' in str(exc)
    else:
        raise AssertionError('must require RDKit at the input boundary')
"""
    subprocess.run([sys.executable, "-c", script], check=True)


def test_smiles_preserves_hydrogen_vertices_mappings_isotope_and_charge(chem):
    mol = molecule_from_smiles(" [H:31][O:2][13CH3:7].[Na+]\n")
    assert isinstance(mol, chem.Mol)
    rows = depict(mol).atoms
    assert [a.symbol for a in rows] == ["H", "O", "C", "Na"]
    assert [a.atom_map for a in rows] == [31, 2, 7, 0]
    assert [a.hydrogens for a in rows] == [0, 0, 3, 0]
    assert rows[2].isotope == 13
    assert rows[3].charge == 1


@pytest.mark.parametrize("v3000", [False, True])
def test_molblock_keeps_blank_title_explicit_h_and_2d_coordinates(chem, layout, v3000):
    source = chem.AddHs(chem.MolFromSmiles("[13CH3:47][OH:8]"))
    layout.Compute2DCoords(source)
    block = chem.MolToMolBlock(source, forceV3000=v3000)
    assert block.startswith("\n")
    mol = molecule_from_molblock(block.replace("\n", "\r\n"))
    _assert_shape(source, mol)
    drawing = depict(mol)
    assert [a.atom_map for a in drawing.atoms[:2]] == [47, 8]
    assert drawing.atoms[0].isotope == 13
    assert [a.symbol for a in drawing.atoms].count("H") == 4


def test_mdl_zero_placeholders_get_fresh_coordinates(chem):
    source = chem.MolFromSmiles("CCO")
    conf = chem.Conformer(3)
    conf.Set3D(False)
    source.AddConformer(conf)
    mol = molecule_from_molblock(chem.MolToMolBlock(source))
    assert mol.GetNumConformers() == 0
    assert len({a.position for a in depict(mol).atoms}) == 3


@pytest.mark.parametrize(
    "inchi, symbols, isotope",
    [
        ("InChI=1S/CH4/h1H4/i1+1", "C", 13),
        ("InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3", "CCO", 0),
    ],
)
def test_inchi_reads_ordinary_mols_and_isotopes(chem, inchi, symbols, isotope):
    mol = molecule_from_inchi(inchi)
    assert isinstance(mol, chem.Mol)
    atoms = depict(mol).atoms
    assert "".join(a.symbol for a in atoms) == symbols
    assert atoms[0].isotope == isotope


def test_inchi_preserves_specified_stereochemistry(chem):
    original = chem.MolFromSmiles("C[C@H](O)F")
    roundtrip = molecule_from_inchi(chem.MolToInchi(original))
    assert [a.cip for a in depict(roundtrip).atoms if a.cip] == [AtomConfiguration.R]


@pytest.mark.parametrize(
    "parser",
    [
        molecule_from_smiles,
        molecule_from_molblock,
        molecule_from_inchi,
        reaction_from_smiles,
        reaction_from_rxnblock,
    ],
)
def test_empty_and_non_text_inputs_do_not_reach_the_parser(parser):
    with pytest.raises(TypeError, match="text"):
        parser(b"CC")
    for text in (" ", "\n", "CC\0CO"):
        with pytest.raises(ValueError):
            parser(text)


@pytest.mark.parametrize(
    "text",
    ["not-smiles", "CC ethane", "C..O", "CC\nCO", "CC |$label$|", "CO\tname", "C[CH5]", "CC>>CO"],
)
def test_smiles_requires_exactly_one_complete_token(chem, text):
    with pytest.raises(ValueError, match="SMILES"):
        molecule_from_smiles(text)


@pytest.mark.parametrize(
    "text",
    [
        "CC",
        ">>C",
        "C>>",
        "C>O>",
        "C>F>O>O",
        "C.>>N",
        "C>>.C",
        "C>O..C>C",
        "CC>>C\nO>>F",
        "CC>>O|$label$|",
        "CC>>O name",
        "C[CH5]>>O",
        "CO>>C#",
    ],
)
def test_reaction_smiles_rejects_partial_records_and_empty_components(chem, text):
    with pytest.raises(ValueError):
        reaction_from_smiles(text)


@pytest.mark.parametrize(
    "text",
    ["CCO", "InChI=1S/", "InChI=1S/H2O/h1H2/", "InChI=1S/H2O/h1H2/x", "InChI=1S/H2O/h1H2\nother"],
)
def test_inchi_requires_a_complete_record_without_parser_warnings(chem, text):
    with pytest.raises(ValueError, match="InChI"):
        molecule_from_inchi(text)


@pytest.mark.parametrize("v3000", [False, True])
def test_mdl_readers_reject_truncated_multiple_and_appended_records(chem, reactions, v3000):
    mol = chem.MolToMolBlock(chem.MolFromSmiles("CC"), forceV3000=v3000)
    rxn = reactions.ReactionToRxnBlock(reaction_from_smiles("CC>>CO"), forceV3000=v3000)
    for parser, block in ((molecule_from_molblock, mol), (reaction_from_rxnblock, rxn)):
        for wrong in (
            block.rsplit("M  END", 1)[0],
            block + block,
            block + "name",
            block + "$$$$\n",
        ):
            with pytest.raises(ValueError):
                parser(wrong)
    with pytest.raises(ValueError):
        reaction_from_rxnblock(rxn + mol)


def test_reaction_smiles_produces_native_templates_in_source_order(chem, reactions):
    raw = reaction_from_smiles("[H:4][O:2][CH3:1].[Cl-:3]>N.O>[H:4][Cl:3].[O-:2][CH3:1]")
    assert isinstance(raw, reactions.ChemicalReaction)
    before = _graph_snapshot(chem, raw)
    drawing = depict_reaction(raw)
    assert isinstance(drawing, ReactionDepiction)
    assert type(drawing.reactants) is type(drawing.products) is type(drawing.agents) is tuple
    assert [[a.atom_map for a in m.atoms] for m in drawing.reactants] == [[4, 2, 1], [3]]
    assert [[a.atom_map for a in m.atoms] for m in drawing.products] == [[4, 3], [2, 1]]
    assert [m.atoms[0].symbol for m in drawing.agents] == ["N", "O"]
    assert drawing.products[1].atoms[0].charge == -1
    assert _graph_snapshot(chem, raw) == before


@pytest.mark.parametrize("v3000", [False, True])
def test_rxnblock_preserves_coordinates_hydrogen_maps_and_agents(chem, reactions, layout, v3000):
    source = reaction_from_smiles("[H:4][O:2][13CH3:1].[Cl-:3]>N.O>[H:4][Cl:3].[O-:2][13CH3:1]")
    for mol in (*source.GetReactants(), *source.GetProducts(), *source.GetAgents()):
        layout.Compute2DCoords(mol)
    block = reactions.ReactionToRxnBlock(source, separateAgents=True, forceV3000=v3000)
    raw = reaction_from_rxnblock(block)
    for read_role in ("GetReactants", "GetProducts", "GetAgents"):
        before = getattr(source, read_role)()
        after = getattr(raw, read_role)()
        for original, restored in zip(before, after, strict=True):
            _assert_shape(original, restored)
    snapshots = _graph_snapshot(chem, raw)
    drawing = depict_reaction(raw)
    assert [a.atom_map for a in drawing.reactants[0].atoms] == [4, 2, 1]
    assert [a.atom_map for a in drawing.products[0].atoms] == [4, 3]
    assert drawing.products[1].atoms[1].isotope == 13
    assert [m.atoms[0].symbol for m in drawing.agents] == ["N", "O"]
    assert _graph_snapshot(chem, raw) == snapshots


@pytest.mark.parametrize("v3000", [False, True])
def test_rxnblock_stereochemistry_with_real_2d_coordinates(reactions, layout, v3000):
    source = reaction_from_smiles("[13CH3:9][C@H:1]([OH:2])F>>[13CH3:9][C@@H:1]([OH:2])F")
    for mol in (*source.GetReactants(), *source.GetProducts()):
        layout.Compute2DCoords(mol)
    block = reactions.ReactionToRxnBlock(source, forceV3000=v3000)
    drawing = depict_reaction(reaction_from_rxnblock(block))
    assert drawing.reactants[0].atoms[1].cip is AtomConfiguration.R
    assert drawing.products[0].atoms[1].cip is AtomConfiguration.S


def test_concrete_default_smarts_templates_preserve_hydrogens_element_and_order(chem, reactions):
    reaction = reactions.ReactionFromSmarts("[C:1](=[O:2])O.[N:3]>[Na+]>[C:1](=[O:2])[N:3]")
    before = _graph_snapshot(chem, reaction)
    drawing = depict_reaction(reaction)
    assert [a.atom_map for a in drawing.reactants[0].atoms] == [1, 2, 0]
    assert [a.hydrogens for a in drawing.reactants[0].atoms] == [1, 0, 1]
    assert [a.atom_map for a in drawing.products[0].atoms] == [1, 2, 3]
    assert [b.order for b in drawing.products[0].bonds] == [2, 1]
    assert drawing.agents[0].atoms[0].charge == 1
    assert _graph_snapshot(chem, reaction) == before
    assert reaction.GetReactants()[0].HasQuery()


def test_default_smarts_keeps_stereo_aromaticity_and_map_numbers(chem, reactions):
    reaction = reactions.ReactionFromSmarts(
        "[13CH3:9][C@H:1]([OH:2])F.F/C=C/F>c1ccccc1>[13CH3:9][C@@H:1]([OH:2])F.F/C=C\\F"
    )
    before = _graph_snapshot(chem, reaction)
    drawing = depict_reaction(reaction)
    assert drawing.reactants[0].atoms[1].cip is AtomConfiguration.R
    assert drawing.products[0].atoms[1].cip is AtomConfiguration.S
    assert drawing.reactants[0].atoms[0].isotope == 13
    assert [a.atom_map for a in drawing.products[0].atoms] == [9, 1, 2, 0]
    assert [a.hydrogens for a in drawing.products[0].atoms] == [3, 1, 1, 0]
    assert drawing.reactants[1].bonds[1].cip is BondConfiguration.E
    assert drawing.products[1].bonds[1].cip is BondConfiguration.Z
    assert {d.bonds[0].style for d in (drawing.reactants[0], drawing.products[0])} == {
        BondStyle.WEDGE,
        BondStyle.HASHED_WEDGE,
    }
    assert sorted(b.order for b in drawing.agents[0].bonds) == [1, 1, 1, 2, 2, 2]
    assert _graph_snapshot(chem, reaction) == before


@pytest.mark.parametrize(
    "smarts",
    [
        "[*:1]>>[CH4:1]",
        "[C,N:1]>>C",
        "[C;R:1]>>C",
        "[C;D2:1]>>C",
        "[$(C=O):1]>>C",
        "[C;!H:1]>>C",
        "C~O>>CO",
        "C-,=O>>CO",
        "C@O>>CO",
        "CO>>[Cl,Br]",
        "C>[O,N]>C",
        "[C;H3;H2:1]>>[CH4:1]",
    ],
)
def test_nonconcrete_reaction_queries_fail_instead_of_becoming_ordinary_structures(
    chem,
    reactions,
    smarts,
):
    reaction = reactions.ReactionFromSmarts(smarts)
    before = _graph_snapshot(chem, reaction)
    with pytest.raises(ValueError, match="query"):
        depict_reaction(reaction)
    assert _graph_snapshot(chem, reaction) == before


def test_inversion_without_an_absolute_template_is_not_silently_dropped(reactions):
    reaction = reactions.ReactionFromSmarts("[C:1]>>[C:1]")
    reaction.GetProducts()[0].GetAtomWithIdx(0).SetIntProp("molInversionFlag", 1)
    with pytest.raises(ValueError, match="relative stereochemistry"):
        depict_reaction(reaction)


def test_reaction_requires_a_native_reaction_with_both_sides(chem, reactions):
    with pytest.raises(TypeError, match="ChemicalReaction"):
        depict_reaction(chem.MolFromSmiles("CCO"))
    with pytest.raises(ValueError, match="reactants and products"):
        depict_reaction(reactions.ChemicalReaction())


@pytest.mark.parametrize("v3000", [False, True])
def test_rxnblock_radicals_are_concrete_even_when_rdkit_uses_query_atoms(reactions, v3000):
    raw = reaction_from_smiles("[CH3:7]>>[CH3:7]")
    block = reactions.ReactionToRxnBlock(raw, forceV3000=v3000)
    reaction = depict_reaction(reaction_from_rxnblock(block))
    for mol in (*reaction.reactants, *reaction.products):
        assert mol.atoms[0].atom_map == 7
        assert mol.atoms[0].radical_electrons == 1


@pytest.mark.parametrize("v3000", [False, True])
def test_unrecognised_connection_table_records_are_not_silently_skipped(chem, reactions, v3000):
    mol = chem.MolToMolBlock(chem.MolFromSmiles("CC"), forceV3000=v3000)
    rxn = reactions.ReactionToRxnBlock(reaction_from_smiles("CC>>CO"), forceV3000=v3000)
    for parser, block in ((molecule_from_molblock, mol), (reaction_from_rxnblock, rxn)):
        damaged = block.replace("M  END", "M  BAD  1   2\nM  END", 1)
        with pytest.raises(ValueError):
            parser(damaged)


def test_rxnblock_zero_placeholders_do_not_become_coincident_atoms(chem, reactions):
    raw = reaction_from_smiles("CC>>CO")
    for mol in (*raw.GetReactants(), *raw.GetProducts()):
        conf = chem.Conformer(2)
        conf.Set3D(False)
        mol.AddConformer(conf)
    block = reactions.ReactionToRxnBlock(raw, forceV3000=True)
    drawing = depict_reaction(reaction_from_rxnblock(block))
    for molecule in drawing.reactants + drawing.products:
        assert molecule.atoms[0].position != molecule.atoms[1].position


@pytest.mark.parametrize("v3000", [False, True])
@pytest.mark.parametrize(
    "smiles,expected",
    [("F/C=C/F", BondConfiguration.E), ("F/C=C\\F", BondConfiguration.Z), ("CC=CC", None)],
)
def test_mdl_input_distinguishes_assigned_and_unspecified_double_bonds(
    chem,
    layout,
    v3000,
    smiles,
    expected,
):
    source = chem.MolFromSmiles(smiles)
    layout.Compute2DCoords(source)
    block = chem.MolToMolBlock(source, forceV3000=v3000)
    restored = molecule_from_molblock(block)
    drawing = depict(restored)
    assert drawing.bonds[1].cip is expected
    assert drawing.bonds[1].style is (BondStyle.WAVY if expected is None else BondStyle.SOLID)


@pytest.mark.parametrize("v3000", [False, True])
def test_rxnblock_keeps_double_bond_geometry_from_both_sides(layout, reactions, v3000):
    raw = reaction_from_smiles("F/C=C/F.CC=CC>>F/C=C\\F.CC=CC")
    for mol in (*raw.GetReactants(), *raw.GetProducts()):
        layout.Compute2DCoords(mol)
    block = reactions.ReactionToRxnBlock(raw, forceV3000=v3000)
    drawing = depict_reaction(reaction_from_rxnblock(block))
    assert drawing.reactants[0].bonds[1].cip is BondConfiguration.E
    assert drawing.products[0].bonds[1].cip is BondConfiguration.Z
    for side in drawing.reactants, drawing.products:
        assert side[1].bonds[1].style is BondStyle.WAVY
        assert side[1].bonds[1].cip is None
