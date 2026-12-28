"""Read the original, unannotated drawings before and after a real ChemDraw save."""

from __future__ import annotations

from collections import Counter
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.paths import FIXTURES
from tests.unit.rdkit.coordination_cases import REFERENCES as _REFERENCES
from tests.unit.rdkit.coordination_cases import TAGS as _TAGS
from tests.unit.rdkit.coordination_cases import bare_drawing, reference_tag

from cdxml_om.canvas import BondKind, Canvas, Molecule

_ARCHIVE = FIXTURES / "rdkit" / "native-coordination.zip"


def test_unmarked_experiment_is_complete():
    rows = [row for cases in _REFERENCES.values() for case in cases for row in case]
    assert len(_REFERENCES) == 41
    assert sum(map(len, _REFERENCES.values())) == 490
    assert len(rows) == 491
    assert Counter(r["before"] for r in rows) == {"unique": 403, "sites": 87, "unspecified": 1}
    assert Counter(r["after"] for r in rows) == {
        "unique": 372,
        "sites": 48,
        "shape": 70,
        "unspecified": 1,
    }
    with ZipFile(_ARCHIVE) as archive:
        assert set(archive.namelist()) == {
            f"{stage}/{name}" for stage in ("before", "after") for name in _REFERENCES
        }


@pytest.fixture(
    scope="module",
    params=[f"{stage}/{name}" for name in _REFERENCES for stage in ("before", "after")],
)
def experiment(request):
    stage, name = request.param.split("/")
    with ZipFile(_ARCHIVE) as archive:
        data = archive.read(request.param)
    assert b"cdxml-om" not in data.lower() and b"<annotation" not in data.lower()
    if stage == "after":
        assert b'CreationProgram="ChemDraw 25.5.0.5789"' in data
    canvas = Canvas.from_string(data)
    snapshot = canvas.to_cdxml()
    yield stage, canvas, _REFERENCES[name]
    assert canvas.to_cdxml() == snapshot


def _sites(molecule, atom):
    hydrogen = set(atom.coordination_hydrogen_sites)
    return [
        str(molecule.atoms.index(ligand)) if ligand else "H" if i in hydrogen else "-"
        for i, ligand in enumerate(atom.coordination_sites)
    ]


def _check_center(molecule, row, stage):
    atom = molecule.atoms[int(row["center"])]
    assert atom.spec.stereo_center is None and atom.spec.winding is None
    assert all(not edge.spec.stereo_order for edge in molecule.incident(atom))
    candidates = atom.coordination_candidates
    tags = {c.tag for c in candidates}
    assert len(tags) == len(candidates)
    if row[stage] == "unspecified":
        assert row["tag"] == "@SP" and not tags
    else:
        assert row["tag"] in tags, row
    if row[stage] == "unique":
        assert tags == {row["tag"]}
        assert atom.stereo_center.tag == row["tag"]
        assert _sites(molecule, atom) == row["sites"].split(), row
    else:
        if tags:
            assert len(tags) > 1
            assert (len({c.geometry for c in candidates}) > 1) == (row[stage] == "shape")
        assert atom.stereo_center is None
        assert not atom.coordination_sites and not atom.coordination_hydrogen_sites


def _native_orders(root):
    for j, fragment in enumerate(root.iter("fragment")):
        # Resolve public IDs back to local bond rows, including the null slot.
        bonds = {b.get("id"): k for k, b in enumerate(fragment.findall("b"))}
        for i, node in enumerate(fragment.findall("n")):
            if order := node.get("BondOrdering"):
                refs = tuple(None if key == "0" else bonds[key] for key in order.split())
                yield j, i, node.get("Geometry"), refs


def test_native_graph_identifies_only_unique_permutations_and_rebuilds_without_hints(experiment):
    stage, canvas, cases = experiment
    rebuilt = canvas.rebuild().to_cdxml()
    assert "cdxml-om.stereo-" not in rebuilt
    root = ET.fromstring(rebuilt)
    assert list(_native_orders(root)) == list(_native_orders(ET.fromstring(canvas.to_cdxml())))
    for element in root.iter():
        for annotation in element.findall("annotation"):
            element.remove(annotation)
    for board in (canvas, Canvas.from_string(ET.tostring(root))):
        molecules = board.pages[0].find(Molecule)
        for molecule, case in zip(molecules, cases, strict=True):
            for row in case:
                _check_center(molecule, row, stage)


def test_native_rdkit_readback_matches_real_local_bond_order(experiment):
    pytest.importorskip("rdkit.Chem")
    stage, canvas, cases = experiment
    for molecule, case in zip(canvas.pages[0].find(Molecule), cases, strict=True):
        graph = molecule.to_rdkit()
        for row in case:
            i = int(row["center"])
            metal = graph.GetAtomWithIdx(i)
            assert [b.GetOtherAtomIdx(i) for b in metal.GetBonds()] == [
                int(j) for j in row["neighbors"].split()
            ]
            assert metal.GetNumExplicitHs() == row["sites"].split().count("H")
            for edge in molecule.incident(molecule.atoms[i]):
                if edge.order is BondKind.DATIVE:
                    bond = graph.GetBondBetweenAtoms(molecule.atoms.index(edge.start), i)
                    assert str(bond.GetBondType()) == "DATIVE" and bond.GetEndAtomIdx() == i
            if row[stage] == "unique":
                assert str(metal.GetChiralTag()) == _TAGS[row["tag"][1:3]]
                assert metal.GetIntProp("_chiralPermutation") == int(row["tag"][3:])
            else:
                assert str(metal.GetChiralTag()) == "CHI_UNSPECIFIED"
                assert not metal.HasProp("_chiralPermutation")
            assert not metal.HasProp("_CIPCode")
        text = molecule.to_smiles()
        assert sum(text.count(f"@{tag}") for tag in _TAGS) == sum(
            row[stage] == "unique" for row in case
        )


@pytest.mark.parametrize("name", _REFERENCES)
def test_only_local_coordinates_and_strokes_survive_rotation_and_bond_reversal(name):
    with ZipFile(_ARCHIVE) as archive:
        canvas = Canvas.from_string(bare_drawing(archive.read(f"after/{name}")))
    for mol, case in zip(canvas.pages[0].find(Molecule), _REFERENCES[name], strict=True):
        for row in case:
            metal = mol.atoms[int(row["center"])]
            source = row["neighbors"].split()
            assert not metal.spec.shape
            assert (metal.stereo_center is not None) == (row["after"] == "unique")
            # Compare by ligand identity in the reference order. The raw
            # permutation number depends on the order of the incident bonds.
            local = [
                str(mol.atoms.index(b.end if b.start is metal else b.start))
                for b in mol.incident(metal)
            ]
            assert local == source[::-1]
            tags = {
                reference_tag(center, source, local, row["sites"].split().count("H"))
                for center in metal.coordination_candidates
            }
            if row["after"] == "unspecified":
                assert not tags
            else:
                assert row["tag"] in tags, row


def test_withholding_hydrogen_counts_does_not_turn_unseen_ligands_into_vacancies():
    found = Counter()
    with ZipFile(_ARCHIVE) as archive:
        for name, cases in _REFERENCES.items():
            data = bare_drawing(archive.read(f"after/{name}"), hydrogens=False)
            molecules = Canvas.from_string(data).pages[0].find(Molecule)
            for mol, case in zip(molecules, cases, strict=True):
                for row in case:
                    atom = mol.atoms[int(row["center"])]
                    assert atom.spec.hydrogens is None
                    source = row["neighbors"].split()
                    occupied = len(source) == len(row["sites"].split())
                    if occupied and row["after"] == "unique":
                        assert (
                            reference_tag(atom.stereo_center, source, source[::-1], 0) == row["tag"]
                        )
                        found[atom.stereo_center.geometry] += 1
                    else:
                        assert atom.stereo_center is None, row
    assert found == {"SP": 28, "TB": 41, "OH": 32}


def _saved(name):
    with ZipFile(_ARCHIVE) as archive:
        return Canvas.from_string(archive.read(f"after/Coord-check-{name}.cdxml"))


@pytest.mark.parametrize(("name", "fragment", "index"), [("02", 10, 1), ("03", 3, 0)])
def test_a_displaced_ligand_does_not_make_a_tetrahedron_even_after_a_rebuild(name, fragment, index):
    pytest.importorskip("rdkit.Chem")
    board = _saved(name)
    snapshot = board.to_cdxml()
    molecule = board.pages[0].find(Molecule)[fragment - 1]
    center = molecule.atoms[index]
    ligand = molecule.atoms[1 - index]
    saved = center.stereo_center
    assert saved.tag == _REFERENCES[f"Coord-check-{name}.cdxml"][fragment - 1][0]["tag"]
    assert (center.spec.shape == "Tetrahedral") == (name == "03")
    transaction = board.begin()
    try:
        ligand.rotate(4.5, origin=center.position)
        for current in (
            board,
            Canvas.from_string(board.to_cdxml()),
            Canvas.from_string(board.rebuild().to_cdxml()),
        ):
            graph = current.pages[0].find(Molecule)[fragment - 1]
            assert graph.atoms[index].stereo_center is None
            atom = graph.to_rdkit().GetAtomWithIdx(index)
            assert str(atom.GetChiralTag()) == "CHI_UNSPECIFIED"
            assert not atom.HasProp("_chiralPermutation")
    finally:
        transaction.rollback()
    assert center.stereo_center == saved
    assert board.to_cdxml() == snapshot


def test_independent_ligand_hand_and_alkene_geometry_survive_metal_recovery():
    pytest.importorskip("rdkit.Chem")
    drawings = _saved("33").pages[0].find(Molecule)
    alcohol, alkene = drawings[6], drawings[9]
    assert [a.stereo_center.tag for m in (alcohol, alkene) for a in m.atoms if a.stereo_center] == [
        "@SP1",
        "@SP1",
    ]
    organic = alcohol.to_rdkit().GetAtomWithIdx(1)
    assert str(organic.GetChiralTag()) == "CHI_TETRAHEDRAL_CCW"
    assert str(alkene.to_rdkit().GetBondBetweenAtoms(1, 2).GetStereo()) in {
        "STEREOE",
        "STEREOTRANS",
    }


@pytest.mark.parametrize("element", [6, 30])
def test_an_explicit_native_tetrahedron_is_not_reclassified_by_a_metal_shape(element):
    pytest.importorskip("rdkit.Chem")
    # The four plain spokes alone could also describe an octahedron with
    # two vacancies. Here the author supplied a tetrahedral reference row.
    source = f"""<CDXML><page BoundingBox="0 0 140 140"><fragment>
        <n id="1" p="70 70" Element="{element}" Geometry="Tetrahedral" BondOrdering="6 7 8 9"/>
        <n id="2" p="96 85" Element="9"/><n id="3" p="96 55" Element="17"/>
        <n id="4" p="44 55" Element="35"/><n id="5" p="44 85" Element="53"/>
        <b id="6" B="1" E="2"/><b id="7" B="1" E="3"/>
        <b id="8" B="1" E="4"/><b id="9" B="1" E="5"/>
        </fragment></page></CDXML>"""
    (molecule,) = Canvas.from_string(source).pages[0].find(Molecule)
    assert not molecule.atoms[0].coordination_candidates
    atom = molecule.to_rdkit().GetAtomWithIdx(0)
    assert str(atom.GetChiralTag()) == "CHI_TETRAHEDRAL_CW"
    assert not atom.HasProp("_chiralPermutation")
