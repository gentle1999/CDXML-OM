"""The coordinate vocabulary covers the schema and is independent of SVG."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError

import pytest
from tests.paths import ROOT

from cdxml_om import BoundingBox, CDXMLDocument, Point2D, Point3D
from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.geometry import Role, coordinates_of
from cdxml_om.geometry.coordinates import COORDINATES, STORED, binding_for
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION
from cdxml_om.geometry.primitives import Vec
from cdxml_om.layout import Layout


def test_every_typed_coordinate_has_one_binding():
    codecs = {"point_2d", "point_3d", "bounding_box", "curve_points2d", "curve_points3d"}
    expected = {
        (OBJECT_BY_SPEC_ID[key], prop_id, prop.name)
        for key, spec in OBJECT_METADATA.items()
        for prop_id, prop in spec.properties.items()
        if prop.codec in codecs
    }
    actual = [(cls, slot.property_id, slot.name) for slot in COORDINATES for cls in slot.owners]
    assert len({slot.property_id for slot in COORDINATES}) == len(COORDINATES)
    assert len(actual) == len(expected)
    assert set(actual) == expected
    assert all(getattr(cls, name).property_id == key for cls, key, name in actual)


def test_layout_and_drawing_use_the_same_coordinate_reader():
    """Reading an OM descriptor directly would bypass uncommitted placements."""
    fields = {slot.name for slot in COORDINATES}
    package = ROOT / "src/cdxml_om"
    direct = []
    for layer in ("geometry", "svg", "layout"):
        for file in (package / layer).rglob("*.py"):
            if file.parent == package / "geometry/coordinates":
                continue
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Attribute) and node.attr in fields:
                    direct.append((file.relative_to(package), node.lineno, node.attr))
    assert direct == []


def _fields(item):
    return {c.name: c for c in coordinates_of(item)}


def test_coordinates_are_typed_snapshots_including_absent_controls():
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 40 15" WindowPosition="10 12" PrintMargins="1 2 3 4">'
        '<page BoundingBox="0 0 600 800"><fragment><n p="01.0 2.00" xyz="5 6 7"/></fragment>'
        '<graphic GraphicType="Line" BoundingBox="20 10 1 2"/>'
        '<t p="7 6"><s>test</s></t></page></CDXML>'
    )
    before = doc.to_string()
    page = doc.pages[0]
    node = page.fragments[0].nodes[0]
    assert _fields(node)["position"].value == Point2D(1, 2)
    assert _fields(node)["position"].role is Role.ANCHOR
    assert _fields(node)["xyz"].value == Point3D(5, 6, 7)
    assert _fields(page.texts[0])["position"].role is Role.BASELINE
    assert _fields(doc.root)["bounding_box"].role is Role.BOUNDS
    assert _fields(doc.root)["print_margins"].role is Role.SETTINGS
    assert _fields(doc.root)["window_position"].role is Role.SETTINGS
    assert _fields(page)["bounding_box"].role is Role.SHEET
    assert _fields(page)["bounds_in_parent"].role is Role.CELL
    assert _fields(page)["bounds_in_parent"].value is None
    assert binding_for(page, POSITION.property_id) is None
    with pytest.raises(TypeError):
        STORED.box(node)
    graphic = page.graphics[0]
    old = _fields(graphic)["bounding_box"]
    assert old.role is Role.HANDLES and old.value == BoundingBox(20, 10, 1, 2)
    with pytest.raises(FrozenInstanceError):
        old.value = None
    assert doc.to_string() == before
    graphic.head_3d = (12, 18, 1)
    graphic.tail_3d = (2, 8, 5)
    assert _fields(graphic)["bounding_box"].role is Role.BOUNDS
    assert old.role is Role.HANDLES
    assert STORED.endpoints(graphic).start == Vec(2, 8)
    assert STORED.endpoints(graphic).end == Vec(12, 18)


def test_temporary_coordinates_accumulate_and_cancel_without_changing_the_om():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><t p="1 2" BoundingBox="0 0 8 4"><s>Hi</s></t></page></CDXML>'
    )
    text = doc.pages[0].texts[0]
    original = doc.to_string()
    plan = Layout()
    plan.translate(text, Vec(4, 5))
    plan.translate(text, Vec(6, 7))
    assert plan.coords.anchor(text) == Point2D(11, 14)
    assert plan.coords.box(text) == BoundingBox(10, 12, 18, 16)
    assert {c.name: c.value for c in plan.coords.of(text)} == {c.name: c.value for c in plan}
    assert list(plan) == list(plan.coords.of(text))
    assert STORED.anchor(text) == text.position == Point2D(1, 2)
    assert doc.to_string() == original
    plan.translate(text, Vec(-10, -12))
    assert not list(plan)
    assert tuple(plan.coords.of(text)) == coordinates_of(text)
    assert doc.to_string() == original


def test_write_rules_distinguish_placement_sheet_controls_and_bounds():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic GraphicType="Bracket" BoundingBox="20 10 0 0"/>'
        '<tlcplate BoundingBox="0 0 10 30"/><arrow Head3D="1 0 0" Tail3D="0 0 0"/>'
        "</page></CDXML>"
    )
    page = doc.pages[0]
    plan = Layout()
    new = BoundingBox(2, 4, 6, 8)
    assert BOX.role(page.tlc_plates[0]) is Role.PLACEMENT
    for item in (page, page.graphics[0], page.tlc_plates[0]):
        with pytest.raises(ValueError, match="derived frame"):
            plan.resize(item, new)
    with pytest.raises(ValueError, match="directed"):
        plan.set_handles(page.arrows[0], new)
    assert not list(plan)


def test_pending_controls_change_the_role_seen_by_layout_without_changing_stored_snapshots():
    from cdxml_om.geometry.coordinates.bindings import HEAD, TAIL

    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic GraphicType="Line" BoundingBox="10 20 0 0"/>'
        '<t BoundingBox="10 10 30 20"><s>x</s></t></page></CDXML>'
    )
    line, text = doc.pages[0].graphics[0], doc.texts[0]
    original = doc.to_string()
    plan = Layout()
    model = plan.coords
    plan.set_handles(line, BoundingBox(12, 20, 0, 0))
    first = next(iter(plan))
    assert first.role is Role.HANDLES
    model.set(line, HEAD, Point3D(5, 7, 0))
    assert model.role(line) is Role.HANDLES
    model.set(line, TAIL, Point3D(-1, 2, 0))
    assert model.role(line) is Role.BOUNDS
    assert model.handles(line) is None
    assert first.role is Role.HANDLES
    assert next(iter(plan)).role is Role.BOUNDS
    assert next(c for c in model.of(line) if c.slot is BOX).role is Role.BOUNDS
    plan.resize(line, BoundingBox(-1, 2, 5, 7))
    with pytest.raises(ValueError):
        plan.set_handles(line, BoundingBox(1, 3, 5, 7))
    model.set(line, HEAD, None)
    assert model.role(line) is Role.HANDLES
    assert model.role(text) is Role.PLACEMENT
    model.set(text, POSITION, Point2D(10, 15))
    assert model.role(text) is Role.BOUNDS
    plan.resize(text, BoundingBox(9, 5, 16, 16))
    assert STORED.role(text) is Role.PLACEMENT
    assert doc.to_string() == original


def test_pending_node_and_cell_positions_invalidate_resolved_edges_and_parent_table():
    from cdxml_om.geometry.coordinates.bindings import CELL

    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0"/><n id="2" p="30 0"/>'
        '<b B="1" E="2"/></fragment><table><page BoundsInParent="0 0 50 50"/>'
        "</table></page></CDXML>"
    )
    page = doc.pages[0]
    table = page.tables[0]
    atom = page.fragments[0].nodes[1]
    edge = page.fragments[0].bonds[0]
    original = doc.to_string()
    plan = Layout()
    result = plan.page(page)
    layers = result.layers()
    graph = result.graph
    old_box = result.frame(table)
    assert graph.edges[edge].b == Vec(30, 0)
    plan.coords.set(atom, POSITION, Point2D(0, 40))
    assert result.graph.edges[edge].b == Vec(0, 40)
    assert result.layers() != layers
    assert result.frame(edge).bottom >= 40
    plan.coords.set(atom, POSITION, Point2D(30, 0))
    assert result.graph.edges[edge].b == Vec(30, 0)
    assert result.layers() == layers
    plan.coords.set(table.pages[0], CELL, BoundingBox(100, 70, 150, 120))
    assert result.frame(table).left == pytest.approx(old_box.left + 100)
    assert result.frame(table).top == pytest.approx(old_box.top + 70)
    assert doc.to_string() == original


def test_dimensions_and_modes_share_the_binding_index_but_stay_out_of_spatial_snapshots():
    from cdxml_om.geometry.coordinates.bindings import DIMENSIONS, MODES

    controls = (*COORDINATES, *DIMENSIONS, *MODES)
    assert len({slot.property_id for slot in controls}) == len(controls)
    assert {s.name for s in DIMENSIONS} == {
        "rotation_angle",
        "label_size",
        "size",
        "ring_radius",
        "width",
        "height",
        "tail_value",
    }
    assert {s.name for s in MODES} == {"side", "tracking", "positioning_type"}
    for key in (*DIMENSIONS, *MODES):
        for kind in key.owners:
            assert getattr(kind, key.name).property_id == key.property_id
    doc = CDXMLDocument.from_string(
        '<CDXML><page><t RotationAngle="65536" p="3 1"><s size="20">Text</s></t></page></CDXML>'
    )
    text = doc.texts[0]
    assert "rotation_angle" not in _fields(text)
    for owner, name in ((text, "rotation_angle"), (text.runs[0], "size")):
        slot = next(s for s in DIMENSIONS if s.name == name)
        assert binding_for(owner, slot.property_id) is slot
        assert slot.read(owner) == getattr(owner, name)


def test_solvers_consume_the_active_view_and_component_dependencies():
    """A default argument can use STORED. A solver may not force a stored read."""
    root = ROOT / "src/cdxml_om"
    bypasses = []
    for layer in ("geometry/operations", "layout"):
        for path in (root / layer).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    if node.value.id == "STORED":
                        bypasses.append((path.relative_to(root), node.lineno, ast.unparse(node)))
                if layer == "layout" and isinstance(node, ast.Attribute):
                    if node.attr == "property_id" and isinstance(node.value, ast.Attribute):
                        bypasses.append((path.relative_to(root), node.lineno, ast.unparse(node)))
    assert not bypasses
