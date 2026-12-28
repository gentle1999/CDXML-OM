"""Actual ChemDraw controls for simultaneous Display, Display2 and Order fields."""

from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.unit.rdkit.coordination_cases import PERSPECTIVE

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import BondKind, BondStyle, Canvas, Molecule


def _control(name):
    with ZipFile(PERSPECTIVE) as archive:
        return archive.read(f"controls/{name}.cdxml")


def _svg(source):
    return ET.fromstring(CDXMLDocument.from_string(source).to_svg(strict=True))


def _arrows(source):
    # The first column has ordinary single bonds. The other two exercise
    # Display and Display2 on dative arrows at matching positions.
    document = ET.fromstring(source)
    svg = _svg(source)
    result = []
    for edge in document.iter("b"):
        if edge.get("Order") == "dative":
            group = svg.find(f".//*[@data-cdxml-id='{edge.get('id')}']")
            assert group.find("{*}line") is not None and group.find("{*}path") is not None
            result.append(tuple(ET.tostring(child) for child in group))
    return result


def _styles(source):
    return [(b.get("Display"), b.get("Display2")) for b in ET.fromstring(source).iter("b")]


def test_competing_wedges_preserve_native_fields_without_reversing_a_donor():
    source, saved = _control("in"), _control("out")
    assert b"ChemDraw 25.5.0.5789" in saved
    before, after = _styles(source), _styles(saved)
    assert len(before) == len(after) == 27
    assert before[6:9] == [("WedgeEnd", None), ("WedgeEnd", None), (None, "WedgeEnd")]
    assert after[6:9] == [("WedgeEnd", None), (None, None), (None, None)]
    assert sum(bool(a or b) for j, (a, b) in enumerate(before) if j % 3) == 16
    assert all((a, b) == (None, None) for j, (a, b) in enumerate(after) if j % 3)
    for data in (source, saved):
        board = Canvas.from_string(data)
        models = board.pages[0].find(Molecule)
        for j, m in enumerate(models):
            (edge,) = m.bonds
            if j % 3:
                assert edge.order is BondKind.DATIVE and edge.style is BondStyle.SOLID
                assert (edge.start.symbol, edge.end.symbol) == ("N", "Cu")
            elif j == 6:
                assert edge.style is BondStyle.WEDGE
                assert (edge.start.symbol, edge.end.symbol) == ("Cu", "N")
        assert _styles(board.to_cdxml()) == _styles(board.rebuild().to_cdxml()) == _styles(data)
    plain = ET.fromstring(source)
    for b in plain.findall(".//b[@Order='dative']"):
        b.attrib.pop("Display", None)
        b.attrib.pop("Display2", None)
    assert _arrows(source) == _arrows(ET.tostring(plain))


@pytest.mark.parametrize("style", ("wedge", "hashed-wedge", "wavy-wedge", "hollow-wedge"))
def test_cannot_request_an_invisible_wedge_when_drawing_an_arrow(style):
    board = Canvas()
    mol = board.add_page(width=10, height=12).molecule()
    n = mol.atom("N", at=(1, 2))
    cu = mol.atom("Cu", at=(2, 2))
    snapshot = board.to_cdxml()
    with pytest.raises(ValueError, match="wedge and a dative arrow"):
        mol.bond(n, cu, order="dative", style=style)
    assert not mol.bonds and board.to_cdxml() == snapshot
    assert mol.bond(n, cu, order="dative").end is cu


@pytest.mark.parametrize("series", ("normal", "dx"))
def test_label_side_changes_above_half_a_point_and_survives_saved_coordinate_rounding(series):
    source, saved = _control(f"{series}-in"), _control(f"{series}-out")
    labels = [f.find("n/t").get("LabelAlignment") for f in ET.fromstring(saved).iter("fragment")]
    assert set(labels) == {"Left", "Right"}
    for data in (source, saved):
        svg = _svg(data)
        for f, side in zip(ET.fromstring(data).iter("fragment"), labels, strict=True):
            node, neighbor = f.findall("n")
            if data is source:
                dx = float(neighbor.get("p").split()[0]) - float(node.get("p").split()[0])
                assert side == ("Right" if dx > 0.5 else "Left")
            group = svg.find(f".//*[@data-cdxml-id='{node.get('id')}']")
            text = group.find(".//{*}text")
            assert text.get("text-anchor") == ("end" if side == "Right" else "start")


def test_hydrogen_location_uses_the_angle_bisector_even_with_unequal_bond_lengths():
    source = _control("flanks-in")
    saved = _control("flanks-out")
    svg = _svg(source)
    expected = [f.find("n/t").get("LabelAlignment") for f in ET.fromstring(saved).iter("fragment")]
    assert set(expected) == {"Left", "Right", "Above", "Below"}
    for f, side in zip(ET.fromstring(source).iter("fragment"), expected, strict=True):
        group = svg.find(f".//*[@data-cdxml-id='{f.find('n').get('id')}']")
        rows = group.findall(".//{*}text")
        if side in ("Left", "Right"):
            (row,) = rows
            assert row.get("text-anchor") == ("start" if side == "Left" else "end")
        else:
            atom, suffix = rows
            assert (float(suffix.get("y")) < float(atom.get("y"))) == (side == "Above")
