"""A page has a single visible graph, regardless of the owners of its bonds."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import COLLECTED, NS, SAVED, by_id, coords

from cdxml_om import (
    Arrow,
    Bond,
    BoundingBox,
    CDXMLDocument,
    EmbeddedObject,
    Fragment,
    GraphicType,
    Group,
    Node,
    PlasmidMap,
    Point2D,
    Point3D,
    Table,
    Text,
    TLCSpot,
)
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.page.measure import extent
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout import Layout, measure_fragment
from cdxml_om.svg import SVGRenderError, render_page


def test_h02_group_hydrogen_bond_uses_both_labels_and_the_group_owns_its_ink(monkeypatch):
    doc = CDXMLDocument.from_file(COLLECTED.parent / "controls/saved/H02.cdxml")
    first, second = doc.find(Fragment)
    fragments = first.bounding_box, second.bounding_box
    bond = doc.get(Bond, 10)
    group = doc.get(Group, 11)
    calls = []
    original = Network.connect

    def record(graph, item, style):
        calls.append((graph, item))
        return original(graph, item, style)

    monkeypatch.setattr(Network, "connect", record)
    bond.line_width = 16
    assert doc.layout_pending and not calls
    page = doc.pages[0]
    view = resolve_page(page)
    # The pen width changes joins and contact planes on the existing shafts.
    assert [item.id for _, item in calls] == [9, 10]
    assert len({graph for graph, _ in calls}) == 1
    assert tuple(view.connections) == tuple(doc.find(Bond))
    assert view.connections[bond] == (doc.get(Node, 5), doc.get(Node, 7))
    assert view[bond].container is group
    assert view.bounds == view[group].frame == group.bounding_box
    assert view[first].frame == first.bounding_box
    assert (first.bounding_box, second.bounding_box) == fragments
    assert doc.root.bounding_box == group.bounding_box == BoundingBox(182.89, 250.4, 278.89, 269.6)
    assert view[bond].ink.top == group.bounding_box.top
    assert view[bond].ink.bottom == group.bounding_box.bottom
    assert len(by_id(etree.fromstring(doc.to_svg(strict=True).encode()), 10)) > 0
    assert view is resolve_page(page)
    assert measure_fragment(first) == first.geometry.bounds
    assert [item.id for _, item in calls] == [9, 10]
    svg = doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert resolve_page(page) == view
    assert doc.to_svg(strict=True) == svg
    assert [item.id for _, item in calls] == [9, 10] * 2


def test_cell_and_abbreviation_are_distinct_networks_even_with_resolvable_ids():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 10"><fragment id="8">'
        '<n id="2" p="20 20"/></fragment></n></fragment>'
        '<table id="4"><page BoundsInParent="12 16 50 60"><fragment>'
        '<n id="3" p="0 0"/><n id="5" p="20 0"/><b id="6" B="3" E="5"/>'
        '<b id="7" B="1" E="5"/></fragment></page></table></page></CDXML>'
    )
    page = doc.pages[0]
    cell = doc.get(Table, 4).pages[0]
    view = resolve_page(page)
    assert not view.connections
    assert doc.get(Node, 2) not in view.items
    assert doc.get(Node, 3) not in view.items
    assert view[cell].anchor == Point2D(12, 16)
    child = view.cells[cell]
    assert child[doc.get(Node, 3)].anchor == Point2D(0, 0)
    assert list(child.connections) == [doc.get(Bond, 6)]
    assert child.issues == view.issues
    assert child.issues[0].source is doc.get(Bond, 7)
    assert "outside" in child.issues[0].message
    plan = Layout()
    assert plan.page(cell) is plan.page(page).cell(cell)
    inner = doc.get(Fragment, 8)
    assert set(plan.graph(inner).points) == {doc.get(Node, 2)}
    assert set(plan.graph(page).points) == {doc.get(Node, 1)}


def test_b40_replacing_an_image_depends_on_visibility_scope_and_cycles():
    doc = CDXMLDocument.from_file(SAVED / "B40.cdxml")
    page = doc.pages[0]
    image = doc.get(EmbeddedObject, 2)
    other = page.graphics.create(
        graphic_type=GraphicType.RECTANGLE, bounding_box=(300, 352, 332, 368)
    )
    image.superseded_by = other
    assert image not in resolve_page(page).items
    assert doc.root.bounding_box.left == 299.35
    assert "<image" not in doc.to_svg(strict=True)
    other.visible = False
    assert image in resolve_page(page).items
    assert doc.root.bounding_box.left == 254
    assert "<image" in doc.to_svg(strict=True)
    other.visible = True
    other.superseded_by = image
    cycle = resolve_page(page)
    assert image in cycle.items and other in cycle.items
    assert {i.source for i in cycle.issues} == {image, other}
    assert [i.message for i in cycle.issues] == [i.message for i in render_page(page).issues]
    other.superseded_by = None
    second = doc.root.pages.create(bounding_box=(0, 0, 612, 792))
    image.superseded_by = second.graphics.create(
        graphic_type=GraphicType.RECTANGLE, bounding_box=(400, 352, 432, 368)
    )
    assert image in resolve_page(page).items
    assert "<image" in render_page(page, strict=True).svg
    assert doc.root.bounding_box.left == 254


def test_resolved_plasmid_positions_are_read_only_and_distinguish_leader_controls():
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-plasmid-map.cdxml")
    ring = doc.get(PlasmidMap, 37)
    text = ring.texts[0]
    circle = ring.graphics[0]
    arrow = doc.get(Arrow, 48)
    saved = text.position, circle.center_3d, arrow.bounding_box
    page = doc.pages[0]
    initial = resolve_page(page)
    original = doc.to_svg(strict=True)
    arrow.head_3d = (204.85, 97.58, 0)
    assert arrow.head_3d == Point3D(204.85, 97.58, 0)
    assert resolve_page(page)[arrow] == initial[arrow]
    assert doc.to_svg(strict=True) == original
    ring.position = (650, 198.5)
    before = doc.to_string()
    view = resolve_page(page)
    assert view[ring].anchor == view[circle].anchor == view[text].anchor == ring.position
    assert view[circle].controlled_by is ring and view[text].controlled_by is ring
    assert view[text].text_source is ring
    assert initial[text].anchor == saved[0]
    assert view[arrow].controlled_by is arrow.parent
    assert view[arrow].tail_source is arrow.parent.texts[0]
    assert (text.position, circle.center_3d, arrow.bounding_box) == saved
    line = by_id(etree.fromstring(doc.to_svg(strict=True).encode()), 48).find(NS + "line")
    head, tail = view[arrow].head, view[arrow].tail
    assert coords(line) == pytest.approx((head.x, head.y, tail.x, tail.y), abs=1e-5)
    assert view[arrow].head != initial[arrow].head
    with pytest.raises(TypeError):
        view.items[text] = view[circle]
    with pytest.raises(FrozenInstanceError):
        view[text].anchor = None
    assert before == doc.to_string()


def test_resolved_tlc_title_distinguishes_stored_text_from_derived_content():
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    spot = doc.get(TLCSpot, 41)
    tag = spot.object_tags[0]
    text = tag.texts[0]
    spot.rf = 0.75
    view = resolve_page(doc.pages[0])
    assert view[text] == view[tag]
    assert view[text].controlled_by is spot and view[text].text_source is spot
    assert text.plain_text == "Rf = 0.59" and view[text].text == "Rf = 0.75"
    label = by_id(etree.fromstring(doc.to_svg(strict=True).encode()), tag.id).find(NS + "text")
    assert view[text].anchor.x == pytest.approx(float(label.get("x")), abs=1e-5)
    assert view[text].anchor.y == pytest.approx(float(label.get("y")), abs=1e-5)
    assert view[text].text == "".join(label.itertext())


@pytest.mark.parametrize("gap", [1.59, 1.0])
def test_default_clearance_can_shrink_but_an_explicit_impossible_gap_is_reported(gap):
    doc = CDXMLDocument.from_file(FIXTURES / "chemdraw/manual/molecules/mol-isotope-13c.cdxml")
    doc.get(Node, 14639).position = (318.5, 105.6)
    page = doc.pages[0]
    bond = doc.get(Bond, 14645)
    view = resolve_page(page)
    assert len(view.connections) == 6 and set(view.connections) <= set(view.items)
    assert not view.issues and not doc.validate().errors
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert len(svg.findall(".//" + NS + "g[@data-cdxml-tag='b']")) == 6
    x, y, _, _ = coords(by_id(svg, 14645).find(NS + "line"))
    # Measure to the actual node. The stroke extends farther to cover the seam.
    vertex = Vec.of(bond.end.position)
    assert (Vec(x, y) - vertex).length == pytest.approx(doc.root.line_width / 2, abs=0.0001)
    # At 1 pt the overdraw alone would still be a positive-length SVG line.
    bond.margin_width = gap
    blocked = resolve_page(page)
    assert bond in blocked.connections and bond not in blocked.items
    assert blocked.issues[0].source is bond
    assert "no space" in blocked.issues[0].message
    layout = Layout()
    extent(bond.parent, layout)
    assert layout.issues == blocked.issues
    assert render_page(page).issues[0].message == blocked.issues[0].message
    with pytest.raises(SVGRenderError):
        doc.to_svg(strict=True)


def test_pending_label_motion_invalidates_a_resolved_contact_without_rebuilding_the_graph():
    doc = CDXMLDocument.from_file(SAVED / "B01.cdxml")
    text = doc.get(Node, 14637).texts[0]
    bond = doc.get(Bond, 14642)
    layout = Layout()
    page = layout.page(text)
    network = page.graph
    old = page.resolve(bond)
    saved = doc.to_string()
    layout.translate(text, Vec(0, 2))
    assert page.graph is network
    assert page.resolve(bond) != old
    assert doc.to_string() == saved
    assert measure_fragment(bond.parent) == extent(bond.parent, Layout())


def test_parent_measured_cell_observes_pending_text_motion_on_its_first_direct_lookup():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table id="1"><page BoundsInParent="20 40 70 90">'
        '<t p="10 10" id="3"><s>A</s></t></page></table></page></CDXML>'
    )
    text = doc.get(Text, 3)
    cell = doc.get(Table, 1).pages[0]
    layout = Layout()
    outer = layout.page(doc.pages[0])
    outer.layers()
    child = outer.cells[cell]
    before = child.layers()
    layout.translate(text, Vec(3, 4))
    assert layout.page(text) is child
    assert child.layers() != before
    assert child.resolve(text).rows[0].origin == Vec(13, 14)
    assert text.position == Point2D(10, 10)


def test_pending_label_width_repositions_a_second_glyph_attachment_and_its_strokes():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="3 10" Element="26">'
        '<t p="0 14" LabelAlignment="Left" BoundingBox="0 6 12 16"><s>Fe</s></t></n>'
        '<n id="2" p="9 30"/><b id="3" B="1" E="2" BeginAttach="1"/>'
        "</fragment></page></CDXML>"
    )
    label = doc.get(Node, 1).texts[0]
    bond = doc.get(Bond, 3)
    layout = Layout()
    plan = layout.page(bond)
    original = plan.layers()
    assert plan.graph.edges[bond].a == Vec(9, 10)
    wider = BoundingBox(0, 6, 20, 16)
    layout.resize(label, wider)
    assert plan.graph.edges[bond].a == Vec(13, 10)
    fresh = Layout()
    fresh.resize(label, wider)
    assert plan.layers() == fresh.page(bond).layers()
    assert plan.resolve(bond) is not None
    layout.resize(label, label.bounding_box)
    assert plan.layers() == original
    label.visible = False
    assert Layout().graph(bond).edges[bond].a == Vec(3, 10)
