"""CDXML chemistry, wedge appearance and independent re-perception of edited graphs."""

from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest
from tests.paths import FIXTURES

from cdxml_om import Bond as NativeBond
from cdxml_om import Node, NodeGeometry
from cdxml_om.canvas import BondStyle, Canvas, Molecule, StyleSheet
from cdxml_om.canvas.importers import depict
from cdxml_om.canvas.importers.formats import molecule_from_smiles

SAVED = FIXTURES / "rdkit" / "stereochemistry.cdxml"


@pytest.fixture(scope="module")
def chem():
    return pytest.importorskip("rdkit.Chem")


@pytest.fixture(scope="module")
def layout():
    return pytest.importorskip("rdkit.Chem.rdDepictor")


def _labels(mol):
    return [
        item.GetProp("_CIPCode")
        for item in (*mol.GetAtoms(), *mol.GetBonds())
        if item.HasProp("_CIPCode")
    ]


def _draw(source):
    board = Canvas(unit="pt")
    page = board.add_page(width=320, height=220)
    return board, page.molecule_from_rdkit(source, at=(160, 110))


@pytest.mark.parametrize(
    "smiles",
    [
        "C[C@H](O)C(=O)O",
        "C[C@@H](O)C(=O)O",
        "F[C@](Cl)(Br)I",
        "F[C@@](Cl)(Br)I",
        "N[C@@H](C)C(=O)O",
        "[H][C@](F)(Cl)Br",
        "F[C@H](Cl)C[C@@H](O)CC",
        "C[C@H](O)[C@@H](O)C",
        "C[C@H]1CCCC[C@@H]1Cl",
        "C[S@@](=O)CC",
        "C[P@](=O)(O)CC",
        "C[Se@](=O)CC",
        "C[Se@@](=O)CC",
        "[2H][C@H]([18OH])[13CH3]",
        "C[C@@H](F)/C=C/C",
        "F/C=C/F",
        r"F/C=C\F",
        r"C/C(Cl)=C(\F)Br",
        "C/C=C/C=C/C",
        r"C/C=C\C=C/C",
        "CC=CC",
        "F/C=C/C=CC",
        "C/C=N/O",
        r"N/N=N\N",
        "C1CCC/C=C/CC1",
    ],
)
def test_current_and_saved_stereochemistry_are_equivalent_after_motion(chem, smiles):
    source = molecule_from_smiles(smiles)
    before = source.ToBinary(chem.PropertyPickleOptions.AllProps)
    board, handle = _draw(source)
    handle.rotate(73)
    handle.scale(1.3)
    text = board.to_cdxml()
    assert source.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    expected = chem.MolToSmiles(chem.Mol(source))
    copy = Canvas.from_string(text)
    (restored,) = copy.pages[0].find(Molecule)
    for mol in (handle.to_rdkit(), restored.to_rdkit()):
        assert chem.MolToSmiles(mol) == expected
    assert restored.to_smiles() == expected
    assert copy.to_cdxml() == text
    # Older external parsers do not handle the selenium lone pair.
    if "Se@" not in smiles or pytest.importorskip("rdkit").__version__ >= "2026.03":
        for xml in (text, board.rebuild().to_cdxml(), copy.rebuild().to_cdxml()):
            (raw,) = chem.MolsFromCDXML(xml, sanitize=True, removeHs=False)
            assert chem.MolToSmiles(raw) == expected


@pytest.mark.parametrize("smiles", ["C[C@H](O)F", "F[C@@](Cl)(Br)I", "C[Se@](=O)CC"])
def test_ordering_uses_graph_winding_instead_of_cip_and_follows_id_changes(chem, smiles):
    source = molecule_from_smiles(smiles)
    board, _ = _draw(source)
    doc = board.layout().to_document()
    node = doc.find(Node)[1]
    assert node.node_geometry is NodeGeometry.TETRAHEDRAL
    order = list(doc.find(NativeBond))[: source.GetAtomWithIdx(1).GetDegree()]
    if len(order) == 3:
        order.append(None)
    if "CCW" in str(source.GetAtomWithIdx(1).GetChiralTag()):
        order[-1], order[-2] = order[-2], order[-1]
    assert tuple(node.bond_ordering) == tuple(order)
    doc.rename_id(order[0], 7555)
    assert 'BondOrdering="7555 ' in doc.to_string()
    assert doc.validate().is_valid


@pytest.mark.parametrize("v3000", [False, True])
@pytest.mark.parametrize("direction", ["BEGINWEDGE", "BEGINDASH", "UNKNOWN"])
def test_mdl_preserves_the_specifically_marked_single_bond(chem, layout, v3000, direction):
    mol = chem.MolFromSmiles("CC(O)F")
    layout.Compute2DCoords(mol)
    mol.GetBondWithIdx(1).SetBondDir(getattr(chem.BondDir, direction))
    block = chem.MolToMolBlock(mol, forceV3000=v3000)
    board = Canvas()
    handle = board.add_page(width=10, height=8).molecule_from_molblock(block, at=(5, 4))
    style = {
        "BEGINWEDGE": BondStyle.WEDGE,
        "BEGINDASH": BondStyle.HASHED_WEDGE,
        "UNKNOWN": BondStyle.WAVY,
    }[direction]
    assert [b.style for b in handle.bonds] == [BondStyle.SOLID, style, BondStyle.SOLID]
    assert handle.bonds[1].start is handle.atoms[1]
    expected = chem.MolFromMolBlock(block, removeHs=False)
    assert chem.MolToSmiles(handle.to_rdkit()) == chem.MolToSmiles(expected)
    (back,) = chem.MolsFromCDXML(board.to_cdxml(), removeHs=False)
    assert chem.MolToSmiles(back) == chem.MolToSmiles(expected)


@pytest.mark.parametrize("smiles", ["F[C@H](Cl)Br", "F[C@@](Cl)(Br)I", "C[S@@](=O)CC"])
@pytest.mark.parametrize("conflict", [False, True])
def test_native_bond_ordering_restores_or_checks_the_winding(chem, smiles, conflict):
    source = molecule_from_smiles(smiles)
    board, _ = _draw(source)
    tree = ET.fromstring(board.to_cdxml())
    f = tree.find(".//fragment")
    node = f.find("n[@BondOrdering]")
    node.attrib.pop("AS")
    if conflict:
        a, b, c, d = node.get("BondOrdering").split()
        node.set("BondOrdering", f"{b} {a} {c} {d}")
    else:
        del f.find("b[@Display]").attrib["Display"]
    for edge in reversed(f.findall("b")):
        f.remove(edge)
        f.append(edge)
    (mol,) = Canvas.from_string(ET.tostring(tree, encoding="unicode")).pages[0].find(Molecule)
    if conflict:
        with pytest.raises(ValueError, match="tetrahedral order disagree"):
            mol.to_rdkit()
    else:
        assert chem.MolToSmiles(mol.to_rdkit()) == chem.MolToSmiles(source)


@pytest.mark.parametrize("v3000", [False, True])
def test_mdl_edge_is_retained_but_direction_tracks_the_selected_view(chem, layout, v3000):
    mol = chem.MolFromSmiles("CC(O)F")
    layout.Compute2DCoords(mol)
    mol.GetBondWithIdx(1).SetBondDir(chem.BondDir.BEGINWEDGE)
    block = chem.MolToMolBlock(mol, forceV3000=v3000)
    saved = chem.MolFromMolBlock(block, removeHs=False)
    mirror = chem.Conformer(saved.GetConformer())
    for i in range(saved.GetNumAtoms()):
        x, y, z = mirror.GetAtomPosition(i)
        mirror.SetAtomPosition(i, (-x, y, z))
    index = saved.AddConformer(mirror, assignId=True)
    before = saved.ToBinary(chem.PropertyPickleOptions.AllProps)
    board = Canvas()
    page = board.add_page(width=16, height=8)
    original = page.molecule_from_rdkit(saved, at=(4, 4))
    reflected = page.molecule_from_rdkit(saved, at=(12, 4), conformer=index)
    assert saved.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    assert original.bonds[1].style is BondStyle.WEDGE
    assert reflected.bonds[1].style is BondStyle.HASHED_WEDGE
    expected = chem.MolToSmiles(saved)
    assert [chem.MolToSmiles(h.to_rdkit()) for h in (original, reflected)] == [expected] * 2


@pytest.mark.parametrize("v3000", [False, True])
@pytest.mark.parametrize("tag", ["@", "@@"])
def test_mdl_neutral_selenium_wedge_is_sufficient_on_its_own(chem, v3000, tag):
    mol = molecule_from_smiles(f"C[Se{tag}](=O)CC")
    block = chem.MolToMolBlock(mol, forceV3000=v3000)
    doc = Canvas()
    handle = doc.add_page(width=10, height=8).molecule_from_molblock(block, at=(5, 4))
    assert chem.MolToSmiles(handle.to_rdkit()) == chem.MolToSmiles(mol)


@pytest.mark.parametrize("edge", [0, 2, 4])
def test_unknown_single_bond_cannot_cancel_specified_double_bonds(chem, edge):
    source = chem.MolFromSmiles("C/C=C/C=C/Cl")
    source.GetBondWithIdx(edge).SetBondDir(chem.BondDir.UNKNOWN)
    board = Canvas()
    page = board.add_page(width=12, height=8)
    before = board.to_cdxml()
    with pytest.raises(ValueError, match="conflicting double bond"):
        page.molecule_from_rdkit(source, at=(6, 4))
    assert board.to_cdxml() == before and not page.find(Molecule)


@pytest.mark.parametrize("slash", ["/", "\\"])
def test_mapping_only_ligand_difference_retains_relative_sides_without_false_cip(chem, slash):
    source = chem.MolFromSmiles("[CH3:1]/[C:3]([CH3:2])=[CH:4]" + slash + "[OH:5]")
    board, _ = _draw(source)
    assert ' BS="' not in board.to_cdxml()
    (handle,) = Canvas.from_string(board.to_cdxml()).pages[0].find(Molecule)
    restored = handle.to_rdkit()
    assert chem.MolToSmiles(restored) == chem.MolToSmiles(source)
    assert not any(b.HasProp("_CIPCode") for b in restored.GetBonds())


@pytest.mark.parametrize("smiles", ["CC(C)=CCl", "CC(C)=C[Cl:1]"])
def test_unrelated_map_does_not_make_equivalent_groups_stereogenic(chem, smiles):
    mol = chem.MolFromSmiles(smiles)
    bond = mol.GetBondWithIdx(2)
    bond.SetStereoAtoms(0, 4)
    bond.SetStereo(chem.BondStereo.STEREOZ)
    with pytest.raises(ValueError, match="non-stereogenic"):
        depict(mol)


def test_isotopic_allene_center_preserves_both_mass_and_axis(chem):
    board = Canvas()
    board.add_page(width=10, height=8).molecule_from_smiles("FC=[13C@AL2]=CBr", at=(5, 4))
    text = board.to_cdxml()
    node = ET.fromstring(text).find('.//n[@Isotope="13"]')
    assert node.get("BondOrdering") and node.get("Geometry") == "Tetrahedral"
    (drawing,) = Canvas.from_string(text).pages[0].find(Molecule)
    center = drawing.to_rdkit().GetAtomWithIdx(2)
    assert center.GetIsotope() == 13
    assert center.GetChiralTag() == chem.ChiralType.CHI_ALLENE
    assert center.GetIntProp("_chiralPermutation") == 2
    assert "[13C@AL2]" in drawing.to_smiles(canonical=False)
    assert ">C<" in board.to_svg() and ">13<" in board.to_svg()


def test_double_bond_other_substituent_must_be_on_the_opposite_side(chem, layout):
    source = chem.MolFromSmiles("F/C(Cl)=C(/Br)I")
    layout.Compute2DCoords(source)
    bond = source.GetBondWithIdx(2)
    first, _ = bond.GetStereoAtoms()
    other = 0 if first == 2 else 2
    conf = source.GetConformer()
    v = conf.GetAtomPosition(first)
    x = conf.GetAtomPosition(1)
    conf.SetAtomPosition(other, x + (v - x) * 0.65)
    with pytest.raises(ValueError, match="contradict"):
        depict(source)


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize(
    ("smiles", "expected"),
    [
        ("C=C=C", [1]),
        ("FC=[C@AL1]=CBr", [2]),
        ("C=C=C=C=C", [1, 2, 3]),
        ("CCN=C=O", [3]),
        ("O=C=O", [1]),
        ("CC=CC", []),
        ("c1ccccc1", []),
        ("C=CC=C", []),
    ],
)
def test_explicit_c_only_at_cumulated_double_bonds_when_sheet_hides_carbon(
    smiles, expected, force, chem
):
    board = Canvas(stylesheet=StyleSheet(show_non_terminal_carbon_labels=force))
    page = board.add_page(width=14, height=9)
    handle = page.molecule_from_smiles(smiles, at=(7, 4))
    nodes = ET.fromstring(board.to_cdxml()).findall(".//n")
    labels = [
        i for i, n in enumerate(nodes) if n.get("Element", "6") == "6" and n.find("t/s") is not None
    ]
    if force:
        assert set(expected) <= set(labels)
    else:
        assert labels == expected
    for index in expected:
        assert nodes[index].find("t/s").text == "C"
    if expected:
        assert ">C<" in board.to_svg()
    assert chem.MolToSmiles(handle.to_rdkit()) == chem.MolToSmiles(molecule_from_smiles(smiles))


@pytest.mark.parametrize("stage", ["new", "layout", "reopen"])
def test_hand_drawn_carbon_becomes_visible_on_connecting_second_double_bond(stage):
    board = Canvas()
    mol = board.add_page(width=8, height=6).molecule(at=(4, 3))
    left, middle, right = [mol.atom("C", at=(x, 0)) for x in (-1, 0, 1)]
    mol.bond(left, middle, order=2)
    if stage == "layout":
        board.layout()
    if stage == "reopen":
        board = Canvas.from_string(board.to_cdxml())
        (mol,) = board.pages[0].find(Molecule)
        _, middle, right = mol.atoms
    mol.bond(middle, right, order=2)
    for state in [board, board.rebuild(), Canvas.from_string(board.to_cdxml()).rebuild()]:
        nodes = ET.fromstring(state.to_cdxml()).findall(".//n")
        assert ["".join(n.itertext()) for n in nodes] == ["", "C", ""]
        assert state.to_svg().count(">C<") == 1


def test_real_chemdraw_25_resave_contains_the_expected_native_stereo_records():
    # An actual Windows SaveAs of examples/rdkit_drawing/stereochemistry.py.
    tree = ET.parse(SAVED)
    assert tree.getroot().get("CreationProgram") == "ChemDraw 25.5.0.5789"
    fragments = tree.findall(".//fragment")
    assert len(fragments) == 16
    for entry in fragments[:8]:
        assert entry.find("n[@Geometry]") is None
        assert entry.find("n[@BondOrdering]") is None
        assert entry.find('n/annotation[@Keyword="cdxml-om.stereo-center"]') is not None
    for i, expected in ((8, [0, 1, 5, 4]), (9, [0, 1, 4, 5])):
        entry = fragments[i]
        (center,) = entry.findall('n[@Geometry="Tetrahedral"]')
        assert center.find("t/s").text == "C"
        ids = [e.get("id") for e in entry.findall("b")]
        assert [ids.index(j) for j in center.get("BondOrdering").split()] == expected
    assert [f.find("n[@AS]").get("AS") for f in fragments[12:14]] == ["R", "S"]
    assert [f.find("b[@BS]").get("BS") for f in fragments[14:]] == ["E", "Z"]


def test_molecules_from_chemdraw_resave_have_the_same_stereochemistry_as_the_recipe(chem):
    from examples.rdkit_drawing.stereochemistry import build

    def signatures(board):
        before = board.to_cdxml()
        results = []
        for molecule in board.pages[0].find(Molecule):
            mol = molecule.to_rdkit()
            centers = [
                (a.GetIdx(), str(a.GetChiralTag()), a.GetIntProp("_chiralPermutation"))
                for a in mol.GetAtoms()
                if a.HasProp("_chiralPermutation")
            ]
            axes = [str(b.GetStereo()) for b in mol.GetBonds() if "ATROP" in str(b.GetStereo())]
            arrows = [
                (b.GetBeginAtomIdx(), b.GetEndAtomIdx())
                for b in mol.GetBonds()
                if str(b.GetBondType()) == "DATIVE"
            ]
            results.append((chem.MolToSmiles(mol), centers, axes, arrows, _labels(mol)))
        assert before == board.to_cdxml()
        return results

    expected = signatures(build())
    opened = Canvas.from_file(SAVED)
    assert (
        signatures(opened)
        == expected
        == signatures(Canvas.from_string(opened.rebuild().to_cdxml()))
    )
    assert [c[1][0][2] for c in expected[:10]] == [1, 2] * 5
    assert [c[1][0][1] for c in expected[8:10]] == ["CHI_ALLENE"] * 2
    assert [c[2] for c in expected[10:12]] == [["STEREOATROPCW"], ["STEREOATROPCCW"]]
    assert [c[-1] for c in expected[12:]] == [["R"], ["S"], ["E"], ["Z"]]


@pytest.mark.parametrize("length", [14.4, 24, 36])
def test_svg_all_four_strokes_clear_the_central_c(chem, length):
    board = Canvas(unit="pt", stylesheet=StyleSheet(bond_length=length))
    board.add_page(width=300, height=200).molecule_from_smiles("C=C=C", at=(150, 100))
    svg = ET.fromstring(board.to_svg())
    (label,) = svg.findall(".//{*}text")
    assert "".join(label.itertext()) == "C"
    cx = float(label.get("x"))
    ends = [
        sorted((float(line.get("x1")), float(line.get("x2")))) for line in svg.findall(".//{*}line")
    ]
    assert len(ends) == 4
    assert sum(last < cx - 3 for _, last in ends) == 2
    assert sum(first > cx + 3 for first, _ in ends) == 2


@pytest.mark.parametrize(
    "example",
    [
        "[13CH3:9][C@H:1]([OH:2])[F:3]>>[13CH3:9][C@@H:1]([OH:2])[F:3]",
        r"[F:4]/[CH:3]=[CH:2]/[Cl:1]>>[F:4]/[CH:3]=[CH:2]\[Cl:1]",
        "FC=[C@AL1]=CBr>>FC=[C@AL2]=CBr",
        "FC=[C@]=CBr>>FC=[C@@]=CBr",
        "[NH3:4]->[Pt@SP1+2:8](<-[NH3:5])(<-[Cl-:6])<-[Cl-:7]>>"
        "[NH3:4]->[Pt@SP2+2:8](<-[NH3:5])(<-[Cl-:6])<-[Cl-:7]",
    ],
)
@pytest.mark.parametrize("flat", [True, False])
def test_reaction_side_and_mapping_do_not_invert_stereo(chem, example, flat):
    board = Canvas()
    reaction = board.add_page(width=20, height=12).reaction_from_smiles(example, at=(10, 6))
    text = board.to_cdxml(flatten_reactions=flat)
    opened = Canvas.from_string(text)
    tree = ET.fromstring(text)
    for role, side, initial in zip(
        ("Reactants", "Products"),
        example.split(">>"),
        (reaction.reactants, reaction.products),
        strict=True,
    ):
        participant = tree.find(".//step").get("ReactionStep" + role)
        owner = opened.get(int(participant))
        (molecule,) = (owner,) if isinstance(owner, Molecule) else owner.find(Molecule)
        expected = molecule_from_smiles(side)
        for actual in (initial[0].to_rdkit(), molecule.to_rdkit()):
            assert chem.MolToSmiles(actual) == chem.MolToSmiles(expected)
            assert [
                a.GetIntProp("_chiralPermutation")
                for a in actual.GetAtoms()
                if a.HasProp("_chiralPermutation")
            ] == [
                a.GetIntProp("_chiralPermutation")
                for a in expected.GetAtoms()
                if a.HasProp("_chiralPermutation")
            ]
    ids = tree.find(".//step").get("ReactionStepAtomMap", "").split()
    mapped = [opened.get(int(i)).atom_map for i in ids]
    assert mapped[::2] == mapped[1::2]
