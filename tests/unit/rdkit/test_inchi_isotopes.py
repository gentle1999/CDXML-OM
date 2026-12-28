"""Isotopic identity checks for RDKit's InChI and CDXML boundaries."""

from __future__ import annotations

from collections import Counter

import pytest
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om import Node
from cdxml_om.canvas import Atom, Canvas
from cdxml_om.canvas.importers.formats import molecule_from_inchi

chem = pytest.importorskip("rdkit.Chem")
inchi = pytest.importorskip("rdkit.Chem.inchi")
pytestmark = pytest.mark.skipif(not inchi.INCHI_AVAILABLE, reason="RDKit has no InChI support")


@pytest.mark.parametrize(
    ("identifier", "masses"),
    [
        ("CH4/h1H4/i1+0", [12]),
        ("H2O/h1H2/i1+0", [16]),
        ("CH4O/c1-2/h2H,1H3/i1+0,2+0", [12, 16]),
        ("CH4.Na/h1H4;/q;+1/i1+0;", [12]),
        ("C2H6/c1-2/h1-2H3/i1+0,2+1", [12, 13]),
        ("CHBrClF/c2-1(3)4/h1H/t1-/m0/s1/i1+0", [12]),
        ("H2O/h1H2/i1+2/hTD", [2, 3, 18]),
        ("H2O/h1H2/i1+0/hTD", [2, 3, 16]),
        ("H3N/h1H3/i/hTDH", [1, 2, 3]),
        ("CH4/h1H4/i1+2T2D2", [2, 2, 3, 3, 14]),
        ("2CH4/h2*1H4/i2*1TD", [2, 2, 3, 3]),
        ("CH4O/c1-2/h2H,1H3/i1TD,2H", [1, 2, 3]),
        ("CH5N/c1-2/h2H2,1H3/i1TD2/hTD", [2, 2, 2, 3, 3]),
        ("C2H6/c1-2/h1-2H3/i1+0,2+1TD/t2-/m0/s1", [2, 3, 12, 13]),
        ("C2H6O/c1-2-3/h3H,2H2,1H3/i1+1,2D/t2-/m0/s1", [2, 13]),
    ],
)
def test_all_isotopic_layers_round_trip_through_the_drawn_cdxml(identifier, masses):
    text = "InChI=1S/" + identifier
    mol = molecule_from_inchi(text)
    assert inchi.MolToInchi(mol) == text
    board = Canvas()
    board.add_page(width=14, height=9).molecule_from_inchi(text, at=(7, 4))
    for view in (board, Canvas.from_string(board.to_cdxml())):
        atoms = view.find(Atom)
        assert sorted(a.isotope for a in atoms if a.isotope) == masses
        assert all(a.atom_map is None for a in atoms)
        assert Counter(a.isotope for a in atoms) == Counter(
            n.isotope or None for n in view.to_document().find(Node)
        )
        (recovered,) = chem.MolsFromCDXML(view.to_cdxml(), removeHs=False)
        assert inchi.MolToInchi(recovered) == text
        assert ink(view.to_svg()) == ink(board.rebuild().to_svg())


@pytest.mark.parametrize("text", ["InChI=1S/H2O/h1H2/i1+2/hTD", "InChI=1S/CH4/h1H4/i1+0"])
@pytest.mark.parametrize(("status", "suffix"), [(0, "/t1-"), (1, "/t1-"), (2, "")])
def test_unverifiable_isotope_conversion_never_attaches_to_the_page(
    monkeypatch, text, status, suffix
):
    board = Canvas()
    page = board.add_page(width=10, height=5)
    with board.transaction() as transaction:
        page.molecule_from_smiles("CCO")
        before = transaction.flush()
        result = (text + suffix, status, "", "", "")
        monkeypatch.setattr(inchi.rdinchi, "MolToInchi", lambda *a, **kw: result)
        with pytest.raises(ValueError, match="InChI isotope"):
            page.molecule_from_inchi(text)
        assert transaction.flush() is before
        assert len(page.children) == 1


def test_native_isotope_support_does_not_trigger_a_second_parse(monkeypatch):
    text = "InChI=1S/CH4/h1H4/i1+0"
    calls = []

    def read(identifier, **kwargs):
        calls.append(identifier)
        return chem.MolFromSmiles("[12CH4]")

    monkeypatch.setattr(inchi, "MolFromInchi", read)
    assert molecule_from_inchi(text).GetAtomWithIdx(0).GetIsotope() == 12
    assert calls == [text]


@pytest.mark.parametrize("version", ["1", "1S"])
def test_mixed_hydrogens_do_not_publish_temporary_valence_warnings(version, capfd):
    text = f"InChI={version}/H2O/h1H2/i1+2/hTD"
    mol = molecule_from_inchi(text)
    assert sorted(a.GetIsotope() for a in mol.GetAtoms()) == [2, 3, 18]
    assert "unusual valence" not in capfd.readouterr().err.lower()
