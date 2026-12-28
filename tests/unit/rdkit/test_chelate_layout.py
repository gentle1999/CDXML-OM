"""Octahedral views preserve trans pairs and keep cis chelates together."""

from __future__ import annotations

from collections import Counter
from itertools import combinations, permutations
from math import atan2, dist
from statistics import median
from zipfile import ZipFile

import pytest
from tests.unit.rdkit.coordination_cases import PERSPECTIVE

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import BondKind, Canvas, Molecule, StyleSheet
from cdxml_om.canvas.importers.formats import molecule_from_smiles

_BIS = "[Co@OH{}+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N"
# SMILES ring closures change the order in which incident bonds reach RDKit.
# Reference values independently checked against all 720 spatial placements below.
_LOCAL = (
    23,
    20,
    17,
    29,
    25,
    6,
    19,
    8,
    1,
    10,
    2,
    14,
    4,
    26,
    30,
    7,
    24,
    18,
    16,
    11,
    5,
    15,
    9,
    3,
    21,
    12,
    27,
    28,
    13,
    22,
)
_TRANS_FIRST = frozenset((19, 20, 21, 22, 23, 24))
_TRANS_SECOND = frozenset((1, 2, 3, 16, 21, 22))
_BOTH_CIS = tuple(n for n in range(1, 31) if n not in _TRANS_FIRST | _TRANS_SECOND)
_TRIS_CIS = (1, 2, 5, 8, 9, 10, 11, 15, 20, 21, 22, 23, 25, 27, 28, 30)
_TRIS_LOCAL = (15, 5, 2, 28, 22, 27, 21, 1, 25, 11, 9, 30, 20, 10, 8, 23)
# Atom counts give the indices of the two donor atoms in each consecutive ligand.
_LIGANDS = {
    "tris": ("NCCN", 4, 3),
    "long": ("NCCCN", 5, 3),
    "ox": ("[O-]C(=O)C(=O)[O-]", 6, 3),
    "bipy": ("n4ccccc4-c4ccccn4", 12, 3),
    "doub": ("NCCCN", 5, 2),
    "rings": ("n4ccccc4-c4ccccn4", 12, 2),
}


def test_both_chelate_relations_against_all_720_rdkit_octahedra():
    chem = pytest.importorskip("rdkit.Chem")
    plain = chem.MolFromSmiles(_BIS.format(1).replace("@OH1", ""))
    ligands = [b.GetOtherAtomIdx(0) for b in plain.GetAtomWithIdx(0).GetBonds()]
    assert not plain.GetAtomWithIdx(0).HasProp("_chiralPermutation")
    axes = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    counts = Counter()
    for order in permutations(axes):
        mol = chem.Mol(plain)
        conf = chem.Conformer(mol.GetNumAtoms())
        conf.Set3D(True)
        conf.SetAtomPosition(0, (0, 0, 0))
        for j in (2, 3, 6, 7):
            conf.SetAtomPosition(j, (j, 2, 1))
        coordinates = dict(zip(ligands, order, strict=True))
        for index, p in coordinates.items():
            conf.SetAtomPosition(index, p)
        mol.AddConformer(conf)
        chem.AssignStereochemistryFrom3D(mol, replaceExistingTags=True)
        metal = mol.GetAtomWithIdx(0)
        assert metal.GetChiralTag() == chem.ChiralType.CHI_OCTAHEDRAL
        n = _LOCAL.index(metal.GetIntProp("_chiralPermutation")) + 1
        counts[n] += 1
        assert (dist(coordinates[1], coordinates[4]) == 2) == (n in _TRANS_FIRST)
        assert (dist(coordinates[5], coordinates[8]) == 2) == (n in _TRANS_SECOND)
    assert counts == {n: 24 for n in range(1, 31)}


def _crosses(a, b, c, d):
    # Independent of the rendering engine's overpass and clipping logic.
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _assert_layout(m, local, width, trans, size):
    metal = m.atoms[0]
    assert [c.tag for c in metal.coordination_candidates] == [f"@OH{local}"]
    assert all(e.order is BondKind.DATIVE and e.end is metal for e in m.incident(metal))
    points = [a.position for a in m.atoms]
    x, y = points[0]
    ring = sorted(
        (m.atoms.index(b.start) for b in m.incident(metal)),
        key=lambda i: atan2(points[i][1] - y, points[i][0] - x),
    )
    assert len(ring) == 6
    for i, opposed in enumerate(trans):
        step = abs(ring.index(i * width + 1) - ring.index((i + 1) * width))
        assert min(step, 6 - step) == (3 if opposed else 1)
    edges = [(e.start.position, e.end.position) for e in m.bonds]
    crossings = [(a, b) for a, b in combinations(edges, 2) if _crosses(*a, *b)]
    # Two opposite pairs alternate in the cyclic order. Their paths must meet.
    assert len(crossings) == int(sum(trans) == 2)
    if size == 26:
        assert all(metal.position not in (*a, *b) for a, b in crossings)
    lengths = [dist(a, b) for a, b in edges]
    assert median(lengths) == pytest.approx(size, abs=0.02)
    assert min(lengths) > 0.59 * size
    if not any(trans):
        assert min(dist(a, b) for a, b in combinations(points, 2)) > 0.59 * size


def _reopen(data):
    assert b"ChemDraw 25.5.0.5789" in data
    assert b"xyz=" not in data and b"<annotation" not in data and b"cdxml-om" not in data.lower()
    board = Canvas.from_string(data, unit="pt")
    CDXMLDocument.from_string(data).to_svg(frame="content", strict=True)
    return board.pages[0].find(Molecule)


@pytest.mark.parametrize("size", [14.4, 26])
@pytest.mark.parametrize("batch", range(5))
def test_bis_chelate_cis_and_trans_after_chemdraw_save(size, batch):
    with ZipFile(PERSPECTIVE) as archive:
        data = archive.read(f"Assay-Dative-chelates-{size}-{batch + 1}.cdxml")
    for n, m in zip(range(6 * batch + 1, 6 * batch + 7), _reopen(data), strict=True):
        _assert_layout(m, _LOCAL[n - 1], 4, (n in _TRANS_FIRST, n in _TRANS_SECOND), size)


@pytest.mark.parametrize("name", _LIGANDS)
def test_extended_chelate_families_after_save(name):
    _, width, count = _LIGANDS[name]
    assignments = (
        zip(_TRIS_CIS, _TRIS_LOCAL, strict=True)
        if count == 3
        else ((n, _LOCAL[n - 1]) for n in _BOTH_CIS)
    )
    with ZipFile(PERSPECTIVE) as archive:
        for n, local in assignments:
            (m,) = _reopen(archive.read(f"chelates/{name}{n}.cdxml"))
            _assert_layout(m, local, width, (False,) * count, 26)


@pytest.mark.parametrize("number", range(1, 31))
def test_generated_chelate_layout_respects_the_two_donor_pairs(number):
    pytest.importorskip("rdkit.Chem")
    board = Canvas(unit="pt", stylesheet=StyleSheet(bond_length=26))
    m = board.add_page(width=590, height=750).molecule_from_smiles(
        _BIS.format(number), at=(240, 230)
    )
    _assert_layout(m, _LOCAL[number - 1], 4, (number in _TRANS_FIRST, number in _TRANS_SECOND), 26)


@pytest.mark.parametrize("name", _LIGANDS)
def test_generated_multiring_ligands_stay_outside_the_first_shell(name):
    chem = pytest.importorskip("rdkit.Chem")
    ligand, width, count = _LIGANDS[name]
    number = 1 if count == 3 else 4
    template = f"[Co@OH{number}+3]" + "123"[:count]
    template += "".join(f"(<-{ligand}->{i + 1})" for i in range(count))
    source = molecule_from_smiles(template + ("(<-N)<-N" if count == 2 else ""))
    board = Canvas(unit="pt")
    m = board.add_page(width=590, height=750).molecule_from_rdkit(source, bond_length=26)
    _assert_layout(m, 15 if count == 3 else 29, width, (False,) * count, 26)
    assert source.GetNumConformers() == 0
    # Temporary closures used for arranging each ligand never enter the graph.
    graph = m.to_rdkit()
    assert (
        graph.GetNumAtoms() == source.GetNumAtoms() and graph.GetNumBonds() == source.GetNumBonds()
    )
    assert chem.MolToSmiles(graph) == chem.MolToSmiles(source)


def _profile(m):
    # Remove translation and scale only. Keep roll and the original atom order.
    origin = complex(*m.atoms[0].world.origin)
    length = median(dist(b.start.world.origin, b.end.world.origin) for b in m.bonds)
    return tuple((complex(*a.world.origin) - origin) / length for a in m.atoms[1:])


def test_stylesheet_units_and_reactions_share_a_view_but_a_conformer_keeps_its_pose():
    chem = pytest.importorskip("rdkit.Chem")
    reactions = pytest.importorskip("rdkit.Chem.rdChemReactions")
    mol = molecule_from_smiles(_BIS.format(1))
    canvas = Canvas(unit="pt", stylesheet=StyleSheet(bond_length=26))
    page = canvas.add_page(width=590, height=750)
    source = page.molecule_from_rdkit(mol, at=(145, 120))
    small = page.molecule_from_rdkit(mol, at=(425, 120), bond_length=14.4)
    # A change in relative radii cannot result from a roll in the plane.
    assert (
        max(abs(abs(a) - abs(b)) for a, b in zip(_profile(source), _profile(small), strict=True))
        > 0.05
    )
    reaction = reactions.ChemicalReaction()
    reaction.AddReactantTemplate(mol)
    reaction.AddProductTemplate(chem.MolFromSmiles("C"))
    scheme = page.reaction_from_rdkit(reaction, at=(240, 420))
    assert _profile(scheme.reactants[0]) == pytest.approx(_profile(source))
    assert mol.GetNumConformers() == 0 and reaction.GetReactantTemplate(0).GetNumConformers() == 0
    restored = Canvas.from_string(canvas.to_cdxml(), unit="cm")
    other = restored.pages[0].molecule_from_smiles(
        _BIS.format(1), at=(4, 21), bond_length=14.4 * 2.54 / 72
    )
    assert _profile(other) == pytest.approx(_profile(small))
    source.rotate(17)
    supplied = source.to_rdkit()
    before = supplied.GetConformer().GetPositions().copy()
    copy = page.molecule_from_rdkit(supplied, at=(145, 265), bond_length=14.4, clean_up=False)
    assert _profile(copy) == pytest.approx(_profile(source))
    fitted = page.molecule_from_rdkit(supplied, at=(425, 265), bond_length=14.4)
    assert _profile(fitted) == pytest.approx(_profile(small))
    assert supplied.GetConformer().GetPositions() == pytest.approx(before)


@pytest.mark.parametrize("substituent", ("[C@H](F)", "[C@@H](F)", "C(/C=C/F)", "C(/C=C\\F)"))
def test_spacing_a_chelate_keeps_ligand_and_metal_stereochemistry(substituent):
    chem = pytest.importorskip("rdkit.Chem")
    smiles = _BIS.format(4).replace("NCCN", f"N{substituent}CN", 1)
    source = chem.MolFromSmiles(smiles)
    # Older RDKit parsers use a different permutation on ring closure. A raw
    # Mol already has a graph-local tag, regardless of its original spelling.
    permutation = source.GetAtomWithIdx(0).GetIntProp("_chiralPermutation")
    expected = chem.MolToSmiles(source)
    board = Canvas(unit="pt")
    molecule = board.add_page(width=590, height=750).molecule_from_rdkit(
        source, at=(200, 230), bond_length=26
    )
    (saved,) = Canvas.from_string(board.to_cdxml()).pages[0].find(Molecule)
    assert source.GetNumConformers() == 0
    for model in [molecule, saved]:
        assert model.atoms[0].stereo_center.permutation == permutation
        assert all(edge.end is model.atoms[0] for edge in model.incident(model.atoms[0]))
        assert chem.MolToSmiles(model.to_rdkit()) == expected
