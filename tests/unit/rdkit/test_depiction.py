"""Exercise the optional input adapter against real RDKit graphs and conformers."""

import math
import statistics
import subprocess
import sys
from dataclasses import FrozenInstanceError
from itertools import pairwise
from xml.etree import ElementTree

import pytest

from cdxml_om.canvas import BondStyle, Canvas
from cdxml_om.canvas.chemistry import AtomConfiguration, BondConfiguration
from cdxml_om.canvas.importers import Depiction, DepictionAtom, DepictionBond, depict
from cdxml_om.canvas.importers.model import normalize


@pytest.fixture(scope="module")
def chem():
    return pytest.importorskip("rdkit.Chem")


def test_importing_the_adapter_does_not_load_or_require_rdkit():
    script = """
import sys
from cdxml_om.canvas.importers import depict
assert 'rdkit' not in sys.modules
sys.modules['rdkit'] = None
try:
    depict(object())
except ImportError as exc:
    assert 'cdxml-om[rdkit]' in str(exc)
else:
    raise AssertionError('missing RDKit must fail when the adapter is called')
"""
    subprocess.run([sys.executable, "-c", script], check=True)


def _snapshot(chem, mol):
    flags = chem.PropertyPickleOptions
    return mol.ToBinary(flags.AllProps | flags.CoordsAsDouble)


def _conformer(chem, mol, points, ident, *, spatial=False):
    conf = chem.Conformer(mol.GetNumAtoms())
    conf.SetId(ident)
    conf.Set3D(spatial)
    for index, xyz in enumerate(points):
        conf.SetAtomPosition(index, xyz)
    mol.AddConformer(conf)


def _positions(drawing):
    return [atom.position for atom in drawing.atoms]


@pytest.mark.parametrize("mutable", [False, True])
def test_depiction_is_frozen_typed_and_indexed_like_the_original_graph(chem, mutable):
    mol = chem.MolFromSmiles("CC(=O)C#N")
    if mutable:
        mol = chem.RWMol(mol)
    mol.SetProp("user", "retained")
    mol.GetAtomWithIdx(0).SetProp("_CIPCode", "invalid cached label")
    before = _snapshot(chem, mol)
    drawing = depict(mol)
    assert _snapshot(chem, mol) == before
    assert mol.GetNumConformers() == 0
    assert isinstance(drawing, Depiction)
    assert type(drawing.atoms) is type(drawing.bonds) is tuple
    assert [a.symbol for a in drawing.atoms] == ["C", "C", "O", "C", "N"]
    assert [a.atomic_number for a in drawing.atoms] == [6, 6, 8, 6, 7]
    assert [a.hydrogens for a in drawing.atoms] == [3, 0, 0, 0, 0]
    assert all(isinstance(a, DepictionAtom) and a.cip is None for a in drawing.atoms)
    assert drawing.bonds == (
        DepictionBond(0, 1, 1, BondStyle.SOLID),
        DepictionBond(1, 2, 2, BondStyle.SOLID),
        DepictionBond(1, 3, 1, BondStyle.SOLID),
        DepictionBond(3, 4, 3, BondStyle.SOLID),
    )
    assert depict(mol) == drawing
    with pytest.raises(FrozenInstanceError):
        drawing.atoms[0].charge = 1
    with pytest.raises(FrozenInstanceError):
        drawing.bonds[0].begin = 4
    with pytest.raises(FrozenInstanceError):
        drawing.atoms = ()


def test_conformer_selection_uses_ids_preserves_orientation_and_flips_the_y_axis(chem):
    mol = chem.MolFromSmiles("CCO")
    _conformer(chem, mol, [(0, 0, z) for z in range(3)], 4, spatial=True)
    _conformer(chem, mol, [(5, 7, 0), (9, 7, 0), (9, 9, 0)], 27)
    _conformer(chem, mol, [(0, 0, 0), (0, 2, 0), (0, 4, 0)], 9)
    before = _snapshot(chem, mol)
    first = depict(mol)
    assert first == depict(mol, conformer=27)
    assert _positions(first) == [(-2 / 3, 1 / 3), (2 / 3, 1 / 3), (2 / 3, -1 / 3)]
    assert _positions(depict(mol, conformer=9)) == [(0, 1), (0, 0), (0, -1)]
    assert _snapshot(chem, mol) == before


@pytest.mark.parametrize(
    "selection, error", [(1, ValueError), (-1, ValueError), (False, TypeError), (0.0, TypeError)]
)
def test_invalid_selection_is_not_interpreted_as_a_default(chem, selection, error):
    with pytest.raises(error, match="conformer"):
        depict(chem.MolFromSmiles("CCO"), conformer=selection)


def test_only_3d_is_redrawn_from_the_graph_and_explicit_3d_is_rejected(chem):
    mol = chem.MolFromSmiles("C[C@H](O)F")
    expected = depict(mol)
    _conformer(chem, mol, [(0, 0, z) for z in range(4)], 19, spatial=True)
    before = _snapshot(chem, mol)
    assert depict(mol) == expected
    with pytest.raises(ValueError, match="3D"):
        depict(mol, conformer=19)
    assert _snapshot(chem, mol) == before


@pytest.mark.parametrize("smiles", ["c1ccccc1", "c1ccncc1", "c1ccc[nH]1", "c1ccc2ccccc2c1"])
def test_kekulization_preserves_original_aromatic_graph_and_hydrogens(chem, smiles):
    mol = chem.MolFromSmiles(smiles)
    before = _snapshot(chem, mol)
    drawing = depict(mol)
    assert _snapshot(chem, mol) == before
    assert all(b.GetIsAromatic() for b in mol.GetBonds())
    assert [a.hydrogens for a in drawing.atoms] == [a.GetTotalNumHs() for a in mol.GetAtoms()]
    orders = [b.order for b in drawing.bonds]
    assert set(orders) == {1, 2}
    assert orders.count(2) == mol.GetNumAtoms() // 2
    if len(orders) == 6:
        assert orders in ([1, 2] * 3, [2, 1] * 3)
    points = _positions(drawing)
    lengths = [math.dist(points[b.begin], points[b.end]) for b in drawing.bonds]
    assert statistics.median(lengths) == pytest.approx(1)
    for axis in zip(*points, strict=True):
        assert min(axis) == pytest.approx(-max(axis))


def test_isotopes_hydrogen_counts_ions_maps_and_radicals_are_separate(chem):
    drawing = depict(chem.MolFromSmiles("[13CH3:42][NH3+].[Cl-].[CH3]"))
    assert [a.symbol for a in drawing.atoms] == ["C", "N", "Cl", "C"]
    assert [a.atom_map for a in drawing.atoms] == [42, 0, 0, 0]
    assert [a.isotope for a in drawing.atoms] == [13, 0, 0, 0]
    assert [a.charge for a in drawing.atoms] == [0, 1, -1, 0]
    assert [a.hydrogens for a in drawing.atoms] == [3, 3, 0, 3]
    assert [a.radical_electrons for a in drawing.atoms] == [0, 0, 0, 1]
    assert len(drawing.bonds) == 1


def test_explicit_hydrogen_vertices_are_never_counted_twice(chem):
    water = depict(chem.AddHs(chem.MolFromSmiles("O")))
    assert [a.symbol for a in water.atoms] == ["O", "H", "H"]
    assert all(a.hydrogens == 0 for a in water.atoms)
    assert {(b.begin, b.end) for b in water.bonds} == {(0, 1), (0, 2)}
    heavy = depict(chem.MolFromSmiles("[2H]O[2H]"))
    assert [a.isotope for a in heavy.atoms] == [2, 0, 2]
    assert heavy.atoms[1].hydrogens == 0


def test_single_atom_is_centred_and_disconnected_ions_do_not_overlap(chem):
    mol = chem.MolFromSmiles("[Na+]")
    _conformer(chem, mol, [(89, -246, 0)], 1)
    assert depict(mol) == Depiction((DepictionAtom("Na", 11, 1, 0, 0, 0, (0, 0)),), ())
    salt = depict(chem.MolFromSmiles("[Na+].[Cl-]"))
    assert not salt.bonds
    assert len(set(_positions(salt))) == 2


def test_tetrahedral_wedging_orients_the_narrow_end_and_preserves_source_indices(chem):
    right = chem.MolFromSmiles("C[C@H](O)F")
    left = chem.MolFromSmiles("C[C@@H](O)F")
    for mol in (right, left):
        assert mol.GetBondWithIdx(0).GetBeginAtomIdx() == 0
    r, s = depict(right), depict(left)
    assert r.atoms[1].cip is AtomConfiguration.R and s.atoms[1].cip is AtomConfiguration.S
    assert {r.bonds[0].style, s.bonds[0].style} == {BondStyle.WEDGE, BondStyle.HASHED_WEDGE}
    for drawing in (r, s):
        assert drawing.bonds[0].begin == 1 and drawing.bonds[0].end == 0
    assert right.GetBondWithIdx(0).GetBeginAtomIdx() == 0
    assert left.GetBondWithIdx(0).GetBeginAtomIdx() == 0


@pytest.mark.parametrize(
    "direction, style",
    [
        ("BEGINWEDGE", BondStyle.WEDGE),
        ("BEGINDASH", BondStyle.HASHED_WEDGE),
        ("UNKNOWN", BondStyle.WAVY),
    ],
)
def test_existing_2d_single_bond_directions_have_explicit_styles(chem, direction, style):
    mol = chem.MolFromSmiles("CO")
    _conformer(chem, mol, [(0, 0, 0), (1, 0, 0)], 20)
    mol.GetBondWithIdx(0).SetBondDir(getattr(chem.BondDir, direction))
    before = _snapshot(chem, mol)
    assert depict(mol).bonds == (DepictionBond(0, 1, 1, style),)
    assert _snapshot(chem, mol) == before


@pytest.mark.parametrize(
    "smiles, code", [("F/C=C/F", "E"), ("F/C=C\\F", "Z"), ("C/C(Cl)=C(/F)Br", "E")]
)
def test_double_bond_stereo_is_distinct_from_tetrahedral_wedges(chem, smiles, code):
    mol = chem.MolFromSmiles(smiles)
    before = _snapshot(chem, mol)
    drawing = depict(mol)
    (double,) = (b for b in drawing.bonds if b.order == 2)
    assert double.cip is BondConfiguration(code)
    assert all(b.style is BondStyle.SOLID for b in drawing.bonds)
    assert _snapshot(chem, mol) == before


def test_inconsistent_existing_double_bond_geometry_is_rejected(chem):
    mol = chem.MolFromSmiles("F/C=C/F")
    _conformer(chem, mol, [(-1, 1, 0), (0, 0, 0), (1, 0, 0), (2, 1, 0)], 8)
    with pytest.raises(ValueError, match="contradict"):
        depict(mol)


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan"), 0])
def test_invalid_2d_coordinates_do_not_fall_back_to_redrawing(chem, bad):
    mol = chem.MolFromSmiles("CO")
    _conformer(chem, mol, [(0, 0, 0), (bad, 0, 0)], 11)
    with pytest.raises(ValueError, match="non-finite|coincident"):
        depict(mol)


@pytest.mark.parametrize("value", [None, False, "CCO", object()])
def test_other_objects_are_rejected(chem, value):
    with pytest.raises(TypeError, match="RDKit Mol"):
        depict(value)


@pytest.mark.parametrize(
    "smiles, reason",
    [
        ("", "empty"),
        ("*CC", "dummy"),
        ("C~C", "query"),
        ("C$C", "QUADRUPLE"),
        ("[CH2]", "spin"),
    ],
)
def test_unsupported_chemistry_is_not_silently_reinterpreted(chem, smiles, reason):
    mol = chem.MolFromSmiles(smiles)
    assert mol is not None
    before = _snapshot(chem, mol)
    with pytest.raises(ValueError, match=reason):
        depict(mol)
    assert _snapshot(chem, mol) == before


def test_invalid_valence_and_queries_are_rejected(chem):
    with pytest.raises(ValueError, match="query"):
        depict(chem.MolFromSmarts("[C,N]~O"))
    with pytest.raises(ValueError, match="valence"):
        depict(chem.MolFromSmiles("[CH5]", sanitize=False))


@pytest.mark.parametrize("case", ["group", "stereo", "alias", "unknown", "crossed"])
def test_nonordinary_graph_annotations_require_explicit_support(chem, case):
    mol = chem.MolFromSmiles("C[C@H](F)C=C")
    if case == "group":
        chem.CreateMolSubstanceGroup(mol, "SUP")
    elif case == "stereo":
        mol = chem.MolFromSmiles("C[C@H](F)C=C |&1:1|")
    elif case == "alias":
        chem.SetAtomAlias(mol.GetAtomWithIdx(0), "Me")
    elif case == "unknown":
        mol.GetBondWithIdx(0).SetStereo(chem.BondStereo.STEREOANY)
    else:
        mol.GetBondWithIdx(0).SetBondDir(chem.BondDir.EITHERDOUBLE)
    with pytest.raises(ValueError, match="support"):
        depict(mol)


def test_duplicate_ids_still_use_the_first_2d_view_and_reject_an_ambiguous_id(chem):
    mol = chem.MolFromSmiles("CO")
    _conformer(chem, mol, [(0, 0, 0), (0, 0, 2)], 17, spatial=True)
    _conformer(chem, mol, [(0, 0, 0), (1, 0, 0)], 17)
    before = _snapshot(chem, mol)
    assert _positions(depict(mol)) == [(-0.5, 0), (0.5, 0)]
    with pytest.raises(ValueError, match="ambiguous"):
        depict(mol, conformer=17)
    assert _snapshot(chem, mol) == before


def test_nonplanar_conformer_marked_2d_is_not_silently_projected(chem):
    mol = chem.MolFromSmiles("CO")
    _conformer(chem, mol, [(0, 1, 2), (1, 2, 3)], 2)
    with pytest.raises(ValueError, match="constant z"):
        depict(mol)


def test_3d_drawing_does_not_infer_new_stereochemistry_from_an_unmarked_atom(chem):
    mol = chem.MolFromSmiles("CC(O)F")
    _conformer(chem, mol, [(1, 1, 1), (0, 0, 0), (-1, -1, 1), (1, -1, -1)], 3, spatial=True)
    drawing = depict(mol)
    assert drawing.atoms[1].cip is None
    assert all(b.style is BondStyle.SOLID for b in drawing.bonds)


def test_2d_wedges_are_read_and_cannot_silently_conflict_with_graph_tags(chem):
    untagged = chem.MolFromSmiles("CC(O)F")
    opposite = chem.MolFromSmiles("C[C@H](O)F")
    for mol in untagged, opposite:
        _conformer(chem, mol, [(-1, -1, 0), (0, 0, 0), (0, 1, 0), (1, -1, 0)], 11)
        mol.GetBondWithIdx(1).SetBondDir(chem.BondDir.BEGINWEDGE)
    before = _snapshot(chem, untagged)
    drawing = depict(untagged)
    assert drawing.atoms[1].cip is AtomConfiguration.S
    assert drawing.bonds[1] == DepictionBond(1, 2, 1, BondStyle.WEDGE)
    assert _snapshot(chem, untagged) == before
    with pytest.raises(ValueError, match="disagree"):
        depict(opposite)


def test_redrawing_a_tagged_atom_discards_only_the_stale_wedge_on_the_copy(chem):
    mol = chem.MolFromSmiles("C[C@H](O)F")
    expected = depict(mol)
    mol.GetBondWithIdx(1).SetBondDir(chem.BondDir.BEGINDASH)
    before = _snapshot(chem, mol)
    assert depict(mol) == expected
    assert _snapshot(chem, mol) == before


def test_chiral_atoms_with_explicit_hydrogen_vertices_keep_their_stereochemistry(chem):
    mol = chem.AddHs(chem.MolFromSmiles("F[C@H](Cl)C[C@@H](O)CC"))
    drawing = depict(mol)
    assert {i for i, a in enumerate(drawing.atoms) if a.cip} == {1, 4}
    assert {
        b.begin for b in drawing.bonds if b.style in (BondStyle.WEDGE, BondStyle.HASHED_WEDGE)
    } == {1, 4}
    assert all(a.hydrogens == 0 for a in drawing.atoms)


def test_incomplete_double_bond_stereo_is_rejected_before_cip_assignment(chem):
    mol = chem.MolFromSmiles("C=C")
    mol.GetBondWithIdx(0).SetStereo(chem.BondStereo.STEREOZ)
    with pytest.raises(ValueError, match="incomplete"):
        depict(mol)


def test_charge_rewriting_on_unsanitized_input_requires_explicit_normalization(chem):
    mol = chem.MolFromSmiles("CN(=O)=O", sanitize=False)
    before = _snapshot(chem, mol)
    with pytest.raises(ValueError, match="changed charges"):
        depict(mol)
    assert _snapshot(chem, mol) == before


def test_shared_normalization_preserves_axes_and_uses_an_unbonded_length():
    points = ((5, 7), (9, 7), (9, 9))
    assert normalize(points, ((0, 1), (1, 2))) == (
        (-2 / 3, -1 / 3),
        (2 / 3, -1 / 3),
        (2 / 3, 1 / 3),
    )
    assert normalize(points, (), fallback=4.0) == ((-0.5, -0.25), (0.5, -0.25), (0.5, 0.25))
    assert normalize(((1, 2),), ()) == ((0, 0),)


@pytest.mark.parametrize("edges", [((0, -1),), ((0, 2),), ((0, 0),), ((False, 1),), ((0, 1.0),)])
def test_shared_normalization_rejects_invalid_vertex_indices(edges):
    with pytest.raises(ValueError, match="endpoints"):
        normalize(((1.0, 1.0), (5.0, 2.0)), edges)


@pytest.mark.parametrize("fallback", [float("nan"), float("inf"), 0, -1, True])
def test_shared_normalization_requires_positive_finite_unbonded_units(fallback):
    with pytest.raises(ValueError):
        normalize(((1, 2), (3, 4)), (), fallback=fallback)


def test_shared_normalization_never_manufactures_missing_geometry():
    with pytest.raises(ValueError, match="empty"):
        normalize((), ())
    with pytest.raises(ValueError, match="coincident"):
        normalize(((0, 0), (0, 0)), ())
    with pytest.raises(ValueError, match="non-finite"):
        normalize(((0, float("nan")),), ())


@pytest.mark.parametrize("smiles", ["CC=CC", "CC=NO", "C1=CCCCCCC1", "CC(=NO)C(C)=NO"])
def test_crossing_unassigned_double_bonds_prevents_false_ez_on_cdxml_readback(chem, smiles):
    source = chem.MolFromSmiles(smiles)
    before = _snapshot(chem, source)
    drawing = depict(source)
    doubles = [b for b in drawing.bonds if b.order == 2]
    assert doubles and all(b.cip is None and b.style is BondStyle.WAVY for b in doubles)
    canvas = Canvas()
    canvas.add_page(width=8, height=6).molecule_from_rdkit(source, at=(4, 3))
    text = canvas.to_cdxml()
    xml_bonds = ElementTree.fromstring(text).findall('.//b[@Order="2"]')
    assert len(xml_bonds) == len(doubles)
    assert all(b.get("Display") == "Wavy" and b.get("BS") is None for b in xml_bonds)
    (restored,) = chem.MolsFromCDXML(text, sanitize=True, removeHs=False)
    assert chem.MolToSmiles(restored) == chem.MolToSmiles(chem.Mol(source))
    assert _snapshot(chem, source) == before


@pytest.mark.parametrize(
    "smiles", ["C=C", "CC=O", "CC=C(C)C", "CCC(=O)O", "C1=CCCCCC1", "c1ccccc1", "CC(O)F"]
)
def test_nonstereogenic_double_bonds_and_potential_atom_centres_are_never_crossed(chem, smiles):
    drawing = depict(chem.MolFromSmiles(smiles))
    assert all(b.style is BondStyle.SOLID for b in drawing.bonds)


@pytest.mark.parametrize("flag", ["STEREOANY", "EITHERDOUBLE", "UNKNOWN"])
def test_explicit_unknown_double_bond_directions_are_retained_even_on_terminal_bonds(chem, flag):
    source = chem.MolFromSmiles("C=C")
    edge = source.GetBondWithIdx(0)
    if flag == "STEREOANY":
        edge.SetStereo(chem.BondStereo.STEREOANY)
    else:
        edge.SetBondDir(getattr(chem.BondDir, flag))
    before = _snapshot(chem, source)
    assert depict(source).bonds == (DepictionBond(0, 1, 2, BondStyle.WAVY),)
    assert _snapshot(chem, source) == before


def test_contradictory_known_and_unknown_double_bond_annotations_are_rejected(chem):
    source = chem.MolFromSmiles("F/C=C/F")
    source.GetBondWithIdx(1).SetBondDir(chem.BondDir.EITHERDOUBLE)
    with pytest.raises(ValueError, match="conflicting"):
        depict(source)


def test_single_bond_uncertainty_is_not_reinterpreted_as_alkene_geometry(chem):
    source = chem.MolFromSmiles("CC(O)F")
    source.GetBondWithIdx(1).SetBondDir(chem.BondDir.UNKNOWN)
    drawing = depict(source)
    assert drawing.bonds[1] == DepictionBond(1, 2, 1, BondStyle.WAVY)
    assert drawing.atoms[1].cip is None


@pytest.mark.parametrize(
    "smiles",
    [
        "O=C1C[N+]23CC[N+]45CC(=O)O[Ni]24(O1)(OC(=O)C3)OC(=O)C5",
        "CC(=O)OC1CCC2(C)C3(C1)C=CC4(C5CCC(C(C)=O)C5(C)CC6OC246)C7C3C(=O)OC7=O",
    ],
)
def test_bridged_graphs_have_distinct_reproducible_layout_and_correct_indexing(chem, smiles):
    # These two graphs from RDKit's NCI example set can collapse under its
    # default ring traversal, depending on the installed RDKit version.
    source = chem.MolFromSmiles(smiles)
    before = _snapshot(chem, source)
    drawing = depict(source)
    assert drawing == depict(source)
    assert len({(round(x, 8), round(y, 8)) for x, y in _positions(drawing)}) == source.GetNumAtoms()
    assert [a.atomic_number for a in drawing.atoms] == [a.GetAtomicNum() for a in source.GetAtoms()]
    for logical, actual in zip(drawing.bonds, source.GetBonds(), strict=True):
        assert (logical.begin, logical.end) == (actual.GetBeginAtomIdx(), actual.GetEndAtomIdx())
    assert _snapshot(chem, source) == before


def test_generated_layout_retry_copies_back_by_index_and_never_redraws_supplied_views(
    chem, monkeypatch
):
    engine = pytest.importorskip("rdkit.Chem.rdDepictor")
    original = engine.Compute2DCoords
    source = chem.MolFromSmiles("C[C@H](O)F")
    generated = []

    def force_first_collision(mol, **kwargs):
        index = original(mol, **kwargs)
        conf = mol.GetConformer(index)
        if not generated:
            conf.SetAtomPosition(1, conf.GetAtomPosition(0))
        generated.append(tuple(tuple(conf.GetAtomPosition(i)) for i in range(mol.GetNumAtoms())))
        return index

    monkeypatch.setattr(engine, "Compute2DCoords", force_first_collision)
    drawing = depict(source)
    assert len(generated) == 2
    assert drawing.atoms[1].cip is AtomConfiguration.R
    order = sorted(
        range(source.GetNumAtoms()), key=chem.CanonicalRankAtoms(source).__getitem__, reverse=True
    )
    points = tuple(
        (generated[1][order.index(i)][0], -generated[1][order.index(i)][1])
        for i in range(len(order))
    )
    assert tuple(_positions(drawing)) == normalize(points, ((0, 1), (1, 2), (1, 3)))
    assert source.GetNumConformers() == 0
    _conformer(chem, source, generated[0], 4)
    before = _snapshot(chem, source)
    with pytest.raises(ValueError, match="coincident"):
        depict(source, conformer=4)
    assert len(generated) == 2
    assert _snapshot(chem, source) == before


def test_native_coordgen_retries_equivalent_branches_only_if_both_rdkit_traversals_fail(
    chem, monkeypatch
):
    engine = pytest.importorskip("rdkit.Chem.rdDepictor")
    coordgen = pytest.importorskip("rdkit.Chem.rdCoordGen")
    original = engine.Compute2DCoords
    alternate = coordgen.AddCoords
    calls = []

    def collapse(mol, **kwargs):
        calls.append("default")
        ident = original(mol, **kwargs)
        conf = mol.GetConformer(ident)
        conf.SetAtomPosition(1, conf.GetAtomPosition(0))
        return ident

    def retry(mol, options):
        calls.append("coordgen")
        assert options.treatNonterminalBondsToMetalAsZOBs
        alternate(mol, options)
        # Only the generated coordinates may leave this helper.
        mol.GetAtomWithIdx(0).SetAtomMapNum(23)

    monkeypatch.setattr(engine, "Compute2DCoords", collapse)
    monkeypatch.setattr(coordgen, "AddCoords", retry)
    source = chem.MolFromSmiles("O(C(c1ccccc1)c1ccccc1)C(c1ccccc1)c1ccccc1")
    before = _snapshot(chem, source)
    first = depict(source)
    assert calls == ["default", "default", "coordgen"]
    assert first == depict(source)
    assert first.atoms[0].atom_map == 0
    assert all(a.position != first.atoms[0].position for a in first.atoms[1:])
    assert _snapshot(chem, source) == before


def test_a_short_valid_chord_is_retried_only_when_coordinates_were_generated(chem, monkeypatch):
    engine = pytest.importorskip("rdkit.Chem.rdDepictor")
    original = engine.Compute2DCoords
    source = chem.MolFromSmiles("CCCO")
    points = [(0, 0, 0), (0.2, 0, 0), (2, 0, 0), (3.8, 0, 0)]
    trials = []

    def compressed(mol, **kwargs):
        index = original(mol, **kwargs)
        trials.append(kwargs)
        if len(trials) == 1:
            for i, point in enumerate(points):
                mol.GetConformer(index).SetAtomPosition(i, point)
        return index

    monkeypatch.setattr(engine, "Compute2DCoords", compressed)
    generated = _positions(depict(source))
    assert len(trials) == 2
    assert min(math.dist(a, b) for a, b in pairwise(generated)) > 0.9
    assert not source.GetNumConformers()

    _conformer(chem, source, points, 5)
    before = _snapshot(chem, source)
    for selected in (None, 5):
        supplied = _positions(depict(source, conformer=selected))
        assert math.dist(*supplied[:2]) == pytest.approx(0.2 / 1.8)
        assert math.dist(*supplied[1:3]) == pytest.approx(1)
    assert len(trials) == 2
    assert _snapshot(chem, source) == before


def test_a_missing_optional_coordgen_keeps_the_valid_metal_geometry(chem, monkeypatch):
    from cdxml_om.canvas.importers import conformers

    source = chem.MolFromSmiles("Cl[Pt](Cl)(Cl)Cl")
    before = _snapshot(chem, source)
    attempts = []

    def unavailable():
        attempts.append(True)
        raise ValueError("no CoordGen in this build")

    monkeypatch.setattr(conformers, "load_coordgen", unavailable)
    drawing = depict(source)
    assert attempts == [True]
    assert len(set(_positions(drawing))) == 5
    assert len(drawing.bonds) == 4
    assert _snapshot(chem, source) == before
