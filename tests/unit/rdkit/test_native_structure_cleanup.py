"""Native Clean Up Structure can change the evidence for a stereo assignment."""

from math import dist
from xml.etree import ElementTree as ET

import pytest
from tests.roundtrip.cleanup_cases import (
    METALS,
    STRUCTURES,
    clean,
    distance,
    opened,
    points,
    read,
    recording,
    source,
)

from cdxml_om.canvas import Canvas, Molecule

chem = pytest.importorskip("rdkit.Chem")
NATIVE_PASSES = [("native", "reproject"), ("repeat-again", "reclean")]


def _bare(xml):
    tree = ET.fromstring(xml)
    for owner in list(tree.iter()):
        for note in owner.findall("annotation"):
            owner.remove(note)
    return Canvas.from_string(ET.tostring(tree), unit="pt")


def _graph(board):
    (mol,) = board.find(Molecule)
    graph = mol.to_rdkit()
    for atom in graph.GetAtoms():
        atom.SetAtomMapNum(0)
    return chem.MolToSmiles(graph, canonical=True, isomericSmiles=True)


def _metal(board):
    (m,) = board.find(Molecule)
    (center,) = [a for a in m.atoms if a.symbol in ("Fe", "Cu", "Co", "Pt")]
    return center


def _check_2d_coordination(board, candidates, arrows):
    metal = _metal(board)
    assert {c.tag for c in metal.coordination_candidates} == candidates
    if len(candidates) == 1:
        assert metal.stereo_center.tag in candidates
    else:
        assert metal.stereo_center is None
    bonds = [b for b in board.find(Molecule)[0].bonds if b.order == "dative"]
    assert len(bonds) == arrows and all(b.end is metal for b in bonds)
    svg = ET.fromstring(board.to_svg(strict=True))
    ids = {b.get("id") for b in ET.fromstring(board.to_cdxml()).findall(".//b[@Order='dative']")}
    assert len(ids) == arrows
    assert {
        obj.get("data-cdxml-id")
        for obj in svg.findall(".//*[@data-cdxml-tag='b']")
        if obj.get("data-cdxml-id") in ids and obj.find("{*}path") is not None
    } == ids


@pytest.mark.parametrize("case", METALS)
@pytest.mark.parametrize(("stage", "ending"), [("native", ""), ("repeat-again", "-again")])
def test_without_hints_cleanup_keeps_all_and_only_supported_configurations(case, stage, ending):
    board = _bare(source(case, stage))
    candidates = {c.tag for c in _metal(board).coordination_candidates}
    arrows = 0 if case == "Ssquare" else 6 if METALS[case].startswith("@OH") else 5
    graph = _graph(board)
    clean(board, case)
    _check_2d_coordination(board, candidates, arrows)
    assert _graph(board) == graph
    before = board.to_cdxml()
    clean(board, case)
    assert board.to_cdxml() == before
    name = f"bare/{case}{ending}"
    assert recording(name)["version"] == "25.5.0.5789"
    original = None
    for suffix in ("", "-save", "-save-again"):
        raw = read(f"{name}{suffix}.cdxml")
        root = ET.fromstring(raw)
        assert root.find(".//annotation") is None and root.find(".//*[@xyz]") is None
        after = Canvas.from_string(raw, unit="pt")
        _check_2d_coordination(after, candidates, arrows)
        assert _graph(after) == graph
        if original is None:
            original = points(after)
        else:
            assert distance(original, points(after)) < 0.01


def test_default_creation_of_an_unspecified_complex_clears_the_labels_without_assigning_stereo():
    board = Canvas(unit="pt")
    page = board.add_page(width=500, height=360)
    molecule = page.molecule_from_smiles("N->[Fe+2](<-O)(<-[Cl-])(<-[Br-])<-[I-]", at=(250, 180))
    _check_2d_coordination(board, set(), 5)
    assert molecule.to_rdkit().GetAtomWithIdx(1).GetChiralTag() == chem.ChiralType.CHI_UNSPECIFIED
    _check_2d_coordination(Canvas.from_string(board.to_cdxml()), set(), 5)


@pytest.mark.parametrize("case", STRUCTURES)
def test_chemistry_including_stereo_survives_both_native_saves(case):
    expected = _graph(opened(case, "input"))
    for stage in ("save", "native", "project", "repeat"):
        for suffix in ("", "-again"):
            board = opened(case, stage + suffix)
            assert _graph(board) == expected
            if case == "Slabels":
                assert [a.atom_map for a in board.find(Molecule)[0].atoms] == [7, 11, None, 9]
            if case in METALS:
                assert _metal(board).stereo_center.tag == METALS[case]
            if case not in METALS or stage == "project":
                assert _graph(_bare(source(case, stage + suffix))) == expected
    board = opened(case, "native")
    clean(board, case)
    assert _graph(board) == expected
    assert _graph(Canvas.from_string(board.rebuild().to_cdxml())) == expected


@pytest.mark.parametrize("case", METALS)
@pytest.mark.parametrize(("stage", "folder"), NATIVE_PASSES)
def test_reproject_before_stripping_recovers_stereo_after_native_save_with_2d_evidence(
    case, stage, folder
):
    native = source(case, stage)
    center = _metal(_bare(native))
    if case == "Ssquare":
        assert center.stereo_center.tag == "@SP1"
    else:
        assert center.stereo_center is None
        assert len(center.coordination_candidates) == (2 if case.startswith("SOH") else 0)
    board = opened(case, stage)
    clean(board, case)
    stripped = _bare(board.to_cdxml())
    assert _metal(stripped).stereo_center.tag == METALS[case]
    for suffix in ("", "-save", "-save-again"):
        raw = read(f"{folder}/{case}{suffix}.cdxml")
        root = ET.fromstring(raw)
        assert root.find(".//annotation") is None and root.find(".//*[@xyz]") is None
        recovered = Canvas.from_string(raw, unit="pt")
        assert distance(points(stripped), points(recovered)) < (0.01 if suffix else 1e-6)
        arrows = 0 if case == "Ssquare" else 6 if METALS[case].startswith("@OH") else 5
        _check_2d_coordination(recovered, {METALS[case]}, arrows)
        assert _graph(recovered) == _graph(board)


def _captions(xml):
    def origin(item):
        return complex(*map(float, item.get("p").split()))

    for node in ET.fromstring(xml).findall("page/fragment/n"):
        for text in node.findall("t"):
            align = tuple(
                text.get(k)
                for k in ("Justification", "LabelJustification", "LabelAlignment", "LineStarts")
            )
            yield ("".join(text.itertext()).strip(), align), origin(text) - origin(node)


@pytest.mark.parametrize("case", STRUCTURES)
@pytest.mark.parametrize(("stage", "folder"), NATIVE_PASSES)
def test_native_formulas_stay_on_their_contact_after_explicit_relayout(case, stage, folder):
    log = recording(f"{folder}/{case}")
    assert log["version"] == "25.5.0.5789"
    original = read(f"{folder}/{case}.cdxml")
    expected = list(_captions(original))
    board = opened(case, stage)
    clean(board, case)
    for suffix in ("-save", "-save-again"):
        raw = read(f"{folder}/{case}{suffix}.cdxml")
        assert not ET.fromstring(raw).findall(".//*[@Warning]")
        after = Canvas.from_string(raw, unit="pt")
        assert len(after.find(Molecule)[0].atoms) == log["save"]["atoms"]
        assert _graph(after) == _graph(board)
        assert distance(points(Canvas.from_string(original, unit="pt")), points(after)) < 0.01
        for (label, offset), (other, moved) in zip(expected, _captions(raw), strict=True):
            assert label == other
            assert abs(offset - moved) < 0.03
    # Some RDKit releases choose a different ethoxy rotamer.
    if case != "Sring":
        for copy in (board, board.rebuild()):
            for (label, offset), (other, moved) in zip(
                expected, _captions(copy.to_cdxml()), strict=True
            ):
                assert label == other
                assert abs(offset - moved) < 1e-6


@pytest.mark.parametrize("case", ("STB1", "STB2", "Sdative"))
def test_overlapping_terminal_formulas_can_be_repaired_and_rolled_back(case):
    board = opened(case, "native")
    before = board.to_cdxml()
    with board.transaction() as tx:
        clean(board, case)
        preview = tx.flush().to_document().to_string()
        svg = ET.fromstring(board.to_svg(strict=True))
        assert len(svg.findall(".//*[@data-cdxml-tag='b']/{*}path")) == 5
        tx.rollback()
    assert board.to_cdxml() == before
    clean(board, case)
    assert board.to_cdxml() == preview


@pytest.mark.parametrize(
    ("stage", "bare", "expected"),
    [
        ("repeat-again", False, ("Below", "2 4")),
        ("native", True, ("Right", None)),
    ],
)
def test_hydrogen_rows_follow_both_ligand_bonds_and_rollback_together(stage, bare, expected):
    board = _bare(source("Schelate", stage)) if bare else opened("Schelate", stage)

    def orientation(xml):
        label = ET.fromstring(xml).findall("page/fragment/n")[5].find("t")
        assert label.findtext("s") == "NH2"
        return label.get("LabelAlignment"), label.get("LineStarts")

    original = board.to_cdxml()
    graph = _graph(board)
    assert orientation(original) != expected
    with board.transaction() as tx:
        clean(board, "Schelate")
        assert orientation(tx.flush().to_document().to_string()) == expected
        board.to_svg(strict=True)
        tx.rollback()
    assert board.to_cdxml() == original
    clean(board, "Schelate")
    assert _graph(board) == graph
    for copy in (board, board.rebuild()):
        xml = copy.to_cdxml()
        assert orientation(xml) == expected
        assert _graph(Canvas.from_string(xml, unit="pt")) == graph


@pytest.mark.parametrize(
    ("case", "index"), [("Sdative", 4), ("SOH1", 0), ("Soxo", 2), ("Schelate", 5)]
)
def test_manual_baseline_is_kept_when_the_bond_crosses_a_diagonal(case, index):
    root = ET.fromstring(source(case, "native"))
    text = root.findall("page/fragment/n")[index].find("t")
    for field in ("p", "BoundingBox"):
        values = [
            float(v) + (4 if i % 2 == 0 else 3) for i, v in enumerate(text.get(field).split())
        ]
        text.set(field, " ".join(map(str, values)))
    board = Canvas.from_string(ET.tostring(root), unit="pt")
    atom = board.find(Molecule)[0].atoms[index]
    manual = atom.label_offset
    clean(board, case)
    assert atom.label_offset == manual
    for copy in (board, board.rebuild()):
        back = Canvas.from_string(copy.to_cdxml(), unit="pt").find(Molecule)[0].atoms[index]
        assert back.label_offset == pytest.approx(manual, abs=1e-6)


@pytest.mark.parametrize("case", sorted(set(STRUCTURES) - METALS.keys()))
def test_project_bond_lengths_match_the_sheet_even_when_chemdraw_distorts_the_ring(case):
    def lengths(branch):
        mol = opened(case, branch).find(Molecule)[0]
        return [dist(b.start.page_position, b.end.page_position) for b in mol.bonds]

    target = float(ET.fromstring(source(case, "native")).get("BondLength"))
    plain, native, project = map(lengths, ("save", "native", "project"))
    assert max(abs(v - target) for v in plain) > 1
    assert max(abs(v - target) for v in project) < 0.01
    if case == "Sring":
        assert max(native) - min(native) > 10
    elif case in {"Soxo", "Svinyl"}:
        assert abs(native[0] - native[1]) < 0.01
    else:
        assert max(abs(v - target) for v in native) < 0.07
