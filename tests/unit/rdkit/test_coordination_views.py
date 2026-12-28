"""Blinded coordination drawings, with and without materialised metal hydrogens."""

from __future__ import annotations

from collections import Counter
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.paths import FIXTURES
from tests.unit.rdkit.coordination_cases import (
    PERSPECTIVE,
    REFERENCES,
    TAGS,
    bare_drawing,
    reference_tag,
)

from cdxml_om.canvas import BondKind, Canvas, Molecule
from cdxml_om.canvas.importers.formats import molecule_from_smiles

_ARCHIVE = FIXTURES / "rdkit" / "coordination-views.zip"
_MODES = ("default", "expanded")


def _status(row, expanded):
    if row["tag"] == "@SP":
        return "unspecified"
    sites = row["sites"].split()
    if not expanded and "H" in sites and "-" in sites:
        # Exchanging H and the vacancy trans to it in a square is a proper
        # half turn about the other two ligands. No other mixed pair here is.
        if not (row["tag"].startswith("@SP") and abs(sites.index("H") - sites.index("-")) == 2):
            return "ambiguous"
    return "unique"


def test_new_experiment_preserves_the_reference_population():
    rows = [r for cases in REFERENCES.values() for case in cases for r in case]
    assert sum(r["sites"].split().count("H") for r in rows) == 277
    assert Counter(_status(r, False) for r in rows) == {
        "unique": 407,
        "ambiguous": 83,
        "unspecified": 1,
    }
    assert Counter(_status(r, True) for r in rows) == {"unique": 490, "unspecified": 1}
    assert all(_status(r, False) == "unique" for r in rows if r["after"] == "unique")
    with ZipFile(_ARCHIVE) as archive:
        assert set(archive.namelist()) == {
            f"{mode}/{stage}/{name}"
            for name in REFERENCES
            for mode in _MODES
            for stage in ("before", "after")
        }


def _check_native(molecule, row, expanded):
    metal = molecule.atoms[int(row["center"])]
    assert not metal.spec.stereo_center and not metal.spec.winding
    edges = molecule.incident(metal)
    assert not any(b.spec.stereo_order for b in edges)
    sites = row["sites"].split()
    h = sites.count("H")
    count = h if expanded else 0
    first = len(molecule.atoms) - count
    assert metal.spec.hydrogens == h - count
    for hydrogen in molecule.atoms[first:]:
        assert hydrogen.symbol == "H" and not hydrogen.isotope and not hydrogen.atom_map
        (edge,) = molecule.incident(hydrogen)
        assert edge.order == 1 and metal in (edge.start, edge.end)
    ids = [molecule.atoms.index(b.end if b.start is metal else b.start) for b in edges]
    assert ids == [*map(int, row["neighbors"].split()), *range(first, first + count)]
    assert all(b.end is metal for b in edges if b.order is BondKind.DATIVE)
    options = {c.tag for c in metal.coordination_candidates}
    status = _status(row, expanded)
    if status == "unspecified":
        assert not options and metal.stereo_center is None
    elif status == "ambiguous":
        assert len(options) > 1 and row["tag"] in options and metal.stereo_center is None
    else:
        assert options == {row["tag"]} and metal.stereo_center.tag == row["tag"], row
        positions = []
        for i, ligand in enumerate(metal.coordination_sites):
            if ligand is None:
                positions.append("H" if i in metal.coordination_hydrogen_sites else "-")
            else:
                j = molecule.atoms.index(ligand)
                positions.append(str(j) if j < first else "H")
        assert positions == sites, row


def _check_drawing(source, cases, expanded):
    assert b"cdxml-om" not in source.lower() and b"<annotation" not in source.lower()
    board = Canvas.from_string(source)
    snapshot = board.to_cdxml()
    molecules = board.pages[0].find(Molecule)
    for m, case in zip(molecules, cases, strict=True):
        for row in case:
            _check_native(m, row, expanded)
    assert snapshot == board.to_cdxml()
    return molecules


@pytest.mark.parametrize("name", REFERENCES)
@pytest.mark.parametrize("mode", _MODES)
def test_unmarked_chemdraw_save_keeps_every_identifiable_ligand_in_its_site(name, mode):
    with ZipFile(_ARCHIVE) as archive:
        before = archive.read(f"{mode}/before/{name}")
        after = archive.read(f"{mode}/after/{name}")
    assert b'CreationProgram="ChemDraw 25.5.0.5789"' in after
    for source in (before, after):
        _check_drawing(source, REFERENCES[name], mode == "expanded")


@pytest.mark.parametrize("name", REFERENCES)
@pytest.mark.parametrize("mode", _MODES)
def test_perspective_after_saving_without_either_annotations_or_xyz(name, mode):
    with ZipFile(PERSPECTIVE) as archive:
        source = archive.read(f"{mode}/{name}")
    assert b'CreationProgram="ChemDraw 25.5.0.5789"' in source and b"xyz=" not in source
    _check_drawing(source, REFERENCES[name], mode == "expanded")


@pytest.mark.parametrize(
    ("hydrogens", "spatial", "expected"),
    [
        (True, True, 490),
        (True, False, 486),
        (False, True, 213),
    ],
)
def test_rotation_renumbering_and_bond_reversal_do_not_invent_native_evidence(
    hydrogens, spatial, expected
):
    recovered = 0
    with ZipFile(_ARCHIVE) as archive:
        for name, cases in REFERENCES.items():
            data = bare_drawing(
                archive.read(f"expanded/after/{name}"), hydrogens=hydrogens, spatial=spatial
            )
            board = Canvas.from_string(data)
            for m, case in zip(board.pages[0].find(Molecule), cases, strict=True):
                for row in case:
                    atom = m.atoms[int(row["center"])]
                    sites = row["sites"].split()
                    first = len(m.atoms) - sites.count("H")
                    original = [*map(int, row["neighbors"].split()), *range(first, len(m.atoms))]
                    edges = m.incident(atom)
                    local = [m.atoms.index(e.end if e.start is atom else e.start) for e in edges]
                    assert local == original[::-1]
                    need_depth = len(local) >= 5 and all(b.order is BondKind.DATIVE for b in edges)
                    unique = (
                        row["tag"] != "@SP"
                        and (hydrogens or "-" not in sites)
                        and (spatial or not need_depth)
                    )
                    if unique:
                        assert reference_tag(atom.stereo_center, original, local, 0) == row["tag"]
                        recovered += 1
                    else:
                        assert atom.stereo_center is None
    assert recovered == expected


def _anonymous(board, *, keep_depth=False):
    root = ET.fromstring(board.to_cdxml())
    for element in root.iter():
        for annotation in element.findall("annotation"):
            element.remove(annotation)
        for key in (
            "CreationProgram",
            "ModificationProgram",
            "Name",
            "Geometry",
            "BondOrdering",
            "AS",
            "AtomID",
        ):
            element.attrib.pop(key, None)
        if not keep_depth:
            element.attrib.pop("xyz", None)
    return ET.tostring(root)


def _sheet():
    board = Canvas(unit="pt")
    return board, board.add_page(width=590, height=750)


def _at(ordinal):
    return 95 + ordinal % 3 * 193, 94 + ordinal // 3 * 184


@pytest.mark.parametrize("name", REFERENCES)
@pytest.mark.parametrize("mode", _MODES)
def test_explicit_cleanup_preserves_the_entire_set_of_possible_sites(name, mode):
    pytest.importorskip("rdkit.Chem")
    with ZipFile(PERSPECTIVE) as archive:
        board = Canvas.from_string(archive.read(f"{mode}/{name}"), unit="pt")
    models = board.pages[0].find(Molecule)

    def alternatives(molecules):
        return tuple(
            atom.coordination_candidates for molecule in molecules for atom in molecule.atoms
        )

    expected = alternatives(models)
    with board.transaction():
        for molecule in models:
            board.clean_up_structure(molecule, bond_length=24)
    assert models == board.pages[0].find(Molecule)
    assert alternatives(models) == expected
    after = _check_drawing(_anonymous(board), REFERENCES[name], mode == "expanded")
    assert alternatives(after) == expected


@pytest.mark.parametrize("name", REFERENCES)
@pytest.mark.parametrize("expanded", (False, True))
def test_current_generator_needs_no_stereo_annotations_geometry_or_xyz(name, expanded):
    pytest.importorskip("rdkit.Chem")
    board, page = _sheet()
    for j, case in enumerate(REFERENCES[name]):
        smiles = case[0]["smiles"]
        m = page.molecule_from_smiles(
            smiles, at=_at(j), bond_length=26, explicit_metal_hydrogens=expanded
        )
        graph = m.to_rdkit()
        original = molecule_from_smiles(smiles)
        extra = sum(row["sites"].split().count("H") for row in case) if expanded else 0
        assert graph.GetNumAtoms() == original.GetNumAtoms() + extra
        assert graph.GetNumBonds() == original.GetNumBonds() + extra
    _check_drawing(_anonymous(board), REFERENCES[name], expanded)


@pytest.mark.parametrize("name", REFERENCES)
def test_native_readback_and_redrawing_a_supplied_2d_conformer(name):
    pytest.importorskip("rdkit.Chem")
    board, page = _sheet()
    with ZipFile(_ARCHIVE) as archive:
        source = archive.read(f"expanded/after/{name}")
    for j, (m, case) in enumerate(
        zip(Canvas.from_string(source).pages[0].find(Molecule), REFERENCES[name], strict=True)
    ):
        graph = m.to_rdkit()
        for row in case:
            atom = graph.GetAtomWithIdx(int(row["center"]))
            assert not atom.GetNumExplicitHs()
            if row["tag"] == "@SP":
                assert not atom.HasProp("_chiralPermutation")
                continue
            assert str(atom.GetChiralTag()) == TAGS[row["tag"][1:3]]
            assert atom.GetIntProp("_chiralPermutation") == int(row["tag"][3:])
        page.molecule_from_rdkit(graph, at=_at(j), bond_length=26, clean_up=False)
    # The archived drawings use equal projected radii. Preserve supplied
    # coordinates and their independent spatial evidence when replaying them.
    _check_drawing(_anonymous(board, keep_depth=True), REFERENCES[name], True)
