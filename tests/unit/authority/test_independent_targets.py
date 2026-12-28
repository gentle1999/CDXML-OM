"""Target acceptance, not a replay of the current implementation's output.

The axes cases exercise the proposed unified semantics for explicitly authored
frames. Low-level CDXMLDocument currently documents a fresh edit frame.
"""

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.canvas import Canvas


def scene(kind, *, hidden=False):
    vertex = '<fragment><n id="31" p="10 20"/><b id="50" Visible="no" B="31" E="32"/></fragment>'
    peer = '<fragment><n id="32" p="30 20"/></fragment>'
    first, other = (vertex, peer) if kind == "cross_link" else ("", "")
    flag = "no" if hidden else "yes"
    d = CDXMLDocument.from_string(
        f'<CDXML><page>{first}<arrow id="1" Head3D="20 1 1" Tail3D="1 1 1"/></page>'
        f'<page>{other}<group id="5"><arrow Visible="{flag}" '
        'Head3D="30 10 0" Tail3D="4 2 0"/></group>'
        "</page></CDXML>"
    )
    assert not d.validate().issues
    d.to_svg(page=1, strict=True)
    d.to_svg(page=2, strict=True)
    return d


def request(d, kind):
    arrow = d.get(1)
    arrow.geometry.head = (30, 9)
    d.get(5).geometry.rotate(30)
    if kind == "root_window":
        d.root.window_position = (8, 10)
    if kind == "label_default":
        d.root.label_size = 18
    if kind == "note":
        arrow.annotations.create(keyword="memo", content="note")
    if kind == "unused_color":
        d.get_or_create_color(0.9, 0.8, 0.7)


@pytest.mark.parametrize(
    "kind", ["baseline", "root_window", "label_default", "cross_link", "note", "unused_color"]
)
def test_first_point_leaves_other_page_pending(kind):
    d = scene(kind)
    request(d, kind)
    assert d.get(1).geometry.head == Point2D(30, 9)
    assert d.layout_pending, "the unrelated second-page turn must remain queued"
    output = d.to_string()
    assert not d.validate().issues
    reopened = CDXMLDocument.from_string(output)
    assert reopened.to_svg(page=2, strict=True) == d.to_svg(page=2, strict=True)


@pytest.mark.parametrize(
    "kind", ["baseline", "root_window", "label_default", "cross_link", "note", "unused_color"]
)
def test_failed_turn_rolls_back_only_its_actual_dependencies(kind):
    d = scene(kind, hidden=True)
    request(d, kind)
    assert d.get(1).geometry.head == Point2D(30, 9)
    assert d.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        d.to_string()
    assert d.get(1).geometry.head == Point2D(30, 9)
    assert CDXMLDocument.from_string(d.to_string()).get(1).geometry.head == Point2D(30, 9)


def marked_molecule():
    c = Canvas(unit="pt")
    m = c.add_page(width=400, height=250).molecule(at=(100, 40))
    a = m.atom("C", at=(10, 20))
    m.bond(a, m.atom("C", at=(30, 20)))
    m.rotate(90)
    m.scale(2)
    xml = c.to_cdxml()
    assert "cdxml-om.local-cm" in xml
    assert not c.to_document().validate().issues
    return xml, c.object_id(m), c.object_id(a)


def test_om_uses_the_explicitly_authored_local_axes():
    xml, host_id, atom_id = marked_molecule()
    canvas = Canvas.from_string(xml, unit="pt")
    doc = CDXMLDocument.from_string(xml)
    native = doc.get(atom_id)
    axes = doc.get(host_id).geometry.local_space
    assert native.position == Point2D(60, 60)
    assert axes.origin == Point2D(100, 40)
    assert (axes.degrees, axes.factor) == (90, 2)
    assert canvas.get(atom_id).position == pytest.approx((10, 20))
    assert native.geometry.relative_position == Point2D(10, 20)


def test_same_relative_edit_reaches_the_same_sheet_point_after_reimport():
    xml, _, atom_id = marked_molecule()
    canvas = Canvas.from_string(xml, unit="pt")
    doc = CDXMLDocument.from_string(xml)
    canvas.get(atom_id).move_to((15, 20))
    doc.get(atom_id).geometry.relative_position = (15, 20)
    assert not doc.validate().issues
    assert not canvas.to_document().validate().issues
    assert canvas.get(atom_id).page_position == pytest.approx((60, 70))
    assert doc.get(atom_id).position == Point2D(60, 70)
    reopened = Canvas.from_document(doc, unit="pt")
    assert reopened.get(atom_id).position == pytest.approx((15, 20))
    assert reopened.to_svg() == canvas.to_svg()
