"""A geometry edit has one effective state before the document is changed."""

from __future__ import annotations

from cdxml_om import Bond, BoundingBox, CDXMLDocument, Node, Point2D
from cdxml_om.geometry.coordinates.bindings import CELL, POSITION
from cdxml_om.geometry.operations import Composition, Selection, Transform
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.primitives import Vec
from cdxml_om.layout import Layout
from cdxml_om.layout.engine import on_geometry


def test_selection_and_graph_share_pending_points_cell_origins_and_invalidation():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table><page BoundsInParent="100 200 200 300"><fragment>'
        '<n id="1" p="10 20" NodeType="ExternalConnectionPoint"/><n id="2" p="55 20"/>'
        '<b id="3" B="1" E="2"/></fragment></page></table></page></CDXML>'
    )
    saved = doc.to_string()
    table = doc.pages[0].tables[0]
    cell = table.pages[0]
    node = doc.get(Node, 1)
    bond = doc.get(Bond, 3)
    layout = Layout()
    selection = Selection((node,), layout)
    line = Selection((bond,), layout)
    assert selection.bounds() == BoundingBox(10, 20, 10, 20)
    for x, y in ((40, 25), (60, 35), (10, 20)):
        layout.coords.set(node, POSITION, Point2D(x, y))
        layout.coords.set(cell, CELL, BoundingBox(x, 200, x + 100, 300))
        assert (
            layout.graph(node).points[node]
            == selection.pivot()
            == line.endpoint(False)
            == Vec(x, y)
        )
        assert selection.bounds() == BoundingBox(x, y, x, y)
        assert layout.page(table).resolve(table).cells[0].origin == Vec(x, 200)
        assert selection.space.origin == Point2D(x, 200)
    assert doc.to_string() == saved


def test_complete_edit_can_be_solved_without_any_primary_writes():
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 -1 40 1" LineWidth="2"><page><fragment BoundingBox="0 -1 40 1">'
        '<n id="1" p="0 0"/><n id="2" p="40 0"/><b id="3" B="1" E="2"/>'
        "</fragment></page></CDXML>"
    )
    fragment = doc.pages[0].fragments[0]
    original = doc.to_string()
    before = Layout()
    selection = Selection((fragment,), before)
    edit = Composition(selection).transform(Transform(destination=Vec(20, 30)))
    solved = on_geometry(edit, before)()
    assert doc.to_string() == original
    assert before.coords.anchor(fragment.nodes[0]) == Point2D(0, 0)
    assert solved.coords.anchor(fragment.nodes[0]) == Point2D(20, 30)
    assert solved.box(doc.root) == solved.box(fragment) == BoundingBox(20, 29, 60, 31)
    fragment.geometry.translate(20, 30)
    assert doc.root.bounding_box == fragment.bounding_box == solved.box(doc.root)


def test_single_node_frame_query_does_not_compute_unrelated_drawings(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0" Element="8"/></fragment>'
        '<arrow id="2" Head3D="20 20 0" Tail3D="0 20 0"/><t p="0 40"><s>x</s></t>'
        "</page></CDXML>"
    )
    node = doc.get(Node, 1)
    calls = []
    compute = PagePlan._compute

    def count(self, item):
        calls.append(item)
        return compute(self, item)

    monkeypatch.setattr(PagePlan, "_compute", count)
    assert node.geometry.bounds is not None
    assert calls == [node]


def test_second_preview_sees_only_the_latest_delta_even_when_it_undoes_a_previous_change():
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 50 20"><page>'
        '<t id="1" p="0 15" BoundingBox="0 0 10 20"><s>O</s></t>'
        '<t id="2" p="40 15" BoundingBox="40 0 50 20"><s>C</s></t>'
        "</page></CDXML>"
    )
    start = doc.to_string()
    left, right = doc.texts

    def translated(label, dx, previous):
        view = Selection((label,), previous)
        gesture = Composition(view).transform(Transform(destination=Vec(dx, 0)))
        assert gesture.owners() == [label]
        solved = on_geometry(gesture, previous)()
        assert solved is not None
        return solved

    first = translated(left, -20, Layout())
    second = translated(right, 30, first)
    third = translated(left, 20, second)
    final = translated(right, -30, third)
    assert first.coords.anchor(left) == Point2D(-20, 15)
    assert first.box(right) == right.bounding_box
    assert second.box(right) == BoundingBox(70, 0, 80, 20)
    assert second.box(left) == first.box(left) == BoundingBox(-20, 0, -10, 20)
    assert third.box(left) == left.bounding_box
    assert third.box(right) == second.box(right)
    assert list(final) == []
    assert doc.to_string() == start


def test_inherited_size_and_draft_switch_invalidate_existing_page_and_cell_plans():
    from cdxml_om.geometry.coordinates.bindings import BOX, LABEL_SIZE

    doc = CDXMLDocument.from_string(
        '<CDXML LabelSize="10"><page><table><page BoundsInParent="0 0 100 100"><fragment>'
        '<n id="1" p="10 10" Element="8"><t p="10 10"><s>O</s></t></n>'
        "</fragment></page></table></page></CDXML>"
    )
    node = doc.get(Node, 1)
    before = doc.to_string()
    layout = Layout()
    outer = layout.page(doc.pages[0])
    cell = layout.page(node)
    assert outer.style.draft and cell.style.draft
    assert cell.resolve(node).explicit[0][1].rows[0].spans[0].size == 10
    cell.layers()
    for size in (20.0, 13.0, 10.0):
        layout.coords.set(doc.root, LABEL_SIZE, size)
        assert cell.resolve(node).explicit[0][1].rows[0].spans[0].size == size
        assert cell.layers() == Layout(layout.coords).page(node).layers()
    layout.coords.set(doc.root, BOX, BoundingBox(0, 0, 100, 100))
    assert not outer.style.draft and not cell.style.draft
    layout.coords.set(doc.root, BOX, None)
    assert outer.style.draft and cell.style.draft
    assert list(layout) == []
    assert doc.to_string() == before


def test_generated_map_caption_uses_only_an_active_offset():
    from cdxml_om import PlasmidMap, PlasmidMarker
    from cdxml_om.geometry.coordinates.bindings import OFFSET

    for mode in ("absolute", "auto", "offset"):
        doc = CDXMLDocument.from_string(
            '<CDXML><page><plasmidmap NumberBasePairs="100" p="100 100" RingRadius="3276800">'
            f'<plasmidmarker id="2" Name="marker" Value="25" PositioningType="{mode}" '
            'PositioningOffset="10 -18"/></plasmidmap></page></CDXML>'
        )
        ring = doc.find(PlasmidMap)[0]
        marker = doc.get(PlasmidMarker, 2)
        layout = Layout()
        page = layout.page(ring)
        original = page.resolve(ring).parts[0].label.content.origin
        layout.coords.set(marker, OFFSET, Point2D(-5, 12))
        actual = page.resolve(ring).parts[0].label.content.origin
        if mode == "offset":
            assert original == Vec(110, 82)
            assert actual == Vec(95, 112)
        else:
            assert actual == original
        assert marker.positioning_offset == Point2D(10, -18)


def test_preview_carries_dimensions_and_modes_until_the_geometry_batch_is_written(monkeypatch):
    from cdxml_om import Border, Side
    from cdxml_om.geometry.coordinates import STORED
    from cdxml_om.geometry.coordinates.bindings import BORDER_SIDE, RUN_SIZE
    from cdxml_om.layout import Reflow

    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 150 120"><page>'
        '<t p="20 30" BoundingBox="18 17 43 32"><s size="10">Hello</s></t>'
        '<table><page BoundsInParent="50 0 150 120"><border Side="top" LineWidth="5"/>'
        "</page></table></page></CDXML>"
    )
    text = doc.texts[0]
    table = doc.pages[0].tables[0]
    cell = table.pages[0]
    border = doc.find(Border)[0]
    handle = doc.geometry(text, table)

    def snapshot(layout):
        frame = layout.page(table)
        return (
            layout.coords.anchor(text),
            layout.coords.rotation(text),
            layout.coords.get(text.runs[0], RUN_SIZE),
            layout.coords.get(border, BORDER_SIDE),
            layout.coords.cell(cell),
            frame.frame(text),
            frame.frame(table),
            layout.box(doc.root),
        )

    def stale(*_):
        raise AssertionError("an edit read the stored-only view")

    solve = Reflow.__call__
    previews = []

    def preview(self, *args):
        assert doc.to_string() == original
        result = solve(self, *args)
        previews.append(snapshot(result))
        assert doc.to_string() == original
        return result

    monkeypatch.setattr(STORED, "get", stale)
    monkeypatch.setattr(Reflow, "__call__", preview)
    for operation in (
        lambda: handle.rotate(90, origin=(0, 0)),
        lambda: handle.scale(1.5, origin=(0, 0)),
        lambda: setattr(text.runs[0], "size", 18.0),
        lambda: setattr(text, "rotation_angle", 45 * 65536),
        lambda: setattr(border, "side", Side.BOTTOM),
    ):
        original = doc.to_string()
        operation()
        assert not previews and doc.layout_pending
        doc.to_string()
        assert not doc.layout_pending
        assert previews.pop() == snapshot(Layout())
        assert not previews
    assert text.position == Point2D(-45, 30)
    assert cell.bounds_in_parent == BoundingBox(-180, 75, 0, 225)
    assert border.side is Side.BOTTOM
    assert text.runs[0].size == 18


def test_control_read_requires_no_drawing_resources(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("reading an atom's control should not resolve the page")

    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="13 40"/></fragment></page></CDXML>'
    )
    monkeypatch.setattr(PagePlan, "__init__", unexpected)
    atom = doc.get(Node, 1)
    assert atom.geometry.position == atom.geometry.absolute_position == Point2D(13, 40)
    assert atom.geometry.coordinates
