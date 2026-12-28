"""Local coordination permutations, independently checked in three dimensions."""

from __future__ import annotations

from itertools import permutations
from math import sqrt
from xml.etree import ElementTree as ET

import pytest

from cdxml_om import Bond as NativeBond
from cdxml_om import Node
from cdxml_om.canvas import BondKind, BondStyle, Canvas, Molecule, StereoCenter, StereoClass
from cdxml_om.canvas.importers import depict
from cdxml_om.canvas.importers.formats import molecule_from_smiles

COVALENT = {
    "SP": "F[Pt@SP{}](Cl)(Br)I",
    "TB": "F[Fe@TB{}](Cl)(Br)(I)N",
    "OH": "F[Co@OH{}](Cl)(Br)(I)(N)O",
}
DATIVE = {
    "SP": "N->[Pt@SP{}+2](<-O)(<-[Cl-])<-[Br-]",
    "TB": "N->[Fe@TB{}+2](<-O)(<-[Cl-])(<-[Br-])<-[I-]",
    "OH": "N->[Co@OH{}+3](<-O)(<-[Cl-])(<-[Br-])(<-[I-])<-[F-]",
}
PERMUTATIONS = [
    (kind, i) for kind, size in (("SP", 3), ("TB", 20), ("OH", 30)) for i in range(1, size + 1)
]


@pytest.fixture(scope="module")
def chem():
    return pytest.importorskip("rdkit.Chem")


def _configuration(mol, index=1):
    atom = mol.GetAtomWithIdx(index)
    return str(atom.GetChiralTag()), atom.GetIntProp("_chiralPermutation")


def _perceived(chem, mol, drawing, kind):
    # Lift the drawn substituents into ideal 3D positions using only the
    # visible directions and wedges. Do not read the exporter's permutation.
    probe = chem.Mol(mol)
    chem.RemoveStereochemistry(probe)
    conf = chem.Conformer(probe.GetNumAtoms())
    conf.Set3D(True)
    conf.SetAtomPosition(1, (0, 0, 0))
    cx, cy = drawing.atoms[1].position
    for edge in drawing.bonds:
        ligand = edge.end if edge.begin == 1 else edge.begin
        x, y = drawing.atoms[ligand].position
        x, y = x - cx, cy - y
        depth = {BondStyle.WEDGE: 1, BondStyle.HASHED_WEDGE: -1}.get(edge.style, 0)
        if depth:
            assert edge.begin == 1
        if kind == "SP":
            assert not depth
            p = (x, y, 0)
        elif abs(x) < 1e-6:
            assert not depth
            p = (0, 1 if y > 0 else -1, 0)
        elif kind == "OH":
            assert depth
            p = (1 if x > 0 else -1, 0, depth)
        elif depth:
            p = (-0.5, 0, depth * sqrt(0.75))
        else:
            assert x > 0
            p = (1, 0, 0)
        conf.SetAtomPosition(ligand, p)
    probe.AddConformer(conf)
    chem.AssignStereochemistryFrom3D(probe, replaceExistingTags=True)
    return _configuration(probe)


@pytest.mark.parametrize(("kind", "number"), PERMUTATIONS)
def test_sp_tb_oh_drawing_recovers_exact_local_permutation_from_depth(chem, kind, number):
    source = chem.MolFromSmiles(COVALENT[kind].format(number))
    before = source.ToBinary(chem.PropertyPickleOptions.AllProps)
    drawing = depict(source)
    assert source.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    assert drawing.atoms[1].stereo_center.tag == f"@{kind}{number}"
    assert drawing.atoms[1].cip is None
    assert _perceived(chem, source, drawing, kind) == _configuration(source)


@pytest.mark.parametrize(("kind", "number"), PERMUTATIONS)
def test_donor_arrows_keep_direction_and_permutation_after_reordering(chem, kind, number):
    source = chem.MolFromSmiles(DATIVE[kind].format(number))
    board = Canvas()
    page = board.add_page(width=10, height=8)
    handle = page.molecule_from_rdkit(source, at=(5, 4))
    assert handle.atoms[1].stereo_center.geometry is StereoClass(kind)
    assert all(b.order is BondKind.DATIVE and b.end is handle.atoms[1] for b in handle.bonds)
    assert all(b.style is BondStyle.SOLID for b in handle.bonds)
    handle.rotate(71)
    handle.scale(1.2)
    source_xml = ET.fromstring(board.to_cdxml())
    fragment = source_xml.find(".//fragment")
    node = fragment.findall("n")[1]
    assert (
        node.get("Geometry")
        == {
            "SP": "SquarePlanar",
            "TB": "TrigonalBipyramidal",
            "OH": "Octahedral",
        }[kind]
    )
    assert node.get("AS") is None and node.get("BondOrdering") is None
    # ChemDraw 25.5 drops this attribute. Shuffle bond rows independently.
    del node.attrib["Geometry"]
    for edge in reversed(fragment.findall("b")):
        assert edge.get("Order") == "dative" and edge.get("E") == node.get("id")
        fragment.remove(edge)
        fragment.append(edge)
    view = Canvas.from_string(ET.tostring(source_xml, encoding="unicode"))
    (restored,) = view.pages[0].find(Molecule)
    returned = restored.to_rdkit()
    assert _configuration(returned) == _configuration(source)
    assert all(
        b.GetEndAtomIdx() == 1 and b.GetBondType() == chem.BondType.DATIVE
        for b in returned.GetBonds()
    )
    assert chem.MolToSmiles(returned) == chem.MolToSmiles(source)
    # Without the order rows, the same sphere now has reversed local bond
    # indices. Its chemical identity must still survive a fresh OM rebuild.
    for element in source_xml.iter():
        for annotation in element.findall("annotation"):
            element.remove(annotation)
    unmarked = Canvas.from_string(ET.tostring(source_xml))
    for copy in (unmarked, Canvas.from_string(unmarked.rebuild().to_cdxml())):
        (drawing,) = copy.pages[0].find(Molecule)
        assert drawing.atoms[1].spec.stereo_center is None
        assert len(drawing.atoms[1].coordination_candidates) == 1
        assert chem.MolToSmiles(drawing.to_rdkit()) == chem.MolToSmiles(source)


@pytest.mark.parametrize(
    "smiles",
    [
        "N[Pt@SP1](Cl)(F)Br",
        "N->[Pt@SP1+2](<-N)(<-[Cl-])<-[Cl-]",
        "N->[Pt@SP2+2](<-N)(<-[Cl-])<-[Cl-]",
        "N[Pt@SP](F)(Br)I",
        "O[Mn@OH28](Cl)(C)(N)F",
        "F[Pt@SP3H](Cl)Br",
        "C[Pt@SP1](Cl)Br",
        "F[Pt@SP2]1(Cl)NCCN1",
        "[Co@OH1+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N",
        "C[C@H](OC)CN->[Pt@SP1](<-N)(Cl)Br",
        "N->[Pt@SP2](<-N)(Cl)Br.F[Pt@SP3](Cl)(I)Br",
        "C/C=C/CN->[Pt@SP1](<-N)(Cl)Br",
        "[NH3:4]->[Pt@SP1+2:8](<-[OH2:7])(<-[Cl-:14])<-[Br-:21]",
    ],
)
def test_vacancies_chelates_multiple_centers_and_number_changes(chem, smiles):
    source = molecule_from_smiles(smiles)
    board = Canvas()
    handle = board.add_page(width=18, height=12).molecule_from_smiles(smiles, at=(9, 6))
    doc = board.layout().to_document()
    for i, obj in enumerate((*doc.find(Node), *doc.find(NativeBond))):
        doc.rename_id(obj, 90000 - i)
    opened = Canvas.from_string(doc.to_string())
    for canvas in (opened, Canvas.from_string(opened.rebuild().to_cdxml())):
        (restored,) = canvas.pages[0].find(Molecule)
        assert [a.stereo_center for a in restored.atoms] == [a.stereo_center for a in handle.atoms]
        assert chem.MolToSmiles(restored.to_rdkit()) == chem.MolToSmiles(source)


@pytest.mark.parametrize(
    ("kind", "symbol", "size"), [("SP", "Pt", 4), ("TB", "Fe", 5), ("OH", "Co", 6)]
)
def test_remapping_every_ligand_order_agrees_with_full_explicit_smiles(chem, kind, symbol, size):
    # These references have no vacancies, H placeholders or rings. All 864
    # sequences have independent, unambiguous canonical SMILES.
    reference = {
        chem.MolToSmiles(chem.MolFromSmiles(COVALENT[kind].format(number))): number
        for name, number in PERMUTATIONS
        if name == kind
    }
    center = StereoCenter(StereoClass(kind), 1, size)
    for sequence in permutations(range(size)):
        first, *middle, last = ["F Cl Br I N O".split()[i] for i in sequence]
        branches = "".join(f"({ligand})" for ligand in middle)
        mol = chem.MolFromSmiles(f"{first}[{symbol}@{kind}1]{branches}{last}")
        assert center.remap(sequence).permutation == reference[chem.MolToSmiles(mol)]


@pytest.mark.parametrize(
    ("smiles", "expected", "sites"),
    [
        ("O[Mn@OH28](Cl)(C)(N)F", "@OH10", (0, 2, 5, 3, 4, None)),
        ("C[Pt@SP1](Cl)Br", "@SP2", (0, 3, 2, None)),
        ("F[Pt@SP3H](Cl)Br", "@SP1", (0, 2, 3, None)),
        ("F[Pt@SP1H2]Cl", "@SP1", (0, 2, None, None)),
        ("[Pt@SP1H2](F)Cl", "@SP1", (1, 2, None, None)),
        ("[Fe@TB7](F)(Cl)(Br)I", "@TB2", (1, 2, 4, 3, None)),
        ("F[Co@OH1](Cl)(O)N", "@OH6", (0, 2, 3, None, None, 4)),
        ("F[Pt@SP2]1(Cl)NCCN1", "@SP3", (0, 2, 6, 3)),
        ("F[Pt@SP2]%10(Cl)NCCN%10", "@SP3", (0, 2, 6, 3)),
        ("F[Pt@SP2]%(123)(Cl)NCCN%(123)", "@SP3", (0, 2, 6, 3)),
        ("N1CCN->[Pt@SP1]<-1(Cl)Cl", "@SP2", (3, 6, 5, 0)),
        ("F[Co@OH1]12(NCCS1)(OCCN2)Br", "@OH6", (0, 2, 6, 5, 9, 10)),
        ("F[Co@OH1]12(NCCS2)(OCCN1)Br", "@OH6", (0, 2, 6, 9, 5, 10)),
        ("[Co@OH1+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N", "@OH23", (1, 5, 4, 8, 10, 9)),
    ],
)
def test_smiles_order_is_independent_of_the_installed_parser(chem, smiles, expected, sites):
    board = Canvas()
    drawing = board.add_page(width=16, height=9).molecule_from_smiles(smiles, at=(8, 4))
    tree = ET.fromstring(board.to_cdxml())
    fragment = tree.find(".//fragment")
    for row in reversed(fragment.findall("b")):
        fragment.remove(row)
        fragment.append(row)
    (copy,) = Canvas.from_string(ET.tostring(tree, encoding="unicode")).pages[0].find(Molecule)
    for mol in drawing, copy:
        (metal,) = [a for a in mol.atoms if a.stereo_center]
        assert metal.stereo_center.tag == expected
        ligands = tuple(mol.atoms.index(a) if a else None for a in metal.coordination_sites)
        assert ligands == sites
        rd_atom = mol.to_rdkit().GetAtomWithIdx(mol.atoms.index(metal))
        assert rd_atom.GetIntProp("_chiralPermutation") == metal.stereo_center.permutation


def test_normalize_each_reaction_role_without_confusing_dative_and_reaction_arrows(chem):
    board = Canvas()
    reaction = board.add_page(width=25, height=12).reaction_from_smiles(
        "O.F[Pt@SP2]1(Cl)NCCN1>O[Mn@OH28](Cl)(C)(N)F>N1CCN->[Pt@SP1]<-1(Cl)Cl",
        at=(12, 6),
    )
    parts = [reaction.reactants[1], reaction.agents[0], reaction.products[0]]
    assert [a.stereo_center.tag for m in parts for a in m.atoms if a.stereo_center] == [
        "@SP3",
        "@OH10",
        "@SP2",
    ]


@pytest.mark.parametrize("damage", ["missing", "duplicate", "invalid", "new-ligand", "no-center"])
def test_changed_ligands_cannot_reuse_an_unrelated_permutation(chem, damage):
    board = Canvas()
    page = board.add_page(width=8, height=8)
    handle = page.molecule_from_smiles("F[Pt@SP1](Cl)(Br)I", at=(4, 4))
    if damage == "new-ligand":
        handle.bond(handle.atoms[1], handle.atom("I", at=(1, 1)))
    else:
        t = ET.fromstring(board.to_cdxml())
        rows = t.findall('.//b/annotation[@Keyword="cdxml-om.stereo-order"]')
        if damage == "duplicate":
            rows[0].set("Content", rows[1].get("Content"))
        elif damage == "missing":
            t.find(".//b").remove(rows[0])
        elif damage == "no-center":
            center = t.findall(".//n")[1]
            center.remove(center.find('annotation[@Keyword="cdxml-om.stereo-center"]'))
        else:
            rows[0].set("Content", "not-a-number")
        (handle,) = Canvas.from_string(ET.tostring(t, encoding="unicode")).pages[0].find(Molecule)
    with pytest.raises(ValueError, match="ligand order"):
        handle.to_rdkit()


@pytest.mark.parametrize("kind", ["TB", "OH"])
@pytest.mark.parametrize("action", ["delete", "invert"])
def test_metal_annotation_must_match_the_drawing_after_external_edits(chem, kind, action):
    board = Canvas()
    board.add_page(width=12, height=8).molecule_from_smiles(COVALENT[kind].format(1), at=(6, 4))
    tree = ET.fromstring(board.to_cdxml())
    edge = tree.find('.//b[@Display="WedgeBegin"]')
    if action == "delete":
        del edge.attrib["Display"]
    else:
        edge.set("Display", "WedgedHashBegin")
    (copy,) = Canvas.from_string(ET.tostring(tree, encoding="unicode")).pages[0].find(Molecule)
    with pytest.raises(ValueError, match="wedge"):
        copy.to_rdkit()


@pytest.mark.parametrize(("kind", "invalid"), [("SP", 4), ("TB", 21), ("OH", 31)])
def test_illegal_permutation_is_rejected_before_placement(chem, kind, invalid):
    source = chem.MolFromSmiles(COVALENT[kind].format(1))
    source.GetAtomWithIdx(1).SetIntProp("_chiralPermutation", invalid)
    board = Canvas()
    page = board.add_page(width=10, height=7)
    before = board.to_cdxml()
    with pytest.raises(ValueError, match="permutation"):
        page.molecule_from_rdkit(source, at=(5, 4))
    assert board.to_cdxml() == before
