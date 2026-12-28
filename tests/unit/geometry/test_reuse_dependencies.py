"""Exercise warm, cold and partially observed dependencies across edit sequences."""

from __future__ import annotations

import pytest
from tests.unit.geometry.test_dependency_links import crossing
from tests.unit.geometry.test_incremental import ISLANDS
from tests.unit.geometry.test_reuse_controls import check_fresh, observe
from tests.unit.geometry.test_sparse_geometry import _guard

from cdxml_om import BondDisplay, BondOrder, CDXMLDocument
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.coordinates.bindings import POSITION
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.visibility import sheet


@pytest.mark.parametrize("indexed", [False, True])
def test_an_abbreviations_private_graph_owns_its_cache_and_retires_it(indexed):
    doc = CDXMLDocument.from_string(ISLANDS)
    session = doc._fields.layout
    drawing = session.model.drawing
    page, node = doc.pages[0], doc.get(1)
    initial = resolve_page(page)
    if not indexed:
        session._sources.invalidate()
    private = node.fragments.create()
    left = private.nodes.create(position=(0, 0))
    right = private.nodes.create(position=(30, 0))
    bond = private.bonds.create(begin=left, end=right)
    assert drawing.page(private).graph.edges[bond].b.x == 30
    extra = private.nodes.create(position=(50, 10))
    assert extra in drawing.page(private).graph.points
    assert resolve_page(page) is initial
    private.nodes.remove(extra)
    assert extra not in drawing.page(private).graph.points
    assert resolve_page(page) is initial
    node.fragments.remove(private)
    assert private not in drawing._plans
    assert resolve_page(page) is initial
    check_fresh(doc)


def test_replacing_run_content_keeps_other_projected_controls_and_links(monkeypatch):
    doc = CDXMLDocument.from_string(
        ISLANDS.replace("</page>", '<t id="17" p="20 90"><s>A</s></t></page>')
    )
    session = doc._fields.layout
    vertex = doc.get(4)
    vertex.position = (15, 55)
    doc.to_svg(strict=True)
    old = session.model.state.cached(vertex, POSITION)
    assert old is not None
    with monkeypatch.context() as hooks:
        hooks.setattr(
            session._sources, "refresh", lambda *a, **k: pytest.fail("reindexed a text change")
        )
        hooks.setattr(
            session.model.schedule,
            "topology_changed",
            lambda: pytest.fail("dropped unrelated graph dependencies"),
        )
        for value in ("AAA", "X", "XY"):
            doc.get(17).runs[0].content = value
            assert f">{value}</tspan>" in doc.to_svg(strict=True)
            assert session.model.state.cached(vertex, POSITION) is old
    check_fresh(doc)


@pytest.mark.parametrize("warm", [False, True])
def test_mixed_layout_passes_never_open_an_unrelated_sheet(warm, monkeypatch):
    xml = ISLANDS.replace(
        "</page>",
        '<t id="17" p="20 90"><s>A</s></t></page>'
        '<page><fragment><n id="30" p="5 7"/><n id="31" p="25 7"/>'
        '<b B="30" E="31"/></fragment></page>',
    )
    doc = CDXMLDocument.from_string(xml)
    drawing = doc._fields.layout.model.drawing
    page, other = doc.pages
    doc.to_svg(page=1, strict=True)
    stable = resolve_page(other) if warm else None
    second = drawing._plans.get(other)
    sibling, text = doc.get(5), doc.get(17)
    peer = drawing.page(page).resolve(sibling)
    actual = PagePlan._compute

    def count(plan, item):
        assert sheet(item) is page
        assert item is not sibling
        return actual(plan, item)

    with monkeypatch.context() as hooks:
        hooks.setattr(PagePlan, "_compute", count)
        for i in range(4):
            text.runs[0].size = 12 + i
            doc.get(1).geometry.translate(0, 0.75)
            doc.get(3).line_width = 1.1 + 0.1 * i
            doc.get(3).bold_width = 2.2 + i
            text.runs[0].content = f"step {i}"
            doc.get(2).element = 8 if i % 2 == 0 else 6
            text.rotation_angle = 3 + 12 * i
            assert f"step {i}" in doc.to_svg(page=1, strict=True)
            assert drawing.page(page).resolve(sibling) is peer
            assert drawing._plans.get(other) is second
            if warm:
                assert resolve_page(other) is stable
    check_fresh(doc)


def test_batch_rollback_after_publishing_a_changed_label_and_an_indexed_run():
    doc = CDXMLDocument.from_string(
        ISLANDS.replace("</page>", '<t id="17" p="20 90"><s>A</s></t></page>')
    )
    vertex, text = doc.get(1), doc.get(17)
    before = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    with pytest.raises(RuntimeError, match="reject"):
        with doc.__cdxml_batch__():
            text.runs[0].content = "pending"
            vertex.texts.create(position=(9, 12)).runs.create(content="F")
            assert "pending" in doc.to_svg(strict=True)
            raise RuntimeError("reject trial")
    assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == before
    assert not vertex.texts and text.plain_text == "A"
    check_fresh(doc)


def test_a_changed_ring_path_updates_a_remote_stroke_without_reconnecting_it(monkeypatch):
    # Two paths around bond 21 lie on opposite sides. The lower path is shorter.
    points = [(0, 0), (30, 0), (32, 22), (0, 20), (-4, -10), (12, -27), (31, -17)]
    nodes = "".join(f'<n id="{n}" p="{x} {y}"/>' for n, (x, y) in enumerate(points, 1))
    offsets = [(2, 3), (3, 4), (4, 1), (1, 5), (5, 6), (6, 7), (7, 2)]
    bonds = "".join(f'<b id="{n}" B="{a}" E="{b}"/>' for n, (a, b) in enumerate(offsets, 22))
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><fragment>{nodes}<b id="21" B="1" E="2" Order="2"/>{bonds}'
        '</fragment><fragment><n id="41" p="100 0"/><n id="42" p="130 0"/>'
        '<b id="43" B="41" E="42" Order="2"/></fragment></page></CDXML>'
    )
    page, ring, opposite = doc.pages[0], doc.get(21), doc.get(23)
    drawing = doc._fields.layout.model.drawing
    original = doc.to_svg(strict=True)
    old = drawing.page(page)
    shaft = old.graph.edges[ring]
    assert old.graph.side(shaft) == 1
    _guard(old)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        opposite.display = BondDisplay.DASH
        assert doc.to_svg(strict=True) != original
        assert drawing.page(page).graph.side(shaft) == -1
        assert drawing.page(page).graph.edges[ring] is shaft
        assert calls[ring] == 1
        opposite.display = BondDisplay.SOLID
        assert doc.to_svg(strict=True) == original
        assert drawing.page(page).graph.side(shaft) == 1
        opposite.order = BondOrder.DOUBLE
        assert doc.to_svg(strict=True) != original
        opposite.order = BondOrder.SINGLE
        assert doc.to_svg(strict=True) == original
        assert not calls[doc.get(43)]
    check_fresh(doc)


@pytest.mark.parametrize("direction", ["forward", "reverse", "both"])
def test_crossing_order_and_ink_have_distinct_repaint_dependencies(direction, monkeypatch):
    doc = crossing(direction, False)
    lower, upper = doc.get(5), doc.get(6)
    doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        lower.line_width = 3
        original = doc.to_svg(strict=True)
        assert calls == {lower: 1}
        for depth in (4, 1):
            calls.clear()
            lower.z = depth
            assert (doc.to_svg(strict=True) == original) == (depth == 1)
            assert calls[lower] == 1
            assert calls[upper] == int(direction != "forward")
    check_fresh(doc)


@pytest.mark.parametrize("side", ["begin", "end"])
def test_moving_an_attachment_to_another_glyph_does_not_reproject_the_atoms(side, monkeypatch):
    label = '<t p="7 14" BoundingBox="7 6 19 16" LabelAlignment="Left"><s>Fe</s></t>'
    xml = ISLANDS.replace('p="10 10"/>', f'p="10 10">{label}</n>').replace('p="30 10"', 'p="90 20"')
    if side == "end":
        xml = xml.replace('B="1" E="2"', 'B="2" E="1"')
    doc = CDXMLDocument.from_string(xml)
    drawing, bond = doc._fields.layout.model.drawing, doc.get(3)
    before = doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = observe(hooks)
        for index in (1, None, 1):
            calls.clear()
            setattr(bond, f"{side}_attach", index)
            assert (doc.to_svg(strict=True) != before) == bool(index)
            assert calls == {bond: 1}
            edge = drawing.page(bond).graph.edges[bond]
            assert (edge.a if side == "begin" else edge.b).x == (16 if index else 10)
    check_fresh(doc)
