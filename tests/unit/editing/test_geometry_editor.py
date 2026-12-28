"""Public geometry edits must be atomic and share the ordinary OM and its indexes."""

from __future__ import annotations

import math

import pytest
from tests.unit.layout.faults import observe_placements
from tests.unit.svg.support import SAVED

from cdxml_om import (
    Arrow,
    Bond,
    BoundingBox,
    CDXMLDocument,
    CDXMLElement,
    Curve,
    Fragment,
    GeometryEditor,
    Group,
    MutationError,
    Node,
    NodeGeometry,
    Point2D,
    Point3D,
)
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.geometry import coordinates_of, resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.layout.engine import Reflow

SCENE = (
    '<CDXML BoundingBox="0 -1 40 1" WindowPosition="5 20" PrintMargins="1 2 3 4" LineWidth="2">'
    '<page id="1" BoundingBox="0 0 400 600"><group id="2" BoundingBox="0 -1 40 1">'
    '<group><fragment id="3" BoundingBox="0 -1 40 1">'
    '<n id="4" p="0 0" xyz="0.00 0,7" Geometry="1" vendor="keep"/>'
    '<n id="5" p="40 0"/><b id="6" B="4" E="5"/></fragment></group></group></page></CDXML>'
)

# A tracked bond annotation needs the chemical geometry of its host.
ANNOTATED = SCENE.replace(
    'E="5"/>',
    'E="5"><objecttag Name="r" PositioningType="offset" '
    'PositioningOffset="2 4" Tracking="yes"/></b>',
)


def test_geometry_and_atom_configuration_are_distinct_and_round_trip():
    doc = CDXMLDocument.from_string(SCENE)
    node = doc.get(Node, 4)
    original = doc.to_string()
    handle = node.geometry
    assert isinstance(handle, GeometryEditor)
    assert handle.coordinates == coordinates_of(node)
    assert handle.position == handle.absolute_position == Point2D(0, 0)
    assert node.node_geometry is NodeGeometry.VALUE_1
    assert doc.to_string() == original
    handle.position = (12, 6)
    assert node.position == Point2D(12, 6)
    assert node.xyz == Point3D(12, 6, 7)
    assert node.raw_attributes["xyz"] == "12.00 6,7"
    assert node.raw_attributes["vendor"] == "keep"
    handle.translate(-2, -1)
    assert handle.position == Point2D(10, 5)
    assert resolve_page(doc.pages[0])[node].anchor == handle.position
    node.position = (11, 4)
    assert handle.position == Point2D(11, 4)
    other = CDXMLDocument.from_string(doc.to_string())
    assert other.get(Node, 4).node_geometry is NodeGeometry.VALUE_1
    assert other.to_svg(strict=True) == doc.to_svg(strict=True)
    created = node.parent.nodes.create(node_geometry=NodeGeometry.TETRAHEDRAL)
    created.geometry.position = (1, 2)
    assert created.raw_attributes["Geometry"] == "Tetrahedral"
    assert created.position == Point2D(1, 2)


def test_composition_is_one_edit_with_one_old_and_one_new_graph(monkeypatch):
    _check_composition(monkeypatch, ANNOTATED, graphs_expected=2)


def test_inheriting_a_group_with_saved_bounds_needs_no_graph_to_fit_the_crop(monkeypatch):
    _check_composition(monkeypatch, SCENE, graphs_expected=0)


def _check_composition(monkeypatch, source, graphs_expected):
    doc = CDXMLDocument.from_string(source)
    page = doc.pages[0]
    outer = page.groups[0]
    fragment = doc.get(Fragment, 3)
    a, b = fragment.nodes
    bond = fragment.bonds[0]
    saved = (page.bounding_box, doc.root.print_margins, doc.root.window_position)
    commits, solves, graphs = [], [], set()
    commit = MutationPlan.commit
    solve = Reflow.__call__
    graph = PagePlan.graph.fget

    def track_commit(self):
        commits.append(self)
        return commit(self)

    def track_layout(self, *args):
        result = solve(self, *args)
        # Even after solving, the OM still exposes the state before this gesture.
        solves.append(
            ((a.position, b.position), (result.coords.anchor(a), result.coords.anchor(b)))
        )
        return result

    def track_graph(self):
        graphs.add(self)
        return graph(self)

    with monkeypatch.context() as local:
        local.setattr(MutationPlan, "commit", track_commit)
        local.setattr(Reflow, "__call__", track_layout)
        local.setattr(PagePlan, "graph", property(track_graph))
        # Duplicates, ancestors and shared atoms must all be reduced before projection.
        doc.geometry(a, fragment, b, bond, outer, outer).translate(10, -6)
        assert doc.layout_pending and not solves and not graphs
        assert doc.root.bounding_box == BoundingBox(10, -7, 50, -5)
    assert not commits and not doc.layout_pending
    assert solves == [((Point2D(0, 0), Point2D(40, 0)), (Point2D(10, -6), Point2D(50, -6)))]
    assert len(graphs) == graphs_expected
    assert (
        fragment.bounding_box
        == outer.bounding_box
        == doc.root.bounding_box
        == BoundingBox(10, -7, 50, -5)
    )
    assert outer.groups[0].bounding_box is None
    assert outer.geometry.position == Point2D(30, -6)
    outer.geometry.rotate(90)
    assert a.position == Point2D(30, -26)
    assert b.position == Point2D(30, 14)
    assert (
        fragment.bounding_box
        == outer.bounding_box
        == doc.root.bounding_box
        == BoundingBox(29, -26, 31, 14)
    )
    page.geometry.scale(1.5, origin=(0, 0))
    assert a.position == Point2D(45, -39)
    assert b.position == Point2D(45, 21)
    assert a.xyz == Point3D(45, -39, 7)
    assert saved == (page.bounding_box, doc.root.print_margins, doc.root.window_position)
    assert doc.root.bounding_box == BoundingBox(44, -39, 46, 21)
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


def test_bond_endpoint_edit_and_disjoint_selection_use_the_real_atoms():
    doc = CDXMLDocument.from_string(SCENE)
    line = doc.get(Bond, 6)
    node = line.end
    doc.geometry(node, line).translate(5, 4)
    assert line.begin.position == line.geometry.tail == Point2D(5, 4)
    assert node.position == line.geometry.head == Point2D(45, 4)
    line.geometry.tail = (10, 2)
    line.geometry.head = (54, 2)
    assert line.begin.position == Point2D(10, 2)
    assert node.position == Point2D(54, 2)
    assert doc.references_to(node)[0].source is line
    assert doc.get(Fragment, 3).bounding_box == BoundingBox(10, 1, 54, 3)
    assert doc.pages[0].groups[0].geometry.bounds == doc.root.bounding_box


def test_layout_tracks_atom_label_once_and_disabled_mode_only_writes_controls():
    doc = CDXMLDocument.from_file(SAVED / "B01.cdxml")
    node = doc.get(Node, 14637)
    label = node.texts[0]
    label_point, before = label.position, label.bounding_box
    fragment = node.parent
    fragment.geometry.translate(1.25, 2.5)
    assert label.position == Point2D(
        round(label_point.x + 1.25, 10), round(label_point.y + 2.5, 10)
    )
    assert label.bounding_box.left == pytest.approx(before.left + 1.25)
    saved = label.position, label.bounding_box, fragment.bounding_box, doc.root.bounding_box
    doc.auto_layout = False
    x = node.position.x
    fragment.geometry.translate(-8, 4)
    assert node.position.x == x - 8
    assert saved == (
        label.position,
        label.bounding_box,
        fragment.bounding_box,
        doc.root.bounding_box,
    )


def test_mutation_never_requires_svg_raw_access_or_serialization(monkeypatch):
    doc = CDXMLDocument.from_string(SCENE)
    group = doc.get(Group, 2)

    def stop(*args, **kwargs):
        pytest.fail("unexpected document conversion")

    for name in ("raw_attributes", "raw_element"):
        monkeypatch.setattr(CDXMLElement, name, property(stop))
    for name in ("to_string", "to_svg", "from_string", "from_file"):
        monkeypatch.setattr(CDXMLDocument, name, stop)
    group.geometry.rotate(90, origin=(0, 0))
    assert group.geometry.position == Point2D(0, 20)
    assert doc.get(Node, 5).position == Point2D(0, 40)


def test_noops_preserve_spelling_and_no_partial_failures():
    doc = CDXMLDocument.from_string(SCENE)
    group = doc.get(Group, 2)
    original = doc.to_string()
    group.geometry.translate(0, 0)
    group.geometry.rotate(-720)
    group.geometry.scale(1)
    group.geometry.position = group.geometry.position
    assert doc.to_string() == original
    for invalid in [0, -1, math.nan, math.inf, False, "2"]:
        with pytest.raises((ValueError, TypeError)):
            group.geometry.scale(invalid)
        assert doc.to_string() == original
    for invalid in [(1, math.inf), (True, 1), (1,), None, (1, "4")]:
        with pytest.raises((ValueError, TypeError)):
            group.geometry.position = invalid
    with pytest.raises(ValueError):
        group.geometry.rotate(math.nan)
    with pytest.raises(MutationError):
        group.geometry.scale(1e308)
    assert doc.to_string() == original


@pytest.mark.parametrize("where", ["primary", "derived"])
def test_failure_rolls_back_controls_derived_fields_caches_and_links(monkeypatch, where):
    doc = CDXMLDocument.from_string(ANNOTATED)
    original = doc.to_string()
    a, b = doc.get(Fragment, 3).nodes
    action = doc.get(Group, 2).geometry

    def fail(owner, key):
        if (key == Node.position.property_id and owner is b and where == "primary") or (
            key == Group.bounding_box.property_id
            and owner is doc.get(Group, 2)
            and where == "derived"
        ):
            raise RuntimeError("injected failure")

    with monkeypatch.context() as local:
        observe_placements(local, fail)
        action.translate(5, 5)
        with pytest.raises(MutationError, match="rolled back"):
            doc.to_svg(strict=True)
    assert doc.to_string() == original
    assert doc.get(Node, 4) is a and doc.get(Node, 5) is b
    assert doc.get(Bond, 6).begin is a and doc.references_to(b)[0].source is doc.get(Bond, 6)
    action.translate(5, 5)
    reference = CDXMLDocument.from_string(ANNOTATED)
    reference.get(Group, 2).geometry.translate(5, 5)
    assert doc.to_string() == reference.to_string()


def test_foreign_detached_and_stale_handles_cannot_write():
    doc = CDXMLDocument.from_string(SCENE)
    other = CDXMLDocument.from_string(SCENE)
    node = doc.get(Node, 4)
    with pytest.raises(MutationError, match="different document"):
        doc.geometry(node, other.get(Node, 4)).translate(1, 1)
    with pytest.raises(MutationError):
        doc.geometry().translate(1, 1)
    text = doc.pages[0].texts.create(position=(2, 3))
    handle = text.geometry
    doc.delete(text)
    with pytest.raises(MutationError, match="detached"):
        handle.translate(1, 2)
    node.raw_element.tag = "t"
    doc.reindex()
    with pytest.raises(MutationError, match="stale"):
        node.geometry.translate(1, 2)


def test_curve_and_arrow_controls_preserve_depth_and_inactive_spatial_data():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><arrow Head3D="10 0 1" Tail3D="0 0 7" BoundingBox="-.3 -.3 10.3 .3"/>'
        '<curve CurvePoints3D="-5 0 1 0 0 2 0 20 3 20 20 4 20 0 5 25 0 6" '
        'BoundingBox="-0.3 -0.3 20.3 15.3"/></page></CDXML>'
    )
    arrow = doc.find(Arrow)[0]
    curve = doc.find(Curve)[0]
    arrow.geometry.head = (20, 2)
    arrow.geometry.tail = (1, 2)
    assert arrow.head_3d == Point3D(20, 2, 1)
    assert arrow.tail_3d == Point3D(1, 2, 7)
    assert arrow.bounding_box == BoundingBox(0.7, 1.7, 20.3, 2.3)
    arrow.geometry.position = (15, 0)
    assert arrow.geometry.head == Point2D(24.5, 0)
    assert arrow.geometry.tail == Point2D(5.5, 0)
    curve.geometry.points = [(p.x, p.y + 3) for p in curve.geometry.points]
    assert curve.curve_points is None
    assert curve.bounding_box == BoundingBox(-0.3, 2.7, 20.3, 18.3)
    curve.geometry.rotate(90, origin=(0, 0))
    assert curve.curve_points_3d[3] == Point3D(-23, 20, 4)
    assert tuple(p.z for p in curve.curve_points_3d) == (1, 2, 3, 4, 5, 6)
    assert curve.bounding_box == BoundingBox(-18.3, -0.3, -2.7, 20.3)
    before = doc.to_string()
    with pytest.raises(MutationError, match="depths"):
        curve.geometry.points = curve.geometry.points[:3] * 3
    assert doc.to_string() == before
