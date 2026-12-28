"""Visible logical neighbours control formula placement across native storage frames."""

from xml.etree import ElementTree as ET

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Bond, CDXMLDocument, Graphic, Node
from cdxml_om.canvas import Canvas
from cdxml_om.geometry.visibility import visible


def _variants(board):
    projected = board.layout()
    rebuilt = board.rebuild()
    opened = Canvas.from_document(projected.to_document(), unit="pt")
    reference = svg_without_cdxml_ids(projected.to_svg())
    for drawing in projected, rebuilt, opened.layout(), opened.rebuild():
        doc = drawing.to_document()
        assert doc.validate().is_valid
        assert svg_without_cdxml_ids(drawing.to_svg()) == reference
        yield doc


@pytest.mark.parametrize("action", ["shift", "quarter", "half"])
@pytest.mark.parametrize("state", ["visible", "hidden", "replaced", "hidden-target"])
def test_only_a_visible_terminal_contact_moves_an_explicit_hydrogen_label(action, state):
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 400 350"><fragment id="2">'
        '<n id="3" p="45 50" Element="8" NumHydrogens="1" NeedsClean="yes">'
        '<t id="4" p="41 54" BoundingBox="41 44 56 56" Justification="Left">'
        '<s size="10">OH</s></t></n><n id="5" p="95 50"/><b id="6" B="3" E="5"/>'
        '</fragment><graphic id="7" GraphicType="Rectangle" BoundingBox="140 90 185 135"/>'
        "</page></CDXML>"
    )
    if state == "hidden":
        doc.get(6).visible = False
    elif state in ("replaced", "hidden-target"):
        doc.get(6).superseded_by = doc.get(7)
        doc.get(7).visible = state != "hidden-target"
    board = Canvas.from_document(doc, unit="pt")
    if action == "shift":
        board.get(3).translate(50, 40)
    else:
        board.get(2).rotate(90 if action == "quarter" else 180, origin=(45, 50))
    active = state in ("visible", "hidden-target")
    for candidate in _variants(board):
        (edge,) = candidate.find(Bond)
        (alternative,) = candidate.find(Graphic)
        assert visible(edge) is active
        if state in ("replaced", "hidden-target"):
            assert edge.superseded_by is alternative
        oxygen = next(n for n in candidate.find(Node) if n.element == 8)
        text = oxygen.texts[0]
        # The original offset is preserved when the bond does not participate.
        dx = {"shift": -7.61, "quarter": -0.25, "half": 3.5}[action] if active else -4
        assert text.position.x - oxygen.position.x == pytest.approx(dx)
        assert text.position.y - oxygen.position.y == pytest.approx(4)


def _split_graph(symbol, state, storage):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=320, height=170)
    group = page.group()
    first = group.molecule()
    atom = first.atom(symbol, at=(35, 50))
    target = first.atom("C", at=(35, 96))
    edge = first.bond(atom, target)
    group.molecule()
    rectangle = page.rectangle(at=(130, 85), size=(65, 55))
    doc = canvas.to_document()
    edge_id = canvas.object_id(edge)
    if state == "hidden":
        doc.get(edge_id).visible = False
    if state == "replaced":
        doc.get(edge_id).superseded_by = doc.get(canvas.object_id(rectangle))

    # Simulate an external editor splitting the molecule and retaining the
    # authored vertical prefix. Every identifier came from the same registry.
    root = ET.fromstring(doc.to_string())
    frame = root.find("page/group")
    source, destination = frame.findall("fragment")
    other = source.findall("n")[1]
    source.remove(other)
    destination.append(other)
    link = source.find("b")
    source.remove(link)
    {"group": frame, "source": source, "destination": destination}[storage].append(link)
    opened = Canvas.from_string(ET.tostring(root), unit="pt")
    return opened, canvas.object_id(group), edge_id


@pytest.mark.parametrize("symbol", ["C", "N", "iPr"])
@pytest.mark.parametrize("state", ["visible", "hidden", "replaced"])
@pytest.mark.parametrize("storage", ["group", "source", "destination"])
def test_spanning_edges_preserve_contacts_and_attachment_geometry(symbol, state, storage):
    board, group_id, edge_id = _split_graph(symbol, state, storage)
    before = svg_without_cdxml_ids(board.layout().to_svg())
    assert svg_without_cdxml_ids(board.rebuild().to_svg()) == before
    board.get(group_id).scale(1.2)
    for candidate in _variants(board):
        (link,) = (b for b in candidate.find(Bond) if b.begin.parent is not b.end.parent)
        assert visible(link) is (state == "visible")
        assert link.begin.position.y < link.end.position.y
        if state == "replaced":
            assert link.superseded_by is candidate.find(Graphic)[0]
        if storage == "group":
            assert link.parent is link.begin.parent.parent
        else:
            host = link.begin if storage == "source" else link.end
            assert link.parent is host.parent
    edge = board.get(edge_id)
    assert edge in edge.start.molecule.incident(edge.start)
    assert edge in edge.end.molecule.incident(edge.end)
    if symbol == "iPr":
        assert (edge.start.label_offset is None) is (state == "visible")
