"""Default depiction, explicit structure cleanup and untouched native documents."""

from itertools import pairwise
from math import acos, degrees, dist
from statistics import median
from xml.etree import ElementTree as ET

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Molecule, StyleSheet, Unit

chem = pytest.importorskip("rdkit.Chem")
rx = pytest.importorskip("rdkit.Chem.rdChemReactions")


def _distort(mol):
    conf = chem.Conformer(3)
    conf.Set3D(False)
    conf.SetId(7)
    for i, p in enumerate(((0, 0, 0), (3, 0, 0), (3, 1, 0))):
        conf.SetAtomPosition(i, p)
    mol.AddConformer(conf, assignId=False)
    return mol


def _joints(mol):
    a, b, c = (atom.page_position for atom in mol.atoms)
    u, v = dist(a, b), dist(b, c)
    return u, v, degrees(acos((u * u + v * v - dist(a, c) ** 2) / (2 * u * v)))


def _scale(mol):
    return median(dist(b.start.page_position, b.end.page_position) for b in mol.bonds)


@pytest.mark.parametrize("method", ["rdkit", "molblock", "smiles", "inchi"])
@pytest.mark.parametrize("clean_up", [None, False])
def test_new_molecule_imports_share_one_clean_layout(method, clean_up):
    source = _distort(chem.MolFromSmiles("CCO"))
    data = {
        "rdkit": source,
        "molblock": chem.MolToMolBlock(source),
        "smiles": "CCO",
        "inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
    }
    original = source.ToBinary(chem.PropertyPickleOptions.AllProps)
    canvas = Canvas(unit="pt", stylesheet=StyleSheet(chain_angle=105, bond_length=21))
    page = canvas.add_page(width=420, height=260)
    options = {} if clean_up is None else {"clean_up": clean_up}
    m = getattr(page, "molecule_from_" + method)(data[method], at=(100, 90), **options)
    expected = (
        (21, 21, 105)
        if clean_up is None
        else ((31.5, 10.5, 90) if method in ("rdkit", "molblock") else (21, 21, 120))
    )
    assert _joints(m) == pytest.approx(expected)
    assert source.ToBinary(chem.PropertyPickleOptions.AllProps) == original
    chosen = page.molecule_from_rdkit(source, conformer=7, at=(260, 90))
    assert _joints(chosen) == pytest.approx((31.5, 10.5, 90))
    assert canvas.to_document().validate().is_valid


@pytest.mark.parametrize("method", ["rdkit", "rxnblock", "smiles"])
@pytest.mark.parametrize("clean_up", [None, False])
def test_new_reaction_imports_fit_each_role_once(method, clean_up, monkeypatch):
    engine = pytest.importorskip("rdkit.Chem.rdDepictor")
    generate = engine.Compute2DCoords
    calls = []

    def track(*args, **kwargs):
        calls.append(1)
        return generate(*args, **kwargs)

    text = "CCO>CCN>CCC"
    reaction = rx.ReactionFromSmarts(text, useSmiles=True)
    for mol in (*reaction.GetReactants(), *reaction.GetAgents(), *reaction.GetProducts()):
        _distort(mol)
    data = {"rdkit": reaction, "rxnblock": rx.ReactionToRxnBlock(reaction), "smiles": text}
    original = reaction.ToBinary()
    monkeypatch.setattr(engine, "Compute2DCoords", track)
    canvas = Canvas(unit="pt", stylesheet=StyleSheet(chain_angle=110, bond_length=23))
    page = canvas.add_page(width=550, height=360)
    options = {} if clean_up is None else {"clean_up": clean_up}
    step = getattr(page, "reaction_from_" + method)(data[method], at=(270, 150), **options)
    assert len(calls) == (3 if clean_up is None or method == "smiles" else 0)
    assert reaction.ToBinary() == original
    for m in step.reactants + step.agents + step.products:
        expected = (
            (23, 23, 110)
            if clean_up is None
            else ((23, 23, 120) if method == "smiles" else (34.5, 11.5, 90))
        )
        assert _joints(m) == pytest.approx(expected)
    assert canvas.to_document().validate().is_valid


@pytest.mark.parametrize("method", ["file", "string", "document"])
def test_opening_native_coordinates_never_runs_cleanup(method, tmp_path, monkeypatch):
    from cdxml_om.canvas.importers import rdkit

    source = Canvas(unit="pt", stylesheet=StyleSheet(chain_angle=113, bond_length=22))
    mol = source.add_page(width=400, height=330).molecule_from_rdkit(
        _distort(chem.MolFromSmiles("CCO")), at=(150, 170), clean_up=False
    )
    doc = source.to_document()
    path = tmp_path / "untouched.cdxml"
    xml = source.to_cdxml()
    path.write_text(xml, encoding="utf-8")
    data = {"file": path, "string": xml, "document": doc}
    with monkeypatch.context() as guard:
        guard.setattr(rdkit, "_prepare", lambda *a, **kw: pytest.fail("unexpected re-layout"))
        canvas = getattr(Canvas, "from_" + method)(data[method], unit="pt")
        restored = canvas.find(Molecule)[0]
        assert canvas.to_cdxml() == xml
        assert _joints(restored) == pytest.approx(_joints(mol))
        canvas.to_svg(strict=True)
        canvas.layout()
        assert canvas.to_cdxml() == xml
    original_ids = [canvas.object_id(t) for t in restored.atoms + restored.bonds]
    canvas.clean_up_structure(restored)
    assert _joints(restored) == pytest.approx((22, 22, 113))
    assert [canvas.object_id(t) for t in restored.atoms + restored.bonds] == original_ids
    current = canvas.to_cdxml()
    canvas.clean_up_structure(restored)
    assert canvas.to_cdxml() == current
    assert doc.to_string() == xml
    assert path.read_text(encoding="utf-8") == xml


def test_clean_only_the_new_selection_inside_an_open_document():
    source = Canvas(unit="pt", stylesheet=StyleSheet(chain_angle=110, bond_length=21))
    page = source.add_page(width=400, height=300)
    mol = _distort(chem.MolFromSmiles("CCO"))
    previous = page.molecule_from_rdkit(mol, at=(100, 100), clean_up=False)
    doc = source.to_document()
    before = doc.to_string()
    edited = Canvas.from_document(doc, unit="pt")
    (retained,) = edited.find(Molecule)
    new = edited.pages[0].group(at=(200, 150)).molecule_from_rdkit(mol)
    assert _joints(new) == pytest.approx((21, 21, 110))
    assert _joints(retained) == pytest.approx(_joints(previous))
    old_id = edited.object_id(retained)
    edited.to_svg(strict=True)
    assert _joints(Canvas.from_string(edited.to_cdxml(), unit="pt").get(old_id)) == pytest.approx(
        (31.5, 10.5, 90)
    )
    assert doc.to_string() == before


@pytest.mark.parametrize("wrap", [True, False])
def test_reaction_creation_wraps_on_narrow_pages_but_native_reading_never_wraps(wrap):
    board = Canvas(unit="pt")
    page = board.add_page(width=150, height=300)
    options = {} if wrap else {"clean_up": False}
    step = page.reaction_from_smiles("CCO.CC.O>CCC.CC>CC=O.O", at=(75, 70), **options)
    assert (step.arrow.position[1] > 1) is wrap
    # The subscript of H2O extends beneath the O. Native cleanup centers
    # the entire label on the shaft, leaving the atom slightly above it.
    water = step.products[-1].atoms[0]
    assert water.page_position[1] + 0.075 * board.stylesheet.label_size == pytest.approx(
        step.arrow.page_position[1]
    )
    saved = board.to_cdxml()
    reopened = Canvas.from_string(saved, unit="pt")
    assert reopened.to_cdxml() == saved
    (retained,) = reopened.pages[0].reactions
    assert retained.arrow.page_position == pytest.approx(step.arrow.page_position)
    reopened.clean_up_reaction(retained)
    assert retained.arrow.page_position[1] > 70
    assert reopened.to_document().validate().is_valid


@pytest.mark.parametrize("method", ["molecule", "reaction"])
def test_cleanup_requires_an_explicit_boolean_and_leaves_no_partial_drawing(method):
    canvas = Canvas()
    page = canvas.add_page(width=12, height=8)
    before = canvas.to_cdxml()
    text = {"molecule": "CCO", "reaction": "CCO>>CC=O"}[method]
    with pytest.raises(TypeError, match="clean_up"):
        getattr(page, method + "_from_smiles")(text, clean_up="false")
    assert not page.children
    assert canvas.to_cdxml() == before


def test_fresh_layout_ignores_a_stale_wedge_without_a_source_conformer():
    mol = chem.MolFromSmiles("C[C@H](O)F")
    canvas = Canvas()
    page = canvas.add_page(width=16, height=8)
    clean = page.molecule_from_rdkit(mol, at=(4, 4))
    mol.GetBondWithIdx(1).SetBondDir(chem.BondDir.BEGINDASH)
    original = mol.ToBinary(chem.PropertyPickleOptions.AllProps)
    stale = page.molecule_from_rdkit(mol, at=(12, 4))
    assert [b.style for b in stale.bonds] == [b.style for b in clean.bonds]
    assert stale.to_smiles() == clean.to_smiles()
    assert original == mol.ToBinary(chem.PropertyPickleOptions.AllProps)


def test_cleanup_example_saves_three_reopenable_diagrams(tmp_path):
    from examples.rdkit_drawing.cleanup import draw, save, tidy_copy

    save(draw(preserve_input=True), tmp_path, "original")
    source = tmp_path / "original.cdxml"
    before = source.read_bytes()
    save(draw(), tmp_path, "automatic")
    save(tidy_copy(source), tmp_path, "manual")
    assert source.read_bytes() == before
    for name in ("original", "automatic", "manual"):
        opened = Canvas.from_file(tmp_path / f"{name}.cdxml", unit="pt")
        assert len(opened.pages[0].reactions) == 1
        (chain,) = (m for m in opened.find(Molecule) if m.spec and m.spec.sequence)
        rows = {round(a.page_position[1], 5) for a in chain.atoms}
        assert len(rows) == (3 if name == "original" else 2)
        assert opened.to_svg(strict=True) == (tmp_path / f"{name}.svg").read_text(encoding="utf-8")


def test_clean_up_handles_overlapping_atoms_before_any_publication():
    b = Canvas(unit="mm")
    m = b.add_page(width=210, height=160).molecule(at=(105, 80))
    atoms = [m.atom(a, at=(0, 0)) for a in ("C", "C", "O")]
    for a, c in pairwise(atoms):
        m.bond(a, c)
    b.clean_up_structure(m, bond_length=6)
    assert _joints(m) == pytest.approx((6, 6, 120))
    assert b.to_document().validate().is_valid


@pytest.mark.parametrize(
    "smiles",
    [
        "c1ccccc1",
        "F/C=C/F",
        r"F/C=C\F",
        "FC=CCl",
        "[13CH3:1][C@@H:2](F)[OH:3]",
        "FC=[C@AL1]=CCl",
        "N->[Cu@TB11+2](<-O)(<-O)(<-O)<-O",
        "[Co@OH1+3]12(<-NCCN->1)(<-NCCN->2)(<-N)<-N",
    ],
)
def test_cleanup_retains_chemical_graph_in_transformed_group_and_rollback(smiles):
    b = Canvas(unit="pt")
    group = b.add_page(width=540, height=300).group(at=(260, 150))
    m = group.molecule_from_smiles(smiles, at=(12, 8), bond_length=14.4)
    group.rotate(23)
    group.scale(1.2)
    original = b.to_cdxml()
    coords = [a.page_position for a in m.atoms]

    def positions(rows):
        return tuple((max(t) + min(t)) / 2 for t in zip(*rows, strict=True))

    expected = m.to_smiles()
    handles = m.atoms + m.bonds
    ids = tuple(b.object_id(a) for a in handles)

    def z_values(text):
        return [
            round(float(n.get("xyz").split()[2]), 6)
            for n in ET.fromstring(text).iter("n")
            if n.get("xyz")
        ]

    b.unit = "cm"
    target = Unit.PT.convert(24, "cm")
    with b.transaction() as tx:
        b.clean_up_structure(m, bond_length=target)
        preview = tx.flush().to_cdxml()
        assert positions([a.page_position for a in m.atoms]) == pytest.approx(
            tuple(Unit.PT.convert(v, "cm") for v in positions(coords))
        )
        assert _scale(m) == pytest.approx(target)
        assert m.to_smiles() == expected
        assert Canvas.from_string(preview).find(Molecule)[0].to_smiles() == expected
        assert z_values(preview) == z_values(b.rebuild().to_cdxml())
        if "->" in smiles:
            assert z_values(original) != z_values(preview)
        tx.rollback()
    assert b.to_cdxml() == original and m.atoms + m.bonds == handles
    b.clean_up_structure(m, bond_length=target)
    assert b.to_cdxml() == preview
    assert tuple(b.object_id(a) for a in handles) == ids
    assert CDXMLDocument.from_string(preview).validate().is_valid
    b.to_svg(strict=True)


def test_failed_verification_rolls_back_only_the_cleanup(monkeypatch):
    b = Canvas(unit="pt")
    p = b.add_page(width=400, height=200)
    m = p.molecule_from_smiles("CCO", at=(100, 80))
    label = p.text("old", at=(200, 90))
    b.layout()
    with b.transaction():
        label.value = "pending"
        snapshot = b.to_cdxml()
        current = [a.position for a in m.atoms]

        def fail(self):
            assert [a.position for a in self.atoms] != current
            raise ValueError("verification failed")

        monkeypatch.setattr(Molecule, "to_rdkit", fail)
        with pytest.raises(ValueError, match="verification failed"):
            b.clean_up_structure(m, bond_length=27)
        assert b.in_transaction and not b.in_nested_transaction
        assert [a.position for a in m.atoms] == current
        assert b.to_cdxml() == snapshot
    assert label.value == "pending"
    with pytest.raises(ValueError, match="this canvas"):
        Canvas().clean_up_structure(m)
    with pytest.raises(ValueError, match="positive"):
        b.clean_up_structure(m, bond_length=0)
