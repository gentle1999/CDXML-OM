"""Dependency closures, independent page reads and bounded incremental work."""

from __future__ import annotations

import pytest
from tests.paths import FIXTURES
from tests.unit.geometry.test_edit_invariants import TWO_PAGES, area_document, trace_geometry

from cdxml_om import Bond, CDXMLDocument, MutationError, Node, Point2D
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout import Reflow

ISLANDS = (
    '<CDXML><page><fragment id="11"><n id="1" p="10 10"/><n id="2" p="30 10"/>'
    '<b id="3" B="1" E="2"/></fragment>'
    '<fragment id="12"><n id="4" p="10 50"/><n id="5" p="30 50"/>'
    '<b id="6" B="4" E="5"/></fragment></page></CDXML>'
)


def test_unrelated_page_reads_never_drain_edits_on_another_sheet(monkeypatch):
    doc = CDXMLDocument.from_string(TWO_PAGES)
    group, left, right = doc.get(4), doc.get(1), doc.get(13)
    other = resolve_page(doc.pages[1])
    svg = doc.to_svg(page=2, strict=True)
    events = trace_geometry(monkeypatch)
    version = doc.geometry_version
    for _ in range(100):
        group.geometry.translate(2, 3)
        assert right.geometry.position == Point2D(30, 40)
    assert doc.to_svg(page=2, strict=True) == svg
    assert resolve_page(doc.pages[1]) is other
    assert not events and doc.layout_pending
    assert doc.geometry_version == version + 100
    assert left.position == Point2D(210, 320)
    assert not events  # A closed branch only changes its parent transform.
    assert not doc.layout_pending
    assert resolve_page(doc.pages[1]) is other


def test_fused_fractional_drag_agrees_with_a_read_after_every_move(monkeypatch):
    xml = (
        '<CDXML><page><group id="1"><graphic id="2" GraphicType="Line" '
        'BoundingBox="0 0 40 0"/></group></page></CDXML>'
    )

    def drag(stepped):
        doc = CDXMLDocument.from_string(xml)
        group = doc.get(1)
        for _ in range(100):
            group.geometry.translate(0.1, 0.2)
            if stepped:
                _ = doc.get(2).geometry.head
        assert doc.get(2).geometry.head == Point2D(10, 20)
        return doc.to_string()

    expected = drag(True)
    events = trace_geometry(monkeypatch)
    assert drag(False) == expected
    assert not events


def test_parent_turn_preserves_the_rounding_of_intermediate_child_drags(monkeypatch):
    def drag(stepped):
        doc = CDXMLDocument.from_string(TWO_PAGES)
        doc.get(4).geometry.rotate(-30, origin=(0, 0))
        _ = doc.to_string()
        fragment = doc.get(7)
        fragment.geometry.translate(55, 0)
        if stepped:
            _ = doc.get(1).position
        fragment.geometry.translate(10, -8)
        return doc.to_string(), doc.to_svg(strict=True)

    before = drag(True)
    events = trace_geometry(monkeypatch)
    assert before == drag(False)
    assert events[Reflow] == 3


def test_relative_position_uses_parent_axes_at_its_turn_in_the_batch(monkeypatch):
    doc = CDXMLDocument.from_string(TWO_PAGES)
    group, node = doc.get(4), doc.get(1)
    events = trace_geometry(monkeypatch)
    group.geometry.rotate(90, origin=(0, 0))
    group.geometry.scale(1.5, origin=(0, 0))
    node.geometry.relative_position = (3, 4)
    group.geometry.translate(4, 2)
    assert doc.get(13).geometry.position == Point2D(30, 40)
    assert doc.layout_pending and not events
    # The parent's local origin moved from (30, 40) to (-56, 47).
    assert node.position == Point2D(-62, 51.5)
    assert node.geometry.relative_position == Point2D(3, 4)
    assert not doc.layout_pending and events[Reflow] == 4
    doc.clear_geometry_cache()
    assert node.geometry.relative_position == Point2D(3, 4)


def test_two_independent_fragments_have_separate_control_read_boundaries(monkeypatch):
    doc = CDXMLDocument.from_string(ISLANDS)
    first, other = doc.get(1), doc.get(4)
    events = trace_geometry(monkeypatch)
    first.geometry.translate(4, 2)
    assert other.position == other.geometry.position == Point2D(10, 50)
    other.geometry.absolute_position = (18, 58)
    assert doc.layout_pending and not events
    assert first.position == Point2D(14, 12)
    assert doc.layout_pending and events[Reflow] == 1
    doc.clear_geometry_cache()
    assert first.position == Point2D(14, 12)
    assert doc.layout_pending and events[Reflow] == 1
    assert other.position == Point2D(18, 58)
    assert not doc.layout_pending and events[Reflow] == 2
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


def test_joint_selection_is_a_dependency_even_across_disconnected_fragments():
    doc = CDXMLDocument.from_string(ISLANDS)
    a, b = doc.get(1), doc.get(4)
    a.geometry.translate(5, 0)
    doc.geometry(a, b).translate(5, 10)
    b.geometry.translate(5, 20)
    assert b.position == Point2D(20, 80)
    assert not doc.layout_pending
    assert a.position == Point2D(20, 20)


def test_references_across_fragments_follow_their_vertices_before_control_reads():
    doc, _ = area_document("cross-bond")
    host, node = doc.get(8), doc.get(1)
    host.geometry.translate(17, 3)
    assert node.position == Point2D(27, 23)
    assert not doc.layout_pending
    before = doc.to_string(), doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert before == (doc.to_string(), doc.to_svg(strict=True))


def test_nested_page_placement_and_contents_are_a_single_dependency(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table id="3"><page BoundsInParent="10 15 110 115">'
        '<fragment><n id="1" p="10 10"/></fragment></page></table>'
        '<fragment><n id="2" p="50 50"/></fragment></page></CDXML>'
    )
    events = trace_geometry(monkeypatch)
    doc.get(3).geometry.translate(20, 10)
    assert doc.get(2).position == Point2D(50, 50) and doc.layout_pending
    doc.get(1).geometry.absolute_position = (50, 40)
    assert not events and doc.layout_pending
    assert doc.get(1).position == Point2D(20, 15)
    doc.clear_geometry_cache()
    assert doc.get(1).geometry.absolute_position == Point2D(50, 40)


def test_failure_rolls_back_the_whole_dependent_batch_and_leaves_other_sheets_pending():
    doc = CDXMLDocument.from_string(TWO_PAGES.replace('p="50 20"', 'p="1e308 20"'))
    first, second, other = doc.get(1), doc.get(2), doc.get(13)
    first.geometry.translate(5, 0)
    other.geometry.translate(8, 0)
    second.geometry.translate(1e308, 0)
    with pytest.raises(MutationError, match="finite"):
        _ = first.position
    assert doc.layout_pending
    doc.clear_geometry_cache()
    assert first.position == Point2D(10, 20)
    assert second.position == Point2D(1e308, 20)
    assert other.position == Point2D(38, 40)
    assert not doc.layout_pending


def test_incremental_plan_only_reconnects_the_affected_molecule(monkeypatch):
    doc = CDXMLDocument.from_string(ISLANDS)
    page = doc.pages[0]
    old = resolve_page(page)
    initial = doc._fields.layout.model.drawing.page(page).graph
    stationary = initial.points[doc.get(1)]
    previous = initial.edges[doc.get(3)]
    events = trace_geometry(monkeypatch)
    visited = []
    add = Network.add_node

    def count(graph, node, style):
        visited.append(node.id)
        return add(graph, node, style)

    monkeypatch.setattr(Network, "add_node", count)
    doc.get(2).geometry.translate(6, 3)
    current = resolve_page(page)
    assert current[doc.get(2)].anchor == Point2D(36, 13)
    assert old[doc.get(2)].anchor == Point2D(30, 10)
    assert visited == [2]
    graph = doc._fields.layout.model.drawing.page(page).graph
    assert graph.points[doc.get(1)] is stationary
    assert graph.edges[doc.get(3)] is not previous
    assert graph.edges[doc.get(3)].a is stationary
    assert graph.edges[doc.get(3)].b is graph.points[doc.get(2)]
    assert list(graph.points) == list(initial.points)
    assert list(graph.edges) == list(initial.edges)
    assert graph.edges[doc.get(6)] is initial.edges[doc.get(6)]
    assert events[PagePlan] == 3
    assert current[doc.get(6)] == old[doc.get(6)]
    before = doc.to_svg(strict=True)
    assert events[PagePlan] == 3
    doc.clear_geometry_cache()
    assert before == doc.to_svg(strict=True)
    assert resolve_page(page) == current


@pytest.mark.parametrize("figure", ["FigS27", "FigS31"])
@pytest.mark.parametrize("edit", ["move", "bond-width", "node-margin"])
def test_large_drawing_incremental_result_matches_fresh_measurement(monkeypatch, figure, edit):
    doc = CDXMLDocument.from_file(FIXTURES / f"literature/feng-2026/{figure}.cdxml")
    page = doc.pages[0]
    atom = next(n for n in doc.find(Node) if n.parent.parent is page and n.position)
    events = trace_geometry(monkeypatch)
    doc.to_svg(strict=True)
    full = events[PagePlan]
    events.clear()
    if edit == "move":
        atom.geometry.translate(12, -24)
    elif edit == "bond-width":
        bond = next(b for b in doc.find(Bond) if b.parent.parent is page)
        bond.line_width = 2.75
    else:
        atom.margin_width = 2.75
    svg = doc.to_svg(strict=True)
    xml = doc.to_string()
    assert 0 < events[PagePlan] < full // 4
    events.clear()
    assert svg == doc.to_svg(strict=True)
    assert not events
    doc.clear_geometry_cache()
    assert doc.to_svg(strict=True) == svg
    assert doc.to_string() == xml
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == svg


@pytest.mark.parametrize("sample", ["B04", "B13", "C04", "C13"])
def test_do_not_skip_intermediate_automatic_label_placements(sample):
    path = FIXTURES / f"chemdraw/experiments/02/saved/{sample}.cdxml"

    def translate(observe):
        doc = CDXMLDocument.from_file(path)
        atom = doc.get(14629 if sample.startswith("B") else 14631)
        for _ in range(4):
            atom.geometry.translate(3, -6)
            if observe:
                _ = atom.position
        return doc.to_string(), doc.to_svg(strict=True)

    assert translate(False) == translate(True)
