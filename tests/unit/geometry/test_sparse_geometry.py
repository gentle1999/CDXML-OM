"""Measure real cache and scheduling work, independently of wall-clock speed."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.editing.test_geometry_editor import SCENE
from tests.unit.geometry.test_edit_invariants import trace_geometry
from tests.unit.geometry.test_incremental import ISLANDS
from tests.unit.geometry.test_selection_constraints import LABEL, check_save
from tests.unit.layout.faults import observe_placements

from cdxml_om import Bond, BoundingBox, CDXMLDocument, MutationError, Node, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.page import PagePlan, measure
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout import Reflow


def molecules(count):
    return "".join(
        f'<fragment><n id="{i + 1}" p="{i} 2"/><n id="{i + 2}" p="{i + 20} 2"/>'
        f'<b id="{i + 3}" B="{i + 1}" E="{i + 2}"/></fragment>'
        for i in range(0, count * 40, 40)
    )


class IndexedOnly(dict):
    """Forbid copying or enumerating even if an implementation calls no solvers."""

    def fail(self, *args, **kwargs):
        pytest.fail("an unrelated document index was copied or traversed")

    __iter__ = keys = items = values = copy = __or__ = __ror__ = fail


@pytest.mark.parametrize("size", [1, 100, 500])
def test_inherited_translation_projects_one_point_without_expanding_the_group(size, monkeypatch):
    xml = f'<CDXML><page><group id="10">{molecules(size)}</group></page></CDXML>'
    doc = CDXMLDocument.from_string(xml)
    group, atom = doc.get(10), doc.get(1)
    model = doc._fields.layout.model
    before = doc.to_string()
    raw = etree.tostring(doc._tree)
    events = trace_geometry(monkeypatch)

    def traversal(*args):
        pytest.fail("inherited translation expanded children")

    with monkeypatch.context() as hooks:
        hooks.setattr(Composition, "visit", traversal)
        hooks.setattr(CDXMLElement, "children", property(traversal))
        group.geometry.translate(5, 2)
        assert doc.layout_pending
        assert atom.position == atom.geometry.position == Point2D(5, 4)
        doc.clear_geometry_cache()
        assert atom.position == Point2D(5, 4)
        assert not events and not list(model.scene.entries())
        assert not list(model.state.fields()) and set(model.state.projections) == {atom}
        assert set(model.poses._local) == {group}
        assert set(model.inputs._values) == {atom}
        group.geometry.translate(-5, -2)
        assert doc.to_string() == before
        assert not events and not model.poses and not model.edited
    assert etree.tostring(doc._tree) == raw


@pytest.mark.parametrize("first", ["svg", "xml"])
def test_projected_inputs_are_shared_until_their_own_axes_change(first, monkeypatch):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10"><group id="11">{molecules(100)}</group>'
        '<fragment><n id="12" p="100 12"/></fragment></group></page></CDXML>'
    )
    outer, inner, member, peer = (doc.get(i) for i in (10, 11, 1, 12))
    state = doc._fields.layout.model.state
    original = LocalControl.project
    calls = []

    def trace(control, owner, slot, pose):
        if isinstance(owner, Node):
            calls.append(owner)
        return original(control, owner, slot, pose)

    monkeypatch.setattr(LocalControl, "project", trace)
    outer.geometry.translate(5, 2)
    for _ in range(100):
        assert member.position == member.geometry.position == Point2D(5, 4)
    assert calls == [member]
    if first == "svg":
        doc.to_svg(strict=True)
        doc.to_string()
    else:
        doc.to_string()
        doc.to_svg(strict=True)
    assert len(calls) == len(set(calls)) == 201
    calls.clear()
    with monkeypatch.context() as hooks:
        hooks.setattr(state, "projections", IndexedOnly(state.projections))
        inner.geometry.translate(3, 4)
        assert member.position == Point2D(8, 8)
        assert peer.position == Point2D(105, 14)
        assert calls == [member]
        outer.geometry.translate(-1, 0)
        assert peer.position == Point2D(104, 14)
        assert member.position == Point2D(7, 8)
        assert calls == [member, peer, member]
    doc.clear_geometry_cache()
    assert not state.projections
    assert member.position == Point2D(7, 8)
    assert calls == [member, peer, member, member]
    check_save(doc)


@pytest.mark.parametrize("size", [1, 100, 500])
def test_saved_frame_and_document_crop_do_not_open_a_cold_subtree(size, monkeypatch):
    width = size * 40
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="0 0 {width} 10"><page>'
        f'<group id="10" BoundingBox="0 0 {width} 10">{molecules(size)}</group>'
        "</page></CDXML>"
    )
    group, atom = doc.get(10), doc.get(1)
    events = trace_geometry(monkeypatch)
    original = CDXMLElement.iter_children
    visited = []

    def track(owner):
        for member in original(owner):
            visited.append(member)
            yield member

    with monkeypatch.context() as hooks:
        hooks.setattr(CDXMLElement, "iter_children", track)
        group.geometry.translate(5, 3)
        assert atom.position == Point2D(5, 5)
        assert doc.root.bounding_box == group.bounding_box == BoundingBox(5, 3, width + 5, 13)
        assert not events[Network] and not events[PagePlan] and not events[Composition]
        assert len(visited) <= 6
    if size == 1:
        check_save(doc)


@pytest.mark.parametrize("saved", [True, False])
@pytest.mark.parametrize("field", ["position", "absolute_position", "relative_position"])
def test_a_position_assignment_reuses_the_rigid_translation_of_an_entire_group(
    field, saved, monkeypatch
):
    box = ' BoundingBox="-2 -10 3982 14"' if saved else ""
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10"{box}>{molecules(100)}</group></page></CDXML>'
    )
    group, atom = doc.get(10), doc.get(1)
    model = doc._fields.layout.model
    events = trace_geometry(monkeypatch)
    setattr(group.geometry, field, (2000, 22))
    assert doc.layout_pending
    assert atom.position == Point2D(10, 22)
    assert group.geometry.position == Point2D(2000, 22)
    assert not events[Composition] and not list(model.scene.entries())
    assert set(model.poses._local) == {group}
    if saved:
        assert not events[PagePlan] and not events[Network]
        doc.to_svg(strict=True)
        events.clear()
        for x in (2010, 2030, 2000):
            setattr(group.geometry, field, (x, 22))
            assert atom.position == Point2D(x - 1990, 22)
        assert not events[PagePlan] and not events[Network]
    else:
        # The initial and candidate ink are measured only once each.
        assert events[Network] == 2
    check_save(doc)


def test_position_moves_existing_local_overrides_along_with_untouched_controls():
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10">{molecules(3)}</group></page></CDXML>'
    )
    group, atom = doc.get(10), doc.get(1)
    atom.geometry.position = (-10, 2)
    group.geometry.position = (60, 12)
    assert atom.position == Point2D(5, 12)
    assert doc.get(82).position == Point2D(115, 12)
    assert group.geometry.position == Point2D(60, 12)
    assert len(list(doc._fields.layout.model.scene.entries())) == 1
    check_save(doc)


def test_structure_changes_only_rebind_entering_and_departing_members():
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10">{molecules(7)}</group>'
        '<group><graphic id="15" GraphicType="Line" BoundingBox="0 1 2 3"/></group>'
        "</page></CDXML>"
    )
    group = doc.get(10)
    model = doc._fields.layout.model
    group.geometry.translate(5, 3)
    doc.rename_id(doc.get(15), 36)
    assert doc.get(1).position == Point2D(5, 5)
    assert not list(model.scene.entries())

    added = group.fragments[0].nodes.create(position=(10, 13))
    assert added.position == Point2D(10, 13)
    assert [owner for owner, _, _ in model.scene.entries()] == [added]
    doc.delete(group)
    doc.clear_geometry_cache()
    assert added.position == Point2D(10, 13)
    assert group.fragments[3].nodes[0].position == Point2D(125, 5)
    assert not list(model.scene.entries())
    check_save(doc)


@pytest.mark.parametrize(
    "sibling",
    [
        '<graphic GraphicType="Line" BoundingBox="bad"/>',
        '<n p="0 nan"/>',
        '<n p="1e999 0"/>',
        '<n p="0 1" xyz="1 2"/>',
        '<curve CurvePoints="1 2 3"/>',
        '<curve CurvePoints="0,1 2,3"/>',
        '<curve CurvePoints3D="1 2 3 4 5 bad"/>',
    ],
)
def test_bad_input_prevents_partial_publication_of_a_group_translation(sibling):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="10"><fragment><n id="5" p="1 2"/>'
        f"{sibling}</fragment></group></page></CDXML>"
    )
    model = doc._fields.layout.model
    before = doc.to_string()
    atom = doc.get(5)
    doc.get(10).geometry.translate(5, 3)
    with pytest.raises(MutationError):
        _ = atom.position
    assert not model.poses and not model.edited and not doc.layout_pending
    assert atom.position == Point2D(1, 2)
    assert doc.to_string() == before


def test_invalid_group_frame_blocks_inheritance_for_the_group_itself():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="10" BoundingBox="0 1 2 nan">'
        '<fragment><n id="5" p="1 2"/></fragment></group></page></CDXML>'
    )
    before = doc.to_string()
    doc.get(10).geometry.translate(5, 3)
    with pytest.raises(MutationError):
        _ = doc.get(5).position
    assert doc.get(5).position == Point2D(1, 2)
    assert doc.to_string() == before


@pytest.mark.parametrize("warm", [False, True])
def test_ring_motion_updates_a_remote_double_bond_without_reconnecting_it(warm):
    points = [(0, 0), (20, 0), (32, 12), (30, 30), (12, 40), (-12, 28), (-13, 13)]
    atoms = "".join(f'<n id="{i}" p="{x} {y}"/>' for i, (x, y) in enumerate(points, 1))
    edges = "".join(f'<b B="{i}" E="{i % 7 + 1}"/>' for i in range(2, 8))
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><fragment>{atoms}<b id="11" B="1" E="2" Order="2"/>{edges}'
        "</fragment></page></CDXML>"
    )
    page, bond = doc.pages[0], doc.get(11)
    drawing = doc._fields.layout.model.drawing
    if warm:
        doc.to_svg(strict=True)
    before = drawing.page(page).graph
    previous_edge = before.edges[bond]
    if warm:
        assert before.side(previous_edge) == 1
    doc.get(5).geometry.position = (12, -120)
    doc.to_svg(strict=True)
    after = drawing.page(page).graph
    assert after._topology is before._topology
    assert after.edges[bond] is previous_edge
    assert after.side(previous_edge) == -1
    check_save(doc)


def test_partial_rebuild_retains_the_attachment_on_the_other_bond_of_a_neighbor():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="3 10" Element="26">'
        '<t p="0 14" LabelAlignment="Left" BoundingBox="0 6 12 16"><s>Fe</s></t></n>'
        '<n id="2" p="9 30"/><b id="3" B="1" E="2" BeginAttach="1"/>'
        '<n id="4" p="-30 10"/><b id="5" B="1" E="4"/></fragment></page></CDXML>'
    )
    label = doc.get(1).texts[0]
    page = doc.pages[0]
    drawing = doc._fields.layout.model.drawing
    doc.to_svg(strict=True)
    doc.get(4).geometry.translate(0, 2)
    doc.to_svg(strict=True)
    graph = drawing.page(page).graph
    assert graph.edges[doc.get(3)].a.x == 9
    with patch.object(graph, "_advance", return_value=10.0):
        assert graph.attachment_changed(label)
    label.bounding_box = (0, 6, 20, 16)
    doc.to_svg(strict=True)
    assert drawing.page(page).graph.edges[doc.get(3)].a.x == 13
    check_save(doc)


@pytest.mark.parametrize("boundary", ["export", "evict", "insert", "ungroup", "raw"])
def test_inherited_input_survives_structure_and_output_boundaries(boundary):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="10"><group id="20">{molecules(2)}</group></group></page></CDXML>'
    )
    outer, inner, atom = doc.get(10), doc.get(20), doc.get(1)
    outer.geometry.translate(3, 4)
    inner.geometry.translate(2, 1)
    assert atom.position == Point2D(5, 7)
    atom.geometry.translate(10, 5)
    assert atom.position == Point2D(15, 12)
    outer.geometry.translate(7, -1)
    assert atom.position == Point2D(22, 11)
    assert doc.get(2).position == Point2D(32, 6)
    if boundary == "export":
        check_save(doc)
    elif boundary == "evict":
        doc.clear_geometry_cache()
    elif boundary == "insert":
        added = atom.parent.nodes.create(position=(70, 80))
        assert added.position == Point2D(70, 80)
    elif boundary == "ungroup":
        doc.ungroup(outer)
    else:
        _ = atom.raw_element
    assert atom.position == Point2D(22, 11)
    inner.geometry.translate(20, 20)
    assert atom.position == Point2D(42, 31)
    assert doc.get(2).position == Point2D(52, 26)
    if boundary == "insert":
        assert added.position == Point2D(90, 100)
    check_save(doc)


@pytest.mark.parametrize("alternate,pending", [(True, 1000), (False, 2)])
def test_reading_an_unrelated_sheet_never_requests_a_batch(monkeypatch, alternate, pending):
    doc = CDXMLDocument.from_string(
        ISLANDS.replace("</CDXML>", '<page><t p="0 0"><s>caption</s></t></page></CDXML>')
    )
    for i in range(500):
        step = -1 if alternate and i % 2 else 1
        doc.get(1).geometry.translate(step, 0)
        doc.get(4).geometry.translate(-step, 0)
    queue = doc._fields.layout.model.schedule
    assert len(queue._requests) == pending
    with monkeypatch.context() as hooks:
        hooks.setattr(queue, "_requests", IndexedOnly(queue._requests))
        with patch.object(queue, "take", side_effect=AssertionError("unrelated batch")):
            assert "caption" in doc.to_svg(page=2, strict=True)
            assert resolve_page(doc.pages[1]).bounds
            assert "caption" in doc.to_svg(page=2, strict=True)
            assert len(queue._requests) == pending


@pytest.mark.parametrize("nested", ["fragment", "group", "crop"])
def test_dependency_search_can_skip_disconnected_molecules_inside_a_container(nested):
    xml = ISLANDS
    if nested == "fragment":
        xml = xml.replace('</fragment><fragment id="12">', "")
    elif nested == "group":
        xml = xml.replace("<page>", '<page><group id="30">').replace("</page>", "</group></page>")
    else:
        xml = xml.replace("<CDXML>", '<CDXML BoundingBox="0 0 80 80">')
    doc = CDXMLDocument.from_string(xml)
    a, b = doc.get(1), doc.get(4)
    a.geometry.translate(1, 2)
    b.geometry.translate(3, 4)
    assert a.geometry.position == Point2D(11, 12)
    assert doc.layout_pending
    assert b.geometry.position == Point2D(13, 54)
    assert not doc.layout_pending
    check_save(doc)


def _guard(plan):
    graph = plan.graph
    for obj, keys in (
        (graph, ("points", "edges", "incident", "labels", "_attachments")),
        (graph._topology, ("nodes", "bonds", "neighbors")),
        (plan, ("_resolved",)),
        (plan.contents, ("_members", "_owners", "_omitted", "_hidden", "_indexed")),
        (plan.extents, ("_boxes",)),
    ):
        for key in keys:
            setattr(obj, key, IndexedOnly(getattr(obj, key)))


@pytest.mark.parametrize("size", [12, 300])
def test_one_vertex_of_a_long_chain_updates_only_neighbors_and_the_extent_path(size, monkeypatch):
    nodes = "".join(f'<n id="{i}" p="{i * 20} 20"/>' for i in range(1, size + 1))
    bonds = "".join(f'<b B="{i}" E="{i + 1}"/>' for i in range(1, size))
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 200 40"><page><fragment BoundingBox="0 0 200 40">'
        f"{nodes}{bonds}</fragment></page></CDXML>"
    )
    page = doc.pages[0]
    atom = doc.get(size // 2)
    old = resolve_page(page)
    drawing = doc._fields.layout.model.drawing
    before = drawing.page(page)
    _guard(before)
    events = trace_geometry(monkeypatch)
    with patch.object(measure, "_member", wraps=measure._member) as measured:
        for i in range(6):
            atom.geometry.translate(0, 1)
            assert atom.position.y == 21 + i
            updated = drawing.page(page)
            assert updated.graph._topology is before.graph._topology
            assert isinstance(updated._resolved, IndexedOnly)
            assert isinstance(updated.graph.edges, IndexedOnly)
    assert events[PagePlan] <= 7 * 6
    assert measured.call_count <= 8 * 6
    assert old[atom].anchor.y == 20
    check_save(doc)


@pytest.mark.parametrize("figure", ["FigS27", "FigS31"])
def test_warm_single_atom_edit_never_enumerates_the_prior_sheet(figure, monkeypatch):
    doc = CDXMLDocument.from_file(FIXTURES / f"literature/feng-2026/{figure}.cdxml")
    page = doc.pages[0]
    atom = next(n for n in doc.find(Node) if n.parent.parent is page and n.position)
    initial = resolve_page(page)
    drawing = doc._fields.layout.model.drawing
    _guard(drawing.page(page))
    events = trace_geometry(monkeypatch)
    atom.geometry.translate(5, 2)
    assert atom.position.x == initial[atom].anchor.x + 5
    assert 0 < events[PagePlan] < 20
    events.clear()
    first = doc.to_svg(strict=True)
    doc.find(Bond)[0].color = 1
    svg = doc.to_svg(strict=True)
    assert not events
    assert first != svg
    check_save(doc)


def test_bond_color_skips_pending_placements_and_text_color_only_repaints_its_host(monkeypatch):
    doc = CDXMLDocument.from_string(
        ISLANDS.replace(
            "<CDXML>", '<CDXML><colortable><color r="1" g="0" b="0"/></colortable>'
        ).replace("</page>", '<t id="22" p="20 32"><s>Hello</s></t></page>')
    )
    doc.to_svg(strict=True)
    events = trace_geometry(monkeypatch)
    doc.get(4).geometry.translate(3, 1)
    doc.get(3).color = 2
    assert doc.layout_pending and not events
    assert 'stroke="#ff0000"' in doc.to_svg(strict=True)
    events.clear()
    doc.get(22).runs[0].color = 2
    assert 'fill="#ff0000"' in doc.to_svg(strict=True)
    assert events[PagePlan] == 1
    assert not events[Network] and not events[Reflow]
    check_save(doc)


@pytest.mark.parametrize("owner", ["atom", "text", "run"])
def test_missing_glyph_color_updates_diagnostics_as_well_as_the_svg(owner):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0" Element="8"/>'
        '<n id="2" p="35 0"/><b B="1" E="2"/></fragment>'
        '<t id="4" p="0 40"><s>Hi</s></t></page></CDXML>'
    )
    page = doc.pages[0]
    text = doc.get(4)
    target = {"atom": doc.get(1), "text": text, "run": text.runs[0]}[owner]
    first = resolve_page(page)
    target.color = 99
    warm = resolve_page(page)
    assert not first.issues
    assert warm.issues and all("missing color 99" in i.message for i in warm.issues)
    doc.clear_geometry_cache()
    assert warm.issues == resolve_page(page).issues
    target.color = 1
    assert not resolve_page(page).issues
    check_save(doc)


@pytest.mark.parametrize("where", ["pose", "crop"])
def test_failed_inherited_motion_rolls_back_the_whole_revision(monkeypatch, where):
    doc = CDXMLDocument.from_string(SCENE)
    before = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    model = doc._fields.layout.model
    publish = model.poses.inherit

    def fail_pose(*args):
        publish(*args)
        raise RuntimeError("after installing the new parent axes")

    def fail_crop(owner, key):
        if owner is doc.root:
            raise RuntimeError("after publishing the outer frame")

    with monkeypatch.context() as hooks:
        if where == "pose":
            hooks.setattr(model.poses, "inherit", fail_pose)
        else:
            observe_placements(hooks, fail_crop)
        doc.get(2).geometry.translate(5, 5)
        with pytest.raises(MutationError, match="rolled back"):
            doc.to_svg(strict=True)
    assert not model.poses and not model.edited
    assert not doc.layout_pending and not model.state
    doc.clear_geometry_cache()
    assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == before
    assert doc.get(6).end is doc.get(5)


@pytest.mark.parametrize("warm", [False, True])
def test_outer_caption_follows_an_inner_groups_inherited_translation(warm):
    xml = LABEL.replace("<graphic", '<group id="2"><graphic').replace(
        '0 0 50 0"/>', '0 0 50 0"/></group>'
    )
    doc = CDXMLDocument.from_string(xml)
    if warm:
        resolve_page(doc.pages[0])
    doc.get(2).geometry.translate(10, 2)
    assert doc.get(8).position == doc.get(10).geometry.position == Point2D(37, 6)
    assert doc.get(10).positioning_offset == Point2D(2, 4)
    check_save(doc)
