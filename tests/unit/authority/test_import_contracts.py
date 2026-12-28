"""Independent target behavior. Run from the project root with pytest -p no:cacheprovider."""

from __future__ import annotations

from dataclasses import astuple
from xml.etree import ElementTree as ET

import pytest
from tests.exports import marked_cdxml
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Bond, Canvas, Stroke, Text


def _board(body):
    xml = f'<CDXML><page id="1" BoundingBox="0 0 200 200">{body}</page></CDXML>'
    document = CDXMLDocument.from_string(xml)
    assert not document.validate().errors
    board = Canvas.from_string(xml, unit="pt")
    assert board.to_cdxml() == marked_cdxml(document)
    assert 'data-cdxml-id="5"' in board.to_svg()
    return board


@pytest.mark.parametrize(
    ("entry", "name", "node", "sign"),
    [
        ("canvas", "mol-salt-multi-fragment", 14630, 14632),
        ("native", "mol-formal-charge-zwitterion", 14633, 14640),
    ],
)
def test_explicit_charge_symbol_keeps_its_offset_when_its_atom_moves(entry, name, node, sign):
    path = FIXTURES / f"chemdraw/manual/molecules/{name}.cdxml"
    initial = CDXMLDocument.from_file(path)
    assert not initial.validate().errors
    marker = initial.get(sign)
    assert any(
        r.source.parent is marker and r.source.attribute_id == "Charge"
        for r in initial.references_to(initial.get(node))
    )
    old = astuple(marker.bounding_box)
    point = initial.get(node).position
    if entry == "canvas":
        board = Canvas.from_file(path, unit="pt")
        board.get(node).translate(30, 15)
        result = board.to_document()
    else:
        result = CDXMLDocument.from_file(path)
        result.get(node).geometry.translate(30, 15)
    assert not result.validate().errors
    assert astuple(result.get(node).position) == pytest.approx((point.x + 30, point.y + 15))
    reopened = CDXMLDocument.from_string(result.to_string())
    assert reopened.to_svg() == result.to_svg()
    for doc in (result, reopened):
        after = astuple(doc.get(sign).bounding_box)
        assert tuple(y - x for x, y in zip(old, after, strict=True)) == pytest.approx(
            (30, 15, 30, 15)
        )


@pytest.mark.parametrize(
    ("child", "kind"),
    [
        ('<t id="5" p="30 40"><s>Sample</s></t>', Text),
        ('<graphic id="5" GraphicType="Line" BoundingBox="10 20 80 90"/>', Stroke),
    ],
)
def test_locatable_fragment_members_recover_the_same_tools_as_group_members(child, kind):
    group = _board(f'<group id="2">{child}</group>')
    assert isinstance(group.get(5), kind)
    board = _board(f'<fragment id="2"><n id="3" p="20 20"/>{child}</fragment>')
    member = board.get(5)
    assert isinstance(member, kind)
    assert member in board.find(kind)
    x, y = member.page_position
    member.translate(10, 2)
    reloaded = Canvas.from_string(board.to_cdxml(), unit="pt")
    assert reloaded.get(5).page_position == pytest.approx((x + 10, y + 2))
    assert reloaded.to_svg() == board.to_svg()


def _crossing(owner, *, vertical=True, dash=False):
    width = ' Display="Dash" LineWidth="1.3"' if dash else ""
    edge = f'<b id="5" B="3" E="4"{width}/>'
    a = '<n id="3" p="40 20"/>'
    b = '<n id="4" p="40 80"/>' if vertical else '<n id="4" p="100 20"/>'
    one = f'<fragment id="2">{a}{edge if owner == "first" else ""}</fragment>'
    two = f'<fragment id="6">{b}{edge if owner == "second" else ""}</fragment>'
    return _board(f'<group id="10">{one}{two}{edge if owner == "group" else ""}</group>')


@pytest.mark.parametrize("owner", ["first", "second"])
def test_cross_fragment_bond_is_indexed_at_both_ends_regardless_of_storage(owner):
    board = _crossing(owner)
    edge = board.get(5)
    assert isinstance(edge, Bond)
    assert board.find(Bond) == (edge,)
    assert (edge.start, edge.end) == (board.get(3), board.get(4))
    for atom in (edge.start, edge.end):
        assert atom.molecule.incident(atom) == (edge,)


def test_scaling_a_common_group_preserves_the_cross_fragment_bond_width_ratio():
    reference, subject = (_crossing(owner, dash=True) for owner in ("group", "first"))
    assert reference.to_svg() == subject.to_svg()
    for board in (reference, subject):
        board.get(10).scale(2, origin=(0, 0))
        native = board.to_document()
        assert not native.validate().errors
        assert astuple(native.get(3).position) == pytest.approx((80, 40))
        assert astuple(native.get(4).position) == pytest.approx((80, 160))
        assert native.get(5).line_width == pytest.approx(2.6)
    assert reference.to_svg() == subject.to_svg()


def test_cross_fragment_neighbor_controls_terminal_label_attachment():
    reference, subject = (_crossing(owner) for owner in ("group", "first"))
    assert reference.to_svg() == subject.to_svg()
    for board in (reference, subject):
        board.get(3).symbol = "tBu"
        assert not board.to_document().validate().errors
    expected = reference.to_document().get(3).texts[0].position
    actual = subject.to_document().get(3).texts[0].position
    assert astuple(actual) == pytest.approx(astuple(expected))
    assert reference.to_svg() == subject.to_svg()


def test_explicit_none_is_the_same_editable_arc_as_an_omitted_arrowhead():
    original = Canvas(unit="pt")
    original.add_page(width=100, height=100).arc((10, 10), (80, 10), sweep=90)
    xml = ET.fromstring(original.to_cdxml())
    native = xml.find(".//arrow")
    native.set("ArrowheadHead", "None")
    explicit = Canvas.from_string(ET.tostring(xml), unit="pt")
    assert not explicit.to_document().validate().errors
    assert explicit.to_svg() == original.to_svg()
    (a,), (b,) = original.find(Stroke), explicit.find(Stroke)
    assert a.kind == b.kind
    for part in (a, b):
        with pytest.raises(ValueError):
            part.sweep = 0
