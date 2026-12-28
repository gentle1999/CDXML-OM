"""Bounds are derived from the affected ink and the saved parent frames."""

from __future__ import annotations

import pytest

from cdxml_om import BondOrder, BoundingBox, CDXMLDocument, Fragment, Point2D
from cdxml_om.geometry.structure.network import Network

LINE = (
    '<CDXML LineWidth="2" BoundingBox="0 -1 20 1"><page BoundingBox="0 0 300 300">'
    '<group BoundingBox="0 -1 20 1"><group><fragment id="1" BoundingBox="0 -1 20 1">'
    '<n id="2" p="0 0"/><n id="3" p="20 0"/><b id="4" B="2" E="3"/>'
    "</fragment></group></group></page></CDXML>"
)


def check_frames(doc, expected):
    outer = doc.pages[0].groups[0]
    assert (
        doc.find(Fragment)[0].bounding_box
        == outer.bounding_box
        == doc.root.bounding_box
        == expected
    )
    assert outer.groups[0].bounding_box is None
    assert doc.pages[0].bounding_box == BoundingBox(0, 0, 300, 300)


@pytest.mark.parametrize(
    "destination,expected",
    [
        ((-8.25, 0), BoundingBox(-8.25, -1, 20, 1)),
        ((20, -12), BoundingBox(19, -12, 21, 0)),
        ((20, 12), BoundingBox(19, 0, 21, 12)),
        ((0, 15), BoundingBox(-0.6, -0.8, 20.6, 15.8)),
        ((40, 0), BoundingBox(20, -1, 40, 1)),
        ((20, 0), BoundingBox(20, 0, 20, 0)),
    ],
)
def test_movement_in_any_direction_and_back(destination, expected) -> None:
    doc = CDXMLDocument.from_string(LINE)
    atom = doc.find(Fragment)[0].nodes[0]
    atom.position = destination
    check_frames(doc, expected)
    atom.position = Point2D(0, 0)
    check_frames(doc, BoundingBox(0, -1, 20, 1))


def test_order_pen_and_endpoint_edits_include_all_tracks() -> None:
    doc = CDXMLDocument.from_string(LINE)
    fragment = doc.find(Fragment)[0]
    bond = fragment.bonds[0]
    bond.order = BondOrder.DOUBLE
    check_frames(doc, BoundingBox(0, -3.5, 20, 3.5))
    bond.bond_spacing_abs = 6.0
    check_frames(doc, BoundingBox(0, -4, 20, 4))
    bond.order = BondOrder.TRIPLE
    check_frames(doc, BoundingBox(0, -7, 20, 7))
    bond.line_width = 1.0
    check_frames(doc, BoundingBox(0, -6.5, 20, 6.5))
    other = fragment.nodes.create(position=(0, 30))
    bond.end = other
    # The former endpoint is a lone carbon and now draws its own label.
    check_frames(doc, BoundingBox(-6.5, -4.9, 23.65, 30))
    assert ">C</tspan>" in doc.to_svg(strict=True)
    fragment.nodes.remove(fragment.nodes[1])
    check_frames(doc, BoundingBox(-6.5, 0, 6.5, 30))


def test_ordered_insert_and_remove_update_tight_frames() -> None:
    doc = CDXMLDocument.from_string(LINE)
    fragment = doc.find(Fragment)[0]
    extra = fragment.nodes.create(position=(25, 15))
    check_frames(doc, BoundingBox(0, -1, 28.65, 21.4))
    assert ">C</tspan>" in doc.to_svg(strict=True)
    bond = fragment.bonds.create(begin=fragment.nodes[1], end=extra)
    check_frames(doc, BoundingBox(0, -1, 25.95, 15.32))
    assert ">C</tspan>" not in doc.to_svg(strict=True)
    doc.delete(bond)
    check_frames(doc, BoundingBox(0, -1, 28.65, 21.4))
    assert ">C</tspan>" in doc.to_svg(strict=True)
    fragment.nodes.remove(extra)
    check_frames(doc, BoundingBox(0, -1, 20, 1))


def test_unmoved_siblings_constrain_each_edge_but_not_the_physical_sheet() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 40 30"><page BoundingBox="-20 -20 400 400">'
        '<embeddedobject id="7" BoundingBox="0 0 25 18"/>'
        '<graphic id="8" BoundingBox="40 30 10 5"/>'
        '<t Visible="no" BoundingBox="-100 -100 150 150"><s>hide</s></t>'
        "</page></CDXML>"
    )
    image = doc.pages[0].embedded_objects[0]
    image.bounding_box = (20, 22, 45, 40)
    assert doc.root.bounding_box == BoundingBox(10, 5, 45, 40)
    doc.delete(image)
    assert doc.root.bounding_box == BoundingBox(10, 5, 40, 30)
    assert doc.pages[0].bounding_box == BoundingBox(-20, -20, 400, 400)


def test_fixed_margins_and_positioned_sheet_do_not_become_content_bounds() -> None:
    doc = CDXMLDocument.from_string(
        LINE.replace('BoundingBox="0 -1 20 1"', 'BoundingBox="-100 -30 50 25"', 1)
    )
    frag = doc.find(Fragment)[0]
    frag.nodes[1].position = (40, 0)
    assert frag.bounding_box == BoundingBox(0, -1, 40, 1)
    assert doc.root.bounding_box == BoundingBox(-100, -30, 50, 25)
    doc.delete(frag)
    assert doc.root.bounding_box == BoundingBox(-100, -30, 50, 25)


def test_only_the_edited_sheet_graph_is_built_once_per_pass(monkeypatch) -> None:
    doc = CDXMLDocument.from_string(
        LINE.replace("</page>", '<fragment id="5" BoundingBox="5 0 6 1"/></page>')
    )
    fragment = doc.find(Fragment)[0]
    original = Network.add_node
    calls = []

    def counted(graph, node, style=None):
        calls.append((graph, node))
        return original(graph, node, style)

    monkeypatch.setattr(Network, "add_node", counted)
    fragment.nodes[0].color = 2
    assert not calls
    fragment.nodes[0].position = (-4, 0)
    check_frames(doc, BoundingBox(-4, -1, 20, 1))
    assert [n for _, n in calls] == [*fragment.nodes, fragment.nodes[0]]
    assert len({g for g, _ in calls}) == 2
    assert calls[0][0] is calls[1][0]
    assert calls[2][0].points[fragment.nodes[1]] is calls[0][0].points[fragment.nodes[1]]


def test_spare_edges_can_grow_and_then_recover_their_original_precision() -> None:
    doc = CDXMLDocument.from_string(
        LINE.replace('BoundingBox="0 -1 20 1"', 'BoundingBox="-002.0 -10 20.08 15.000"')
        .replace('p="0 0"', 'p="0.0 0.0"')
        .replace('p="20 0"', 'p="20.0 0.0"')
    )
    initial = doc.to_string()
    a, b = doc.find(Fragment)[0].nodes
    b.position = (20.05, 0)
    check_frames(doc, BoundingBox(-2, -10, 20.08, 15))
    b.position = (40.375, 0)
    check_frames(doc, BoundingBox(-2, -10, 40.38, 15))
    a.position = (-9.5, 0)
    check_frames(doc, BoundingBox(-9.5, -10, 40.38, 15))
    a.position = (0, 0)
    b.position = (20, 0)
    check_frames(doc, BoundingBox(-2, -10, 20.08, 15))
    assert doc.to_string() == initial


def test_manual_frame_assignment_supersedes_the_original_margin():
    doc = CDXMLDocument.from_string(LINE.replace("0 -1 20 1", "0 -1 24 1", 1))
    end = doc.find(Fragment)[0].nodes[1]
    end.position = (40, 0)
    assert doc.root.bounding_box.right == 40
    doc.root.bounding_box = (-10, -10, 48, 10)
    end.position = (20, 0)
    assert doc.root.bounding_box == BoundingBox(-10, -10, 48, 10)
    end.position = (53, 0)
    assert doc.root.bounding_box == BoundingBox(-10, -10, 53, 10)
    end.position = (20, 0)
    assert doc.root.bounding_box == BoundingBox(-10, -10, 48, 10)


@pytest.mark.parametrize("manual", [True, False])
def test_manual_changes_and_reindex_start_a_new_frame_reference(manual):
    doc = CDXMLDocument.from_string(LINE.replace("0 -1 20 1", "0 -1 24 1", 1))
    end = doc.find(Fragment)[0].nodes[1]
    end.position = (40, 0)
    if manual:
        doc.auto_layout = False
        end.position = (35, 0)
        doc.auto_layout = True
    else:
        end.raw_element.set("p", "35 0")
        doc.reindex()
    assert doc.root.bounding_box.right == 40
    end.position = (20, 0)
    assert doc.root.bounding_box.right == 40


def test_frame_with_no_initial_ink_expands_for_a_new_drawing_and_recovers_on_removal():
    doc = CDXMLDocument.from_string('<CDXML BoundingBox="0 0 80 90"><page/></CDXML>')
    before = doc.to_string()
    note = doc.pages[0].texts.create(position=(99, 120), bounding_box=(99, 110, 130, 120))
    assert doc.root.bounding_box == BoundingBox(0, 0, 130, 120)
    doc.delete(note)
    assert doc.to_string() == before
