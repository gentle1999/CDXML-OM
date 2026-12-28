"""Optional, graph-changing expansion of counted H at specified metal centres."""

from __future__ import annotations

from math import cos, radians, sin

import pytest

from cdxml_om.canvas import BondKind, Canvas, Molecule
from cdxml_om.canvas.importers import depict
from cdxml_om.canvas.importers.formats import molecule_from_smiles, reaction_from_smiles

chem = pytest.importorskip("rdkit.Chem")


@pytest.mark.parametrize("relative", ("docs/stereochemistry.md", "docs/zh-CN/stereochemistry.md"))
def test_guide_draws_metal_h_and_leaves_the_vacancy_open(relative, tmp_path, monkeypatch):
    from tests.unit.tooling.test_documentation import ROOT, _fenced_blocks

    monkeypatch.chdir(tmp_path)
    source = (ROOT / relative).read_text(encoding="utf-8")
    code = next(
        s for lang, s in _fenced_blocks(source) if lang == "python" and "hydride.cdxml" in s
    )
    exec(compile(code, relative, "exec"), {})
    (m,) = Canvas.from_file("hydride.cdxml").pages[0].find(Molecule)
    assert m.atoms[1].coordination_sites == (m.atoms[0], m.atoms[2], None, m.atoms[3])


def _snapshot(mol):
    return mol.ToBinary(chem.PropertyPickleOptions.AllProps)


def test_only_the_counted_metal_h_changes_and_the_input_stays_immutable():
    source = molecule_from_smiles("[2H:9][Pt@SP1H:5]([Cl:12])[NH2:7]")
    before = _snapshot(source)
    assert depict(source) == depict(source, explicit_metal_hydrogens=False)
    original = depict(source)
    assert len(original.atoms) == 4 and original.atoms[1].hydrogens == 1
    board = Canvas()
    page = board.add_page(width=12, height=8)
    m = page.molecule_from_rdkit(source, at=(6, 4), explicit_metal_hydrogens=True)
    assert _snapshot(source) == before
    assert len(m.atoms) == 5 and len(m.bonds) == 4
    assert [a.atom_map for a in m.atoms] == [9, 5, 12, 7, None]
    assert [a.symbol for a in m.atoms] == ["D", "Pt", "Cl", "N", "H"]
    assert [a.spec.hydrogens for a in m.atoms] == [0, 0, 0, 2, 0]
    assert m.atoms[0].isotope == 2 and m.atoms[-1].isotope is None
    assert not m.atoms[1].coordination_hydrogen_sites
    assert m.atoms[-1] in m.atoms[1].coordination_sites
    (copy,) = Canvas.from_string(board.to_cdxml()).pages[0].find(Molecule)
    graph = copy.to_rdkit()
    assert graph.GetAtomWithIdx(0).GetIsotope() == 2
    assert graph.GetAtomWithIdx(1).GetNumExplicitHs() == 0
    assert graph.GetAtomWithIdx(4).GetAtomicNum() == 1
    assert depict(graph, explicit_metal_hydrogens=True) == depict(graph)


@pytest.mark.parametrize(
    "smiles",
    ["C[C@H](O)N", "[PtH2](F)Cl", "N[Pt@SPH]F", "F[P@TB1H](Cl)(Br)I", "F[Pt@SP1]([H])(Cl)Br"],
)
def test_unspecified_nonmetal_and_existing_hydrogen_vertices_are_untouched(smiles):
    m = molecule_from_smiles(smiles)
    assert depict(m, explicit_metal_hydrogens=True) == depict(m)


def test_appending_hydrogens_preserves_a_donor_arrow_ring_and_mapping():
    board = Canvas()
    page = board.add_page(width=14, height=8)
    m = page.molecule_from_smiles(
        "[NH3:4]->[Co@OH11H2:5]1(Cl)NCCS1", at=(7, 4), explicit_metal_hydrogens=True
    )
    assert m.atoms[0].spec.hydrogens == 3 and m.atoms[0].atom_map == 4
    assert m.atoms[1].atom_map == 5 and not m.atoms[1].spec.hydrogens
    assert [a.symbol for a in m.atoms[-2:]] == ["H", "H"]
    assert not any(a.atom_map for a in m.atoms[-2:])
    (donor,) = [b for b in m.bonds if b.order is BondKind.DATIVE]
    assert (donor.start, donor.end) == m.atoms[:2]
    assert m.to_rdkit().GetBondBetweenAtoms(1, 6).IsInRing()


@pytest.mark.parametrize("from_text", [True, False])
def test_reaction_option_is_shared_by_all_roles_and_preserves_original_templates(from_text):
    text = "F[Pt@SP1H:4]Cl>F[Fe@TB4H]1NCCS1>F[Pt@SP3H:4]Cl"
    source = reaction_from_smiles(text)

    def snapshots():
        return [
            _snapshot(m)
            for m in (*source.GetReactants(), *source.GetAgents(), *source.GetProducts())
        ]

    before = snapshots()
    board = Canvas()
    page = board.add_page(width=30, height=12)
    if from_text:
        reaction = page.reaction_from_smiles(text, at=(15, 6), explicit_metal_hydrogens=True)
    else:
        reaction = page.reaction_from_rdkit(source, at=(15, 6), explicit_metal_hydrogens=True)
    assert snapshots() == before
    (reloaded,) = Canvas.from_string(board.to_cdxml()).pages[0].reactions
    for eq in (reaction, reloaded):
        assert [(left.atom_map, right.atom_map) for left, right in eq.atom_map] == [(4, 4)]
        for m in (*eq.reactants, *eq.agents, *eq.products):
            assert m.atoms[-1].symbol == "H" and not m.atoms[-1].atom_map
            assert not m.atoms[1].coordination_hydrogen_sites
            assert m.to_rdkit().GetAtomWithIdx(1).GetNumExplicitHs() == 0


def _conformer(angles):
    source = chem.MolFromSmiles("F[Co@OH1H](Cl)(Br)(I)N")
    # Specify the graph-local tag, independently of SMILES virtual neighbour order.
    source.GetAtomWithIdx(1).SetIntProp("_chiralPermutation", 1)
    conf = chem.Conformer(source.GetNumAtoms())
    conf.Set3D(False)
    conf.SetId(43)
    conf.SetAtomPosition(1, (7, 3, 2))
    for j, theta in zip((0, 2, 3, 4, 5), angles, strict=True):
        a = radians(theta + 19)
        conf.SetAtomPosition(j, (7 + 2 * cos(a), 3 + 2 * sin(a), 2))
    source.AddConformer(conf, assignId=False)
    return source


def test_selected_2d_conformer_can_use_another_axial_pair_without_relaying_out_the_ligands():
    # The original axial pair is on the 330°–150° diagonal in this view.
    angles = (330, 270, 30, 90, 210)
    mol = _conformer(angles)
    before = _snapshot(mol)
    drawing = depict(mol, conformer=43, explicit_metal_hydrogens=True)
    assert _snapshot(mol) == before
    assert len(drawing.atoms) == 7 and drawing.atoms[-1].symbol == "H"
    x, y = drawing.atoms[1].position
    for j, theta in zip((0, 2, 3, 4, 5, 6), (*angles, 150), strict=True):
        u, v = drawing.atoms[j].position
        a = radians(theta + 19)
        assert (u - x, y - v) == pytest.approx((cos(a), sin(a)))


def test_incompatible_supplied_conformer_is_rejected_without_publishing_partial_edits():
    mol = _conformer((330, 270, 30, 90, 175))
    before = _snapshot(mol)
    board = Canvas()
    page = board.add_page(width=15, height=10)
    frozen = board.to_cdxml()
    with pytest.raises(ValueError, match="explicit metal hydrogens.*2D view"):
        page.molecule_from_rdkit(mol, conformer=43, explicit_metal_hydrogens=True)
    assert _snapshot(mol) == before and board.to_cdxml() == frozen
