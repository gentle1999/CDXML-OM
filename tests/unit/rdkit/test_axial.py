"""Axial drawings retain explicit sense even when SMILES writers omit it."""

from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from cdxml_om.canvas import BondStyle, Canvas, Molecule, StereoClass
from cdxml_om.canvas.importers import depict
from cdxml_om.canvas.importers.formats import molecule_from_smiles

BIARYLS = (
    "Cc1cccc(Cl)c1-c1c(C)cccc1Cl",
    "Cc1ccccc1-c1ccccc1Cl",
    "Clc1cccc(F)c1-c1c(Br)cccc1I",
    "Cc1ccccc1-c1ccccc1C",
    "Fc1cccc(Cl)c1-c1ncccc1C",
)


@pytest.fixture(scope="module")
def chem():
    return pytest.importorskip("rdkit.Chem")


def _axes(mol):
    return [b for b in mol.GetBonds() if "ATROP" in str(b.GetStereo())]


def _biaryl(chem, smiles, sense):
    source = chem.MolFromSmiles(smiles)
    (axis,) = [
        b
        for b in source.GetBonds()
        if not b.IsInRing() and b.GetBeginAtom().GetIsAromatic() and b.GetEndAtom().GetIsAromatic()
    ]
    axis.SetStereo(getattr(chem.BondStereo, "STEREOATROP" + sense))
    return source


@pytest.mark.parametrize("smiles", BIARYLS)
@pytest.mark.parametrize("sense", ["CW", "CCW"])
@pytest.mark.parametrize("source_format", ["mol", "v2000", "v3000"])
def test_atropisomer_direction_is_on_a_flanking_bond(chem, smiles, sense, source_format):
    source = _biaryl(chem, smiles, sense)
    before = source.ToBinary(chem.PropertyPickleOptions.AllProps)
    board = Canvas(unit="pt")
    page = board.add_page(width=480, height=240)
    if source_format == "mol":
        handle = page.molecule_from_rdkit(source, at=(240, 120))
    else:
        block = chem.MolToMolBlock(source, forceV3000=source_format == "v3000")
        handle = page.molecule_from_molblock(block, at=(240, 120))
    assert source.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    (axis,) = [b for b in handle.bonds if b.atropisomer]
    assert axis.style is BondStyle.SOLID and axis.order == 1
    with pytest.raises(ValueError, match="plain SMILES"):
        handle.to_smiles()
    assert any(
        b.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE)
        for b in handle.bonds
        if b.start in (axis.start, axis.end)
    )
    handle.rotate(47)
    xml = board.to_cdxml()
    assert 'BS="M"' not in xml and 'BS="P"' not in xml
    (copy,) = Canvas.from_string(xml).pages[0].find(Molecule)
    expected = _axes(source)[0].GetStereo()
    for item in (handle, copy):
        (restored,) = _axes(item.to_rdkit())
        assert restored.GetStereo() == expected
    # Prove that the wedge also works without any private annotations.
    tree = ET.fromstring(xml)
    for owner in tree.iter():
        for row in owner.findall("annotation"):
            owner.remove(row)
    (raw,) = chem.MolsFromCDXML(ET.tostring(tree, encoding="unicode"), removeHs=False)
    (read_axis,) = _axes(raw)
    assert read_axis.GetStereo() == expected


@pytest.mark.parametrize("sense", ["CW", "CCW"])
def test_readback_preserves_physical_sense_when_atom_order_changes(chem, sense):
    source = _biaryl(chem, BIARYLS[0], sense)
    chem.AssignCIPLabels(source)
    (axis,) = _axes(source)
    assert axis.GetProp("_CIPCode") in ("M", "P")
    board = Canvas()
    board.add_page(width=12, height=6).molecule_from_rdkit(source, at=(6, 3))
    tree = ET.fromstring(board.to_cdxml())
    fragment = tree.find(".//fragment")
    nodes = list(fragment.findall("n"))
    nodes[1], nodes[5] = nodes[5], nodes[1]
    for node in nodes:
        fragment.remove(node)
    for node in reversed(nodes):
        fragment.insert(0, node)
    (handle,) = Canvas.from_string(ET.tostring(tree, encoding="unicode")).pages[0].find(Molecule)
    (restored,) = _axes(handle.to_rdkit())
    assert restored.GetStereo() != axis.GetStereo()
    assert restored.GetProp("_CIPCode") == axis.GetProp("_CIPCode")


@pytest.mark.parametrize("sense", ["CW", "CCW"])
@pytest.mark.parametrize("v3000", [False, True])
def test_mirrored_mdl_atropisomer_uses_graph_sense_not_stale_direction(chem, sense, v3000):
    source = _biaryl(chem, BIARYLS[0], sense)
    block = chem.MolToMolBlock(source, forceV3000=v3000)
    saved = chem.MolFromMolBlock(block, removeHs=False)
    conf = saved.GetConformer()
    for i in range(saved.GetNumAtoms()):
        x, y, z = conf.GetAtomPosition(i)
        conf.SetAtomPosition(i, (-x, y, z))
    board = Canvas()
    drawing = board.add_page(width=12, height=8).molecule_from_rdkit(saved, at=(6, 4))
    expected = _axes(source)[0].GetStereo()
    assert _axes(drawing.to_rdkit())[0].GetStereo() == expected
    assert _axes(chem.MolsFromCDXML(board.to_cdxml())[0])[0].GetStereo() == expected


@pytest.mark.parametrize("sense", ["CW", "CCW"])
def test_deliberately_inverted_atropisomer_wedge_is_rejected(chem, sense):
    source = _biaryl(chem, BIARYLS[0], sense)
    pytest.importorskip("rdkit.Chem.rdDepictor").Compute2DCoords(source)
    chem.Kekulize(source, clearAromaticFlags=True)
    chem.WedgeMolBonds(source, source.GetConformer())
    (wedge,) = [b for b in source.GetBonds() if b.GetBondDir() != chem.BondDir.NONE]
    before = wedge.GetBondDir()
    wedge.SetBondDir(
        chem.BondDir.BEGINDASH if before == chem.BondDir.BEGINWEDGE else chem.BondDir.BEGINWEDGE
    )
    with pytest.raises(ValueError, match="disagree"):
        depict(source)


@pytest.mark.parametrize("sense", ["CW", "CCW"])
@pytest.mark.parametrize(
    ("smiles", "index"),
    [
        ("F/C=C(/Cl)C(/Br)=C/I", 3),
        (r"F/C=C(\Cl)C(/Br)=C/I", 3),
        (r"F/C=C(/Cl)C(/Br)=C\I", 3),
        (r"F/C=C(\Cl)C(/Br)=C\I", 3),
        ("FC(Cl)=C(Br)C(I)=C(N)O", 4),
        ("C=C(C)C(C)=C", 2),
        ("CC(=O)N(C)C(=O)Cl", 2),
        ("Cc1cccc(Cl)c1-N(C)C(=O)F", 7),
        ("C[C@H](O)CC(=O)N(C)C(C)=O", 5),
        ("C[C@H](Cl)c1cccc(Cl)c1-c1c(C)cccc1Cl", 9),
    ],
)
def test_restricted_axis_preserves_independent_alkenes_and_tetrahedra(chem, sense, smiles, index):
    source = chem.MolFromSmiles(smiles)
    tag = getattr(chem.BondStereo, "STEREOATROP" + sense)
    source.GetBondWithIdx(index).SetStereo(tag)
    board = Canvas()
    handle = board.add_page(width=16, height=9).molecule_from_rdkit(source, at=(8, 4))
    xml = board.to_cdxml()
    (copy,) = Canvas.from_string(xml).pages[0].find(Molecule)
    (raw,) = chem.MolsFromCDXML(xml, removeHs=False)
    for restored in handle.to_rdkit(), copy.to_rdkit(), raw:
        (axis,) = _axes(restored)
        assert axis.GetIdx() == index and axis.GetStereo() == tag
        assert chem.MolToSmiles(restored) == chem.MolToSmiles(source)


@pytest.mark.parametrize(("smiles", "index"), [("CCCC", 1), ("c1ccccc1-c1ccccc1", 5)])
def test_invalid_atropisomer_input_cannot_disappear_silently(chem, smiles, index):
    mol = chem.MolFromSmiles(smiles)
    mol.GetBondWithIdx(index).SetStereo(chem.BondStereo.STEREOATROPCW)
    with pytest.raises(ValueError, match="invalid atropisomeric axis"):
        depict(mol)


@pytest.mark.parametrize("sense", ["CW", "CCW"])
def test_existing_aromatic_wedge_transfers_to_a_single_bond(chem, sense):
    source = _biaryl(chem, BIARYLS[0], sense)
    pytest.importorskip("rdkit.Chem.rdDepictor").Compute2DCoords(source)
    chem.WedgeMolBonds(source, source.GetConformer())
    before = source.ToBinary(chem.PropertyPickleOptions.AllProps)
    drawing = depict(source)
    assert source.ToBinary(chem.PropertyPickleOptions.AllProps) == before
    (marked,) = [b for b in drawing.bonds if b.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE)]
    assert marked.order == 1


@pytest.mark.parametrize(("tag", "number"), [("@AL1", 1), ("@AL2", 2), ("@", 1), ("@@", 2)])
@pytest.mark.parametrize(
    "pattern",
    [
        "FC=[C{}]=CBr",
        "FC(Cl)=[C{}]=CBr",
        "FC=[C{}]=C(Br)I",
        "FC(Cl)=[C{}]=C(Br)I",
        "CC=C=[C{}]=C=CBr",
    ],
)
def test_allene_is_one_axis_with_an_explicit_central_carbon(chem, tag, number, pattern):
    board = Canvas()
    page = board.add_page(width=12, height=7)
    handle = page.molecule_from_smiles(pattern.format(tag), at=(6, 3))
    (center,) = [a for a in handle.atoms if a.stereo_center]
    assert center.stereo_center.geometry is StereoClass.ALLENE
    assert center.stereo_center.permutation == number
    assert [b.style for b in handle.bonds if b.order == 2] == [BondStyle.SOLID] * pattern.count("=")
    assert sum(b.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE) for b in handle.bonds) == 1
    doc = ET.fromstring(board.to_cdxml())
    carbons = [t for t in doc.findall(".//n/t/s") if t.text == "C"]
    assert len(carbons) == pattern.count("=") - 1
    assert not doc.findall('.//annotation[@Keyword="cdxml-om.stereo-center"]')
    (node,) = doc.findall('.//n[@Geometry="Tetrahedral"]')
    ordering = node.get("BondOrdering").split()
    assert len(ordering) == 4
    assert ordering.count("0") == 2 - pattern.count("(")
    assert set(ordering) - {"0"} == {
        b.get("id") for b in doc.findall(".//b") if b.get("Order") != "2"
    }
    (again,) = Canvas.from_string(board.rebuild().to_cdxml()).pages[0].find(Molecule)
    restored = again.to_rdkit()
    atom = restored.GetAtomWithIdx(handle.atoms.index(center))
    assert atom.GetChiralTag() == chem.ChiralType.CHI_ALLENE
    assert atom.GetIntProp("_chiralPermutation") == number
    assert depict(restored).atoms[handle.atoms.index(center)].stereo_center == center.stereo_center
    assert f"@AL{number}" in again.to_smiles(canonical=False)


@pytest.mark.parametrize("number", [1, 2])
@pytest.mark.parametrize(
    "smiles", ["IC=[C@AL{}]=C(F)Br", "IC(Br)=[C@AL{}]=CCl", "ClC(F)=[C@AL{}]=C(I)Br"]
)
def test_canonical_allene_keeps_handedness_when_terminal_atoms_change_places(chem, number, smiles):
    def signature(text):
        board = Canvas()
        handle = board.add_page(width=10, height=8).molecule_from_smiles(text, at=(5, 4))
        xml = ET.fromstring(board.to_cdxml())
        atoms = {a.get("id"): int(a.get("Element", 6)) for a in xml.findall(".//n")}
        ligands = {
            b.get("id"): max(atoms[b.get("B")], atoms[b.get("E")])
            for b in xml.findall(".//b")
            if b.get("Order") != "2"
        }
        order = xml.find(".//n[@BondOrdering]").get("BondOrdering").split()
        values = [ligands.get(key, 1) for key in order]
        inversions = sum(a > b for i, a in enumerate(values) for b in values[i + 1 :])
        return handle.to_smiles(), sorted(values), inversions % 2

    emitted, groups, parity = signature(smiles.format(number))
    assert "@AL" in emitted
    assert signature(emitted) == (emitted, groups, parity)


@pytest.mark.parametrize("sense", ["CW", "CCW", "@AL1", "@AL2"])
def test_changed_or_missing_flank_cannot_silently_reverse_the_axis(chem, sense):
    board = Canvas()
    page = board.add_page(width=12, height=9)
    if sense.startswith("@"):
        page.molecule_from_smiles(f"FC=[C{sense}]=CBr", at=(6, 4))
    else:
        page.molecule_from_rdkit(_biaryl(chem, BIARYLS[0], sense), at=(6, 4))
    tree = ET.fromstring(board.to_cdxml())
    edge = tree.find(".//b[@Display]")
    direction = edge.get("Display")
    for change in ("WedgedHashBegin" if direction == "WedgeBegin" else "WedgeBegin", "Solid"):
        edge.set("Display", change)
        (handle,) = (
            Canvas.from_string(ET.tostring(tree, encoding="unicode")).pages[0].find(Molecule)
        )
        with pytest.raises(ValueError, match="wedge"):
            handle.to_rdkit()


def test_cleaned_allene_from_external_rdkit_still_has_a_permutation(chem):
    mol = chem.MolFromSmiles("FC=[C@AL2]=CCl")
    assert depict(mol).atoms[2].stereo_center.tag == "@AL2"
    assert not depict(chem.MolFromSmiles("FC=C=CCl")).atoms[2].stereo_center


def test_already_lost_allene_information_cannot_create_a_new_chirality(chem):
    source = chem.MolFromMolBlock(chem.MolToMolBlock(chem.MolFromSmiles("FC=C=CCl")))
    drawing = depict(source)
    assert all(a.stereo_center is None for a in drawing.atoms)
    assert all(b.style is BondStyle.SOLID for b in drawing.bonds)


@pytest.mark.parametrize("tag", ["@AL1", "@SP2", "@TB5", "@OH14"])
def test_disabled_rdkit_perception_does_not_silently_erase_smiles_tags(chem, tag):
    old = chem.GetAllowNontetrahedralChirality()
    try:
        chem.SetAllowNontetrahedralChirality(False)
        with pytest.raises(ValueError, match="disabled"):
            molecule_from_smiles("FC=[C@AL1]=CCl" if tag == "@AL1" else f"F[Pt{tag}](Cl)(Br)I")
        assert not chem.GetAllowNontetrahedralChirality()
    finally:
        chem.SetAllowNontetrahedralChirality(old)
