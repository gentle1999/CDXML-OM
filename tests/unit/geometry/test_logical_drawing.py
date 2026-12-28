"""The first dependent reader resolves typed logical controls, at most once per version."""

from __future__ import annotations

from itertools import permutations

import pytest
from lxml import etree
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, MutationError, Node, Point2D
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout import Layout, Reflow
from cdxml_om.svg import SVGRenderError, render_page

SCENE = (
    '<CDXML LineWidth="1" BoundingBox="10 19.5 50 60"><page><group>'
    '<fragment><n id="1" p="10 20"/><n id="2" p="50 20"/><n id="3" p="10 60"/>'
    '<b id="4" B="1" E="2"/><b id="5" B="1" E="3"/>'
    "</fragment></group></page></CDXML>"
)


def _trace(monkeypatch):
    calls = []
    for owner, name in ((Composition, "transform"), (Reflow, "__call__")):
        original = getattr(owner, name)

        def traced(*args, original=original, name=name, **kwargs):
            calls.append(name)
            return original(*args, **kwargs)

        monkeypatch.setattr(owner, name, traced)
    return calls


@pytest.mark.parametrize("order", ["".join(steps) for steps in permutations("qxs")])
def test_query_cdxml_svg_all_share_one_logical_version(monkeypatch, tmp_path, order):
    doc = CDXMLDocument.from_string(SCENE)
    group = doc.groups[0]
    atom = doc.get(Node, 1)
    page = doc.pages[0]
    saved = etree.tostring(doc._tree)
    prior = resolve_page(page)
    calls = _trace(monkeypatch)
    group.geometry.rotate(30, origin=(10, 20))
    version = doc.geometry_version
    assert doc.layout_pending and not calls
    assert doc.get(1) is atom and atom.id == 1 and atom.parent is group.fragments[0]
    assert doc.layout_pending and not calls
    reads = {
        "q": lambda: group.geometry.bounds,
        "x": doc.to_string,
        "s": lambda: doc.to_svg(strict=True),
    }
    outputs = {key: reads[key]() for key in order}
    current = resolve_page(page)
    assert current is resolve_page(page) and current is not prior
    assert current[atom].anchor == prior[atom].anchor == Point2D(10, 20)
    assert current[doc.get(Node, 2)].anchor != prior[doc.get(Node, 2)].anchor
    assert current[group].frame == outputs["q"]
    assert current[atom].anchor == atom.position == atom.geometry.absolute_position
    assert outputs["s"] == render_page(page, strict=True).svg
    assert not doc.validate().errors
    file = tmp_path / "output.cdxml"
    doc.to_file(file)
    assert not doc.layout_pending and doc.geometry_version == version
    assert calls == ["transform", "__call__"]
    assert etree.tostring(doc._tree) == saved
    assert not doc._objects.raw_exposed
    assert CDXMLDocument.from_string(outputs["x"]).to_svg(strict=True) == outputs["s"]
    assert CDXMLDocument.from_file(file).to_svg(strict=True) == outputs["s"]


def test_implicit_pivots_follow_preceding_bounds_while_explicit_pivots_stay_fixed(monkeypatch):
    doc = CDXMLDocument.from_string(SCENE)
    fixed_doc = CDXMLDocument.from_string(SCENE)
    dynamic, fixed = doc.groups[0].geometry, fixed_doc.groups[0].geometry
    start = fixed.position
    calls = _trace(monkeypatch)
    dynamic.rotate(30)
    dynamic.scale(1.5)
    fixed.rotate(30, origin=start)
    fixed.scale(1.5, origin=start)
    assert not calls
    live = doc.get(Node, 1).geometry.position
    fixed_point = fixed_doc.get(Node, 1).geometry.position
    assert live.x == pytest.approx(fixed_point.x)
    assert live.y != pytest.approx(fixed_point.y)
    for target, pivot in ((live, None), (fixed_point, start)):
        stepped = CDXMLDocument.from_string(SCENE)
        handle = stepped.groups[0].geometry
        handle.rotate(30, origin=pivot)
        assert handle.position != start
        handle.scale(1.5, origin=pivot)
        assert stepped.get(Node, 1).geometry.position == target


def test_style_inputs_and_typed_fields_do_not_write_xml_during_queries(monkeypatch):
    doc = CDXMLDocument.from_string(SCENE)
    element = doc.get(Node, 1)
    edge = doc.get(4)
    calls = _trace(monkeypatch)
    saved = etree.tostring(doc._tree)
    element.position = (15, 16)
    edge.line_width = 2
    doc.root.line_width = 1.8
    assert doc.layout_pending and not calls
    assert element.element == 6 and edge.begin is element
    assert not calls
    assert doc.to_svg(strict=True)
    assert not doc.layout_pending
    assert edge.line_width == 2 and doc.root.line_width == 1.8
    assert element.position == Point2D(15, 16)
    assert element.raw_attributes["p"] == "15.0 16.0"
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)
    assert etree.tostring(doc._tree) == saved


@pytest.mark.parametrize("figure", ["FigS27", "FigS31"])
def test_one_connection_graph_per_unchanged_literature_page(monkeypatch, figure):
    doc = CDXMLDocument.from_file(FIXTURES / f"literature/feng-2026/{figure}.cdxml")
    page = doc.pages[0]
    roots = [n for n in doc.find(Node) if n.parent.parent is page]
    assert len(roots) > 100
    graphs = set()
    add = Network.add_node

    def record(graph, *args):
        graphs.add(graph)
        return add(graph, *args)

    monkeypatch.setattr(Network, "add_node", record)
    frames = {n: n.geometry.bounds for n in roots}
    view = resolve_page(page)
    assert all(view[n].frame == box for n, box in frames.items())
    doc.to_svg(strict=True)
    doc.to_svg(strict=True, raster_size=(1200, 800))
    assert len(graphs) == 1


def test_sheet_scoping_default_style_and_nested_table_invalidation():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table><page BoundsInParent="40 20 160 140"><fragment>'
        '<n id="1" p="5 10"/></fragment></page></table></page>'
        '<page><graphic GraphicType="Line" BoundingBox="0 0 10 10"/></page></CDXML>'
    )
    page, other = doc.pages
    cell = page.tables[0].pages[0]
    atom = doc.get(Node, 1)
    a, b = resolve_page(page), resolve_page(other)
    assert a.cells[cell] is resolve_page(cell)
    atom.geometry.translate(4, 6)
    after = resolve_page(page)
    assert after is not a and after.cells[cell] is not a.cells[cell]
    assert after.cells[cell] is resolve_page(cell)
    assert after.cells[cell][atom].anchor == Point2D(9, 16)
    assert atom.geometry.absolute_position == Point2D(49, 36)
    assert b is resolve_page(other)
    doc.root.line_width = 3
    assert resolve_page(page) is not after and resolve_page(other) is not b
    assert resolve_page(other).bounds != b.bounds


def test_only_the_current_pass_reports_issues_and_stale_plans_do_not_leak():
    from cdxml_om.geometry.coordinates.bindings import POSITION

    doc = CDXMLDocument.from_string(SCENE)
    page = doc.pages[0]
    atom = doc.get(Node, 2)
    before = Layout()
    before.coords.set(atom, POSITION, Point2D(10, 20))
    before.page(page).layers()
    assert any("coincident" in i.message for i in before.issues)
    before.coords.set(atom, POSITION, Point2D(70, 20))
    before.page(page).layers()
    assert not before.issues
    assert not resolve_page(page).issues
    assert atom.position == Point2D(50, 20)
    view = Layout()
    assert view.style(page).line_width == 1
    doc.root.line_width = 6
    assert view.style(page).line_width == 6


def test_drawing_diagnostics_do_not_accumulate_or_leak_between_sheets():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1"/></fragment></page>'
        '<page><graphic GraphicType="Line" BoundingBox="0 0 10 10"/></page></CDXML>'
    )
    first, second = doc.pages
    a = render_page(first)
    assert a.issues and a == render_page(first)
    assert not render_page(second, strict=True).issues
    with pytest.raises(SVGRenderError) as exc:
        render_page(first, strict=True)
    assert exc.value.issues == a.issues
    doc.get(Node, 1).position = (2, 3)
    assert not render_page(first, strict=True).issues


def test_unsupported_nested_rotation_fails_before_any_valid_edit_was_expanded(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group><table><page BoundsInParent="0 0 80 80"/></table></group>'
        '<fragment><n id="1" p="1 2"/></fragment></page></CDXML>'
    )
    atom = doc.get(Node, 1)
    calls = _trace(monkeypatch)
    atom.geometry.translate(10, 20)
    with pytest.raises(MutationError, match="quarter turns"):
        doc.pages[0].geometry.rotate(30, origin=(0, 0))
    assert not calls and doc.layout_pending
    assert atom.position == Point2D(11, 22)


@pytest.mark.parametrize("change", ["gesture", "field", "margin"])
def test_document_crop_uses_prior_ink_of_unchanged_sheets(monkeypatch, change):
    source = SCENE.replace(
        "</CDXML>", '<page><fragment><n id="14" p="20 20"/></fragment></page></CDXML>'
    )
    doc = CDXMLDocument.from_string(source)
    first, other = doc.pages
    atom = doc.get(Node, 1)
    graphs = {}
    add_node = Network.add_node

    def record(graph, node, style):
        graphs.setdefault(graph, []).append(node.id)
        return add_node(graph, node, style)

    monkeypatch.setattr(Network, "add_node", record)
    before = resolve_page(first)
    stable = resolve_page(other)
    initial = doc._fields.layout.model.drawing.page(first).graph
    neighbors = {node: initial.points[node] for node in (doc.get(2), doc.get(3))}
    if change == "field":
        atom.position = (-10, 20)
    elif change == "gesture":
        atom.geometry.translate(-20, 0)
    else:
        atom.margin_width = 3
    assert doc.layout_pending
    assert resolve_page(other) is stable
    current = resolve_page(first)
    assert current is not before
    if change != "margin":
        assert doc.root.bounding_box == current.bounds
        assert current[atom].anchor == Point2D(-10, 20)
    assert doc.to_svg(strict=True) and doc.to_svg(page=2, strict=True)
    # Only the moved point needs reprojection, even when both joins need new ink.
    rebuilt = [] if change == "margin" else [[1]]
    assert list(graphs.values()) == [[1, 2, 3], [14], *rebuilt]
    graph = doc._fields.layout.model.drawing.page(first).graph
    assert all(graph.points[node] is point for node, point in neighbors.items())
    svg = doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert resolve_page(first) == current
    assert doc.to_svg(strict=True) == svg
    reloaded = CDXMLDocument.from_string(doc.to_string())
    assert reloaded.to_svg(strict=True) == doc.to_svg(strict=True)


def test_positions_endpoints_and_paths_are_immutable_pending_inputs(monkeypatch):
    source = SCENE.replace(
        "</page>",
        '<arrow Head3D="10 0 1" Tail3D="0 0 7"/>'
        '<curve CurvePoints3D="-5 0 1 0 0 2 0 20 3 20 20 4 20 0 5 25 0 6"/></page>',
    )
    doc = CDXMLDocument.from_string(source)
    arrow, curve = doc.arrows[0], doc.pages[0].curves[0]
    calls = _trace(monkeypatch)
    group = doc.groups[0]
    bond = doc.get(4)
    original = etree.tostring(doc._tree)
    group.geometry.position = (100, 90)
    bond.geometry.head = (154, 72)
    arrow.geometry.tail = (-9, 6)
    arrow.geometry.head = (2, 3)
    points = [(-5, 1), (0, 1), (0, 21), (20, 21), (20, 1), (25, 1)]
    curve.geometry.points = points
    points.clear()
    assert doc.layout_pending and not calls
    assert curve.geometry.points[2] == Point2D(0, 21)
    assert tuple(p.z for p in curve.curve_points_3d) == (1, 2, 3, 4, 5, 6)
    assert arrow.geometry.head == Point2D(2, 3) and arrow.geometry.tail == Point2D(-9, 6)
    assert bond.end.position == Point2D(154, 72)
    assert calls.count("__call__") == 5
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == doc.to_svg(strict=True)
    assert etree.tostring(doc._tree) == original


@pytest.mark.parametrize("reader", ["geometry", "cdxml", "svg", "validation"])
def test_overflow_rejects_the_whole_unobserved_batch_without_publishing_infinity(reader):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 2"/>'
        '<n id="2" p="1e308 2"/></fragment></page></CDXML>'
    )
    first, second = doc.find(Node)
    original = doc.to_string()
    version = doc.geometry_version
    first.geometry.translate(3, 1)
    second.geometry.translate(1e308, 1)
    readers = {
        "geometry": lambda: first.geometry.position,
        "cdxml": doc.to_string,
        "svg": doc.to_svg,
        "validation": doc.validate,
    }
    with pytest.raises(MutationError, match="finite"):
        readers[reader]()
    assert not doc.layout_pending and doc.geometry_version == version
    assert first.position == Point2D(10, 2)
    assert second.position == Point2D(1e308, 2)
    assert doc.to_string() == original
    second.geometry.position = (10, 12)
    assert second.position == Point2D(10, 12)


def test_repairing_an_edge_keeps_unrelated_page_and_resource_diagnostics():
    from cdxml_om.geometry.coordinates.bindings import POSITION

    doc = CDXMLDocument.from_string(SCENE.replace("<page>", '<page color="99">'))
    layout = Layout()
    page = doc.pages[0]
    plan = layout.page(page)
    atom = doc.get(Node, 2)
    layout.coords.set(atom, POSITION, Point2D(10, 20))
    plan.layers()
    assert any("coincident" in issue.message for issue in layout.issues)
    layout.coords.set(atom, POSITION, Point2D(50, 20))
    plan.layers()
    assert layout.page(page) is plan
    assert layout.issues == resolve_page(page).issues
    assert [issue.message for issue in layout.issues] == ["missing color 99, using black"]


def test_cached_parent_diagnostics_do_not_block_strict_export_of_a_sibling_cell():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table><page BoundsInParent="0 0 100 100">'
        '<fragment><n id="1"/></fragment></page>'
        '<page BoundsInParent="100 0 200 100"><fragment><n id="2" p="10 20"/></fragment>'
        "</page></table></page></CDXML>"
    )
    page = doc.pages[0]
    bad, good = page.tables[0].pages
    parent = resolve_page(page)
    assert parent.issues and parent.cells[bad].issues == parent.issues
    assert not parent.cells[good].issues
    assert not render_page(good, strict=True).issues
    with pytest.raises(SVGRenderError):
        render_page(bad, strict=True)


@pytest.mark.parametrize("gesture", ["position", "rotate", "scale"])
def test_an_empty_selection_rejects_a_missing_pivot_before_solving_valid_edits(
    monkeypatch, gesture
):
    doc = CDXMLDocument.from_string(SCENE.replace("<page>", "<page><group/>"))
    empty, group = doc.groups
    calls = _trace(monkeypatch)
    group.geometry.translate(1, 2)
    version = doc.geometry_version
    with pytest.raises(MutationError, match="no position"):
        if gesture == "position":
            empty.geometry.position = (0, 0)
        elif gesture == "rotate":
            empty.geometry.rotate(30)
        else:
            empty.geometry.scale(2)
    assert doc.layout_pending and not calls and doc.geometry_version == version
    assert doc.get(Node, 1).position == Point2D(11, 22)


def test_a_new_anchor_is_immediately_available_to_a_following_move():
    doc = CDXMLDocument.from_string('<CDXML><page><fragment><n id="1"/></fragment></page></CDXML>')
    atom = doc.get(Node, 1)
    with pytest.raises(MutationError, match="independent placement"):
        atom.geometry.translate(10, 20)
    atom.geometry.position = (0, 5)
    atom.geometry.translate(10, 20)
    assert atom.position == Point2D(10, 25)
