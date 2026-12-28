"""Diagram-only residue chains, native attachments, and explicit reflow."""

from itertools import pairwise
from math import dist
from xml.etree import ElementTree as ET

import pytest

from cdxml_om import Marker, Point3D, SequenceType
from cdxml_om.canvas import Canvas, Molecule, StyleSheet


def _positions(m):
    return [complex(*a.position) for a in m.atoms]


def _check(board, m, labels):
    assert [a.symbol for a in m.atoms] == list(labels)
    assert [(b.start, b.end) for b in m.bonds] == list(pairwise(m.atoms))
    board.to_svg(strict=True)
    for xml in (board.to_cdxml(), board.rebuild().to_cdxml()):
        copy = Canvas.from_string(xml, unit=board.unit)
        assert copy.to_document().validate().is_valid
        (back,) = copy.find(Molecule)
        assert back.spec.sequence is m.spec.sequence
        assert _positions(back) == pytest.approx(_positions(m), abs=1e-7)
        assert [a.symbol for a in back.atoms] == list(labels)
        assert [(b.start, b.end) for b in back.bonds] == list(pairwise(back.atoms))
        copy.to_svg(strict=True)


@pytest.mark.parametrize(
    ("kind", "sequence"),
    [
        ("DNA", "ACGTACGTA"),
        (SequenceType.RNA, "ACGUACGUA"),
        ("Peptide1", "GASGASGAS"),
        ("Peptide3", ("Gly", "Ala", "Ser") * 3),
        ("Biopolymer", ("X1", "X2", "X3") * 3),
    ],
)
@pytest.mark.parametrize("unit", ["pt", "cm"])
def test_default_sequence_layout_uses_block_gaps_and_return_paths(kind, sequence, unit):
    board = Canvas(unit=unit, stylesheet=StyleSheet(bond_length=16, label_size=11))
    page = board.add_page(width=500, height=300)
    group = page.group(at=(135, 85))
    m = group.biopolymer_from_sequence(
        sequence, kind=kind, residues_per_line=4, residues_per_block=2
    )
    points = _positions(m)
    assert points[0].real < points[1].real < points[2].real < points[3].real
    assert points[4].real < points[5].real < points[6].real < points[7].real
    assert points[0].real == pytest.approx(points[4].real)
    assert points[4].real == pytest.approx(points[8].real)
    svg = ET.fromstring(board.to_svg(strict=True))
    paths = svg.findall(".//*[@data-cdxml-tag='b']/{*}path")
    assert [p.get("d").count("L") for p in paths] == [5, 5]
    assert points[3].imag < points[4].imag < points[8].imag
    assert abs(points[2] - points[1]) > abs(points[1] - points[0])
    assert (min(p.real for p in points) + max(p.real for p in points)) == pytest.approx(0)
    group.rotate(20)
    group.scale(1.15)
    _check(board, m, sequence)


def test_open_does_not_reflow_and_explicit_cleanup_honors_document_settings_and_rollback():
    b = Canvas(unit="pt")
    m = b.add_page(width=500, height=260).biopolymer_from_sequence(
        "GlyAlaSerGlyAlaSer", kind="Peptide3", at=(240, 130), residues_per_line=3, clean_up=False
    )
    assert len({p.imag for p in _positions(m)}) == 1
    m.atoms[-1].translate(15, 9)
    doc = b.to_document()
    doc.root.residue_wrap_count = 3
    doc.root.residue_block_count = 2
    xml = doc.to_string()
    c = Canvas.from_document(doc, unit="pt")
    (m,) = c.find(Molecule)
    chosen = _positions(m)
    assert c.to_cdxml() == xml and chosen[-1].imag != chosen[0].imag
    ids = [c.object_id(t) for t in m.atoms + m.bonds]
    with c.transaction() as tx:
        c.clean_up_biopolymer(m)
        trial = _positions(m)
        assert trial[0].imag == trial[2].imag < trial[3].imag
        assert abs(trial[2] - trial[1]) > abs(trial[1] - trial[0])
        tx.flush()
        tx.rollback()
    assert c.to_cdxml() == xml and _positions(m) == chosen
    c.clean_up_biopolymer(m)
    assert _positions(m) == trial
    assert [c.object_id(t) for t in m.atoms + m.bonds] == ids
    snapshot = c.to_cdxml()
    c.clean_up_biopolymer(m)
    assert c.to_cdxml() == snapshot
    _check(c, m, ("Gly", "Ala", "Ser") * 2)


def test_native_termini_do_not_count_as_residues_or_depend_on_xml_order():
    board = Canvas(unit="pt")
    m = board.add_page(width=460, height=220).biopolymer_from_sequence(
        ("N", "X1", "X2", "X3", "X4", "C"), kind="Peptide", at=(220, 110)
    )
    tree = ET.fromstring(board.to_cdxml())
    graph = tree.find(".//fragment")
    nodes = graph.findall("n")
    for n in (nodes[0], nodes[-1]):
        n.set("ExternalConnectionType", "Terminus")
    # In native drawings the two caps can be the first two nodes.
    graph.remove(nodes[-1])
    graph.insert(1, nodes[-1])
    opened = Canvas.from_string(ET.tostring(tree), unit="pt")
    (m,) = opened.find(Molecule)
    opened.clean_up_biopolymer(m, residues_per_line=2)
    n, c, x1, x2, x3, x4 = _positions(m)
    assert n.imag == x1.imag == x2.imag < x3.imag == x4.imag == c.imag
    assert n.real < x1.real < x2.real and x3.real < x4.real < c.real
    assert x1.real == pytest.approx(x3.real)
    opened.to_svg(strict=True)


def test_cyclic_backbone_and_custom_label_connectivity_survive_layout():
    b = Canvas(unit="pt")
    m = b.add_page(width=300, height=250).biopolymer_from_sequence(
        ("X1", "X2", "X3", "X4", "X5"), kind=SequenceType.BIOPOLYMER, at=(150, 120)
    )
    m.bond(m.atoms[-1], m.atoms[0])
    b.clean_up_biopolymer(m, residues_per_line=2)
    lengths = [dist(x.start.position, x.end.position) for x in m.bonds]
    assert lengths == pytest.approx([lengths[0]] * len(lengths))
    assert b.to_document().validate().is_valid
    b.to_svg(strict=True)
    (back,) = Canvas.from_string(b.to_cdxml()).find(Molecule)
    assert back.spec.sequence is SequenceType.BIOPOLYMER and len(back.bonds) == 5


@pytest.mark.parametrize("invalid", [0, -1, 1.5, True])
def test_reject_invalid_counts_without_adding_children(invalid):
    b = Canvas(unit="pt")
    page = b.add_page(width=480, height=280)
    old = b.to_cdxml()
    with pytest.raises(ValueError, match="positive"):
        page.biopolymer_from_sequence("AC", kind="DNA", residues_per_block=invalid)
    assert b.to_cdxml() == old and not page.children


def test_reject_ambiguous_sequences_instead_of_folding_ordinary_atoms():
    board = Canvas(unit="pt")
    page = board.add_page(width=350, height=200)
    with pytest.raises(ValueError):
        page.biopolymer_from_sequence("AC", kind="Unknown")
    with pytest.raises(ValueError):
        page.biopolymer_from_sequence((), kind="DNA")
    with pytest.raises(ValueError):
        page.biopolymer_from_sequence("XY", kind="Peptide3")
    with pytest.raises(ValueError):
        page.biopolymer_from_sequence(["X", 2], kind="Biopolymer")
    with pytest.raises(ValueError, match="ordered"):
        page.biopolymer_from_sequence({"A", "C"}, kind="DNA")
    with pytest.raises(TypeError, match="clean_up"):
        page.biopolymer_from_sequence("AC", kind="DNA", clean_up="false")
    assert not page.children
    m = page.biopolymer_from_sequence("ACGT", kind="DNA")
    m.bond(m.atoms[1], m.atoms[3])
    before = board.to_cdxml()
    with pytest.raises(ValueError, match="branched"):
        board.clean_up_biopolymer(m)
    assert board.to_cdxml() == before
    raw = Canvas.from_string(
        '<CDXML><page><fragment SequenceType="Peptide3"><n p="10 10" id="2"/>'
        '<n p="20 10" id="3"/><b B="2" E="3"/></fragment></page></CDXML>'
    )
    original = raw.to_cdxml()
    with pytest.raises(ValueError, match="expanded"):
        raw.clean_up_biopolymer(raw.find(Molecule)[0])
    assert raw.to_cdxml() == original


def test_new_sequence_uses_the_same_block_and_wrap_defaults_in_an_open_document():
    b = Canvas.from_string(
        '<CDXML ResidueWrapCount="3" ResidueBlockCount="02"><page BoundingBox="0 0 500 220"/>'
        "</CDXML>",
        unit="pt",
    )
    m = b.pages[0].biopolymer_from_sequence("GlySerGlySer", kind="peptide3", at=(240, 90))
    assert [a.symbol for a in m.atoms] == ["Gly", "Ser"] * 2
    a, b1, c, d = _positions(m)
    assert abs(b1 - a) < abs(c - b1)
    assert a.imag == c.imag < d.imag
    assert 'ResidueBlockCount="02"' in b.to_cdxml()


def test_template_and_reloaded_styles_count_blocks_in_backbone_order(tmp_path):
    template = tmp_path / "sequence.cdxml"
    template.write_text(
        '<CDXML ResidueWrapCount="5" ResidueBlockCount="2"><page/></CDXML>', encoding="utf-8"
    )
    board = Canvas.from_stylesheet(template, unit="pt")
    sheet = board.stylesheet
    assert sheet.residue_wrap_count == 5 and sheet.residue_block_count == 2
    assert not board.pages
    page = board.add_page(width=300, height=240)
    m = page.biopolymer_from_sequence("ACGTACGTACG", kind="DNA", at=(150, 120))
    p = _positions(m)
    assert p[0].real == pytest.approx(p[5].real)
    assert p[5].real == pytest.approx(p[10].real)
    for row in (p[:5], p[5:10]):
        gaps = [(y - x).real for x, y in pairwise(row)]
        assert 0 < gaps[0] < gaps[1] and 0 < gaps[2] < gaps[3]
    assert StyleSheet.from_string(board.to_cdxml()) == sheet
    _check(board, m, "ACGTACGTACG")


@pytest.mark.parametrize("zoom", [1.0, 1.6])
def test_default_residue_count_also_fits_the_page_and_an_explicit_override_wins(zoom):
    board = Canvas(unit="pt", stylesheet=StyleSheet(residue_wrap_count=40, residue_block_count=2))
    page = board.add_page(width=160, height=450)
    g = page.group(at=(80, 225))
    g.scale(zoom)
    m = g.biopolymer_from_sequence("GlyAlaSer" * 3, kind="Peptide3")
    assert len({round(p.imag, 6) for p in _positions(m)}) > 1
    assert all(15 <= a.page_position[0] <= 145 for a in m.atoms)
    board.clean_up_biopolymer(m, residues_per_line=9)
    assert len({round(p.imag, 6) for p in _positions(m)}) == 1


@pytest.mark.parametrize("field", ["residue_block_count", "residue_wrap_count"])
def test_sheet_rejects_invalid_counts_but_an_open_document_retains_them(field):
    with pytest.raises(ValueError, match="positive"):
        StyleSheet(**{field: False})
    key = "".join(word.title() for word in field.split("_"))
    doc = Canvas.from_string(f'<CDXML {key}="0"><page/></CDXML>')
    assert getattr(doc.stylesheet, field) is None
    assert f'{key}="0"' in doc.to_cdxml()


def test_rebuilding_a_reflowed_chain_preserves_arrows_on_neighboring_native_markers():
    board = Canvas(unit="pt")
    board.add_page(width=360, height=240).biopolymer_from_sequence(
        "ABCD", kind="Peptide1", at=(120, 120), clean_up=False
    )
    # Real ChemDraw documents can include a gel marker alongside the diagram.
    graphic = (
        '<gepplate id="120"><geplane id="121"><gepband id="122">'
        '<marker id="123" Name="Band"><t id="124" p="10 12"><s>X</s></t>'
        '<arrow id="125" Tail3D="10 20 0" Head3D="35 20 0"/>'
        "</marker></gepband></geplane></gepplate>"
    )
    xml = board.to_cdxml().replace("</page>", graphic + "</page>")
    opened = Canvas.from_string(xml, unit="pt")
    assert opened.to_cdxml() == xml
    opened.clean_up_biopolymer(opened.find(Molecule)[0], residues_per_line=2)
    for doc in (opened.to_document(), opened.rebuild().to_document()):
        (marker,) = doc.find(Marker)
        (arrow,) = marker.arrows
        assert arrow.tail_3d == Point3D(10, 20, 0)
        assert arrow.head_3d == Point3D(35, 20, 0)
        assert marker.name == "Band"
        assert doc.validate().is_valid
