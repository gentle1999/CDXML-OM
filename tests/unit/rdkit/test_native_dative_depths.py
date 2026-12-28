"""Spatial coordinates preserve metal handedness without changing donor arrows."""

from __future__ import annotations

from itertools import combinations
from math import hypot
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.paths import FIXTURES
from tests.unit.rdkit.coordination_cases import DATIVE_GRAPHS, DATIVE_SHEETS, TAGS

from cdxml_om.canvas import BondKind, BondStyle, Canvas, Molecule

_SPATIAL = FIXTURES / "rdkit" / "dative-coordination.zip"
_SQUARES = [
    f"N->[Pt@SP{i}{h}+2]{other}<-[Cl-]"
    for h in ("", "H")
    for other in ("", "(<-O)")
    for i in (1, 2, 3)
]
_SQUARE_ORDERS = (1, 1, 2, 2, 3, 1, 3, 1, 2, 2, 3, 1)


def _sheet(name):
    with ZipFile(_SPATIAL) as archive:
        data = archive.read(name)
    assert b"ChemDraw 25.5.0.5789" in data
    assert b"cdxml-om" not in data.lower() and b"<annotation" not in data
    return ET.fromstring(data)


def _drawings(sheet):
    return Canvas.from_string(ET.tostring(sheet)).pages[0].find(Molecule)


def _draw_squares(expanded):
    pytest.importorskip("rdkit.Chem")
    board = Canvas(unit="pt")
    page = board.add_page(width=590, height=750)
    for k, smiles in enumerate(_SQUARES):
        m = page.molecule_from_smiles(
            smiles,
            at=(95 + k % 3 * 193, 94 + k // 3 * 184),
            bond_length=26,
            explicit_metal_hydrogens=expanded,
        )
        m.rotate(37 * (k + 1))
    root = ET.fromstring(board.to_cdxml())
    for n in root.iter():
        for ann in n.findall("annotation"):
            n.remove(ann)
        for attr in ("Geometry", "AtomID", "BondOrdering", "AS"):
            n.attrib.pop(attr, None)
    return root


@pytest.mark.parametrize("saved", (False, True))
@pytest.mark.parametrize("expanded", (False, True))
def test_inclined_squares_without_covalent_wedges(saved, expanded):
    name = "Assay-Dative-SP-2.cdxml" if expanded else "Assay-Dative-SP-1.cdxml"
    doc = _sheet(name) if saved else _draw_squares(expanded)
    matches = _drawings(doc)
    for i, (m, order) in enumerate(zip(matches, _SQUARE_ORDERS, strict=True), 1):
        metal = m.atoms[1]
        assert not metal.spec.stereo_center
        for b in m.bonds:
            if b.order is BondKind.DATIVE:
                assert b.end is metal and b.style is BondStyle.SOLID
            else:
                assert expanded and b.order == 1 and b.end.symbol == "H"
        tags = {c.tag for c in metal.coordination_candidates}
        if i == 3 or (i == 9 and not expanded):
            # Two collinear donors alone do not specify the metal geometry.
            assert tags == {"@SP2", "@TB7", "@OH25"}
        elif not expanded and i in (7, 8):
            assert tags == {"@SP1", "@SP3"}  # the remaining H and vacancy may swap
        else:
            assert tags == {f"@SP{order}"}
        assert (metal.stereo_center is not None) == (len(tags) == 1)
    assert sum(m.atoms[1].stereo_center is not None for m in matches) == (11 if expanded else 8)


def test_native_tilted_square_depths_describe_right_angles_or_opposite_ligands():
    sheet = _sheet("Assay-Dative-SP-1.cdxml")
    for f in sheet.findall(".//fragment"):
        nodes = f.findall("n")
        x, y = map(float, nodes[1].get("p").split())
        rays = []
        for n in nodes[:1] + nodes[2:]:
            u, v, z = map(float, n.get("xyz").split())
            length = hypot(u - x, v - y, z)
            rays.append(((u - x) / length, (v - y) / length, z / length))
        for first, second in combinations(rays, 2):
            dot = sum(i * j for i, j in zip(first, second, strict=True))
            assert min(abs(dot), abs(dot + 1)) < 0.001


@pytest.mark.parametrize("change", ["flat", "partial", "opposed", "reversed"])
def test_a_tetrahedral_angle_alone_does_not_establish_a_square(change):
    root = _sheet("Assay-Dative-SP-1.cdxml")
    fragment = root.find(".//fragment")
    nodes = fragment.findall("n[@xyz]")
    if change == "flat":
        for n in nodes:
            del n.attrib["xyz"]
    elif change == "partial":
        del nodes[0].attrib["xyz"]
    elif change == "opposed":
        x, y, z = nodes[0].get("xyz").split()
        nodes[0].set("xyz", f"{x} {y} {-float(z)}")
    else:
        bond = fragment.find("b")
        bond.attrib["B"], bond.attrib["E"] = bond.get("E"), bond.get("B")
    assert not _drawings(root)[0].atoms[1].coordination_candidates


def test_inclined_plane_scales_even_when_the_hydrogen_position_is_unknown():
    root = _sheet("Assay-Dative-SP-1.cdxml")
    board = Canvas.from_string(ET.tostring(root))
    originals = list(root.iter("fragment"))
    molecules = board.pages[0].find(Molecule)
    for i in (0, 6):
        m = molecules[i]
        m.scale(2.5)
        for xml in (board.to_cdxml(), board.rebuild().to_cdxml()):
            f = list(ET.fromstring(xml).iter("fragment"))[i]
            assert _depths(f) == pytest.approx([z * 2.5 for z in _depths(originals[i])])
            metal = _drawings(ET.fromstring(xml))[i].atoms[1]
            assert metal.coordination_candidates == m.atoms[1].coordination_candidates


def test_shared_donor_does_not_bind_its_depth_to_one_of_two_metals():
    root = _sheet("Assay-Dative-SP-1.cdxml")
    fragment = root.find(".//fragment")
    donor = fragment.find("n")
    ET.SubElement(fragment, "n", id="9001", Element="78", p="142 70")
    ET.SubElement(fragment, "b", id="9002", B=donor.get("id"), E="9001", Order="dative")
    board = Canvas.from_string(ET.tostring(root))
    m = board.pages[0].find(Molecule)[0]
    m.scale(2)
    assert _depths(ET.fromstring(board.to_cdxml()).find(".//fragment")) == _depths(fragment)


def _perceive(chem, fragment, graph, index):
    # Start from a plain graph. RemoveStereochemistry can leave a previous
    # _chiralPermutation on the atom, so never pass in the tagged source.
    mol = chem.MolFromSmiles(graph)
    atom = mol.GetAtomWithIdx(index)
    assert not atom.HasProp("_chiralPermutation")
    assert atom.GetChiralTag() == chem.ChiralType.CHI_UNSPECIFIED
    conf = chem.Conformer(mol.GetNumAtoms())
    conf.Set3D(True)
    for j, node in enumerate(fragment.findall("n")):
        x, y, z = map(float, node.get("xyz", node.get("p") + " 0").split())
        assert (x, y) == pytest.approx(tuple(map(float, node.get("p").split())), abs=1e-9)
        conf.SetAtomPosition(j, (x / 26, -y / 26, z / 26))
    mol.AddConformer(conf)
    chem.AssignStereochemistryFrom3D(mol, replaceExistingTags=True)
    return str(atom.GetChiralTag()), atom.GetIntProp("_chiralPermutation")


@pytest.mark.parametrize("name", DATIVE_SHEETS)
def test_all_fifty_rotated_polyhedra_and_their_mirrors_agree_with_rdkit_3d(name):
    chem = pytest.importorskip("rdkit.Chem")
    kind, indices = DATIVE_SHEETS[name]
    sheet = _sheet(name)
    for reflected in (False, True):
        if reflected:
            for node in sheet.findall(".//n[@xyz]"):
                x, y, z = node.get("xyz").split()
                node.set("xyz", f"{x} {y} {-float(z)}")
        for n, fragment, m in zip(indices, sheet.iter("fragment"), _drawings(sheet), strict=True):
            metal = m.atoms[1]
            assert not metal.spec.stereo_center
            assert all(b.order is BondKind.DATIVE and b.end is metal for b in m.bonds)
            assert all(b.style is BondStyle.SOLID for b in m.bonds)
            tag, value = _perceive(chem, fragment, DATIVE_GRAPHS[kind], 1)
            assert tag == TAGS[kind] and (value != n) == reflected
            assert metal.stereo_center.tag == f"@{kind}{value}"


@pytest.mark.parametrize(
    ("sheet", "ordinal", "index", "graph", "kind", "value"),
    [
        (32, 8, 1, "N->[Cu+2](<-O)(<-O)(<-O)<-O", "TB", 11),
        (32, 9, 1, "N->[Co+3](<-N)(<-N)(<-N)(<-N)<-N", "OH", 1),
        (33, 1, 0, "[Cu+2](<-N)(<-O)(<-[Cl-])(<-[Br-])<-[I-]", "TB", 2),
        (33, 2, 0, "[Co+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N", "OH", 23),
    ],
)
def test_native_xyz_alone_recovers_the_four_original_all_dative_centres(
    sheet, ordinal, index, graph, kind, value
):
    chem = pytest.importorskip("rdkit.Chem")
    with ZipFile(FIXTURES / "rdkit" / "coordination-views.zip") as archive:
        root = ET.fromstring(archive.read(f"expanded/after/Coord-check-{sheet}.cdxml"))
    fragment = list(root.iter("fragment"))[ordinal - 1]
    assert _perceive(chem, fragment, graph, index) == (TAGS[kind], value)
    for node in fragment.findall("n"):
        node.attrib.pop("xyz", None)
    atom = _drawings(root)[ordinal - 1].atoms[index]
    assert atom.stereo_center is None
    assert len(atom.coordination_candidates) == 2


@pytest.mark.parametrize("kind", ["TB", "OH"])
@pytest.mark.parametrize("change", ["remove", "flat", "partial", "opposed", "distort", "offset"])
def test_incomplete_or_inconsistent_xyz_never_selects_a_face(kind, change):
    root = _sheet(f"Assay-Dative-{kind}-1.cdxml")
    fragment = root.find(".//fragment")
    nodes = fragment.findall("n[@xyz]")
    if change in ("remove", "flat"):
        for node in nodes:
            if change == "remove":
                del node.attrib["xyz"]
            else:
                node.set("xyz", node.get("p") + " 0")
    else:
        node = nodes[0]
        x, y, z = map(float, node.get("xyz").split())
        if change == "partial":
            del node.attrib["xyz"]
        elif change == "opposed":
            node.set("xyz", f"{x} {y} {-z}")
        elif change == "distort":
            node.set("xyz", f"{x} {y} {z * 0.5}")
        else:
            node.set("xyz", f"{x + 3} {y} {z}")
    metal = _drawings(root)[0].atoms[1]
    assert metal.stereo_center is None
    assert {c.tag for c in metal.coordination_candidates} == {f"@{kind}1", f"@{kind}2"}


def _depths(fragment):
    return [float(node.get("xyz", "0 0 0").split()[2]) for node in fragment.findall("n")]


@pytest.mark.parametrize("kind", ["TB", "OH"])
@pytest.mark.parametrize("origin", ["created", "marked", "native"])
def test_xyz_depth_tracks_group_scale_and_rollback_in_both_projection_paths(kind, origin):
    chem = pytest.importorskip("rdkit.Chem")
    board = Canvas(unit="pt")
    group = board.add_page(width=600, height=750).group(at=(300, 375))
    text = DATIVE_GRAPHS[kind].replace("+", f"@{kind}2+")
    group.molecule_from_smiles(text, bond_length=26)
    if origin != "created":
        root = ET.fromstring(board.to_cdxml())
        if origin == "native":
            for parent in root.iter():
                for annotation in parent.findall("annotation"):
                    parent.remove(annotation)
                parent.attrib.pop("Geometry", None)
        board = Canvas.from_string(ET.tostring(root))
    (molecule,) = board.pages[0].find(Molecule)
    parent = molecule.parent
    snapshot = board.to_cdxml()
    initial = _depths(ET.fromstring(snapshot).find(".//fragment"))
    tx = board.begin()
    try:
        for factor, scale in [(0.2, 0.2), (20, 4), (0.25, 1)]:
            parent.scale(factor)
            molecule.rotate(-31)
            molecule.translate(0.03, 0.01)
            for xml in (board.to_cdxml(), board.rebuild().to_cdxml()):
                fragment = ET.fromstring(xml).find(".//fragment")
                assert _depths(fragment) == pytest.approx([v * scale for v in initial])
                assert _perceive(chem, fragment, DATIVE_GRAPHS[kind], 1) == (TAGS[kind], 2)
    finally:
        tx.rollback()
    assert snapshot == board.to_cdxml()


def test_unrelated_imported_depth_stays_absolute_on_molecular_scale():
    board = Canvas.from_string(
        '<CDXML><page BoundingBox="0 0 160 160"><fragment>'
        '<n id="1" Element="8" p="50 70" xyz="50 70 9"/>'
        '<n id="2" Element="6" p="80 70"/><b B="1" E="2"/>'
        "</fragment></page></CDXML>"
    )
    (m,) = board.pages[0].find(Molecule)
    m.scale(3)
    for xml in (board.to_cdxml(), board.rebuild().to_cdxml()):
        assert _depths(ET.fromstring(xml).find(".//fragment")) == [9, 0]
