"""Committed component controls and their effective page geometry."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from tests.unit.svg.support import COLLECTED, SAVED

from cdxml_om import (
    Arrow,
    BioShape,
    Bond,
    BoundingBox,
    CDXMLDocument,
    ColoredMolecularArea,
    EmbeddedObject,
    MutationError,
    Node,
    PlasmidMap,
    PlasmidMarker,
    Point2D,
    Point3D,
    TLCSpot,
)
from cdxml_om.geometry import resolve_page


def _example(content):
    return CDXMLDocument.from_string(f"<CDXML><page>{content}</page></CDXML>")


def _reload(doc):
    original = doc.to_string()
    restored = CDXMLDocument.from_string(original)
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    assert doc.to_string() == original
    return restored


def test_rotating_a_box_promotes_axes_and_keeps_its_directed_corner_order():
    doc = _example(
        '<graphic GraphicType="Rectangle" BoundingBox="20 0 0 10"/>'
        '<graphic GraphicType="Oval" BoundingBox="10 5 0 5" Center3D="0 5 7" '
        'MajorAxisEnd3D="10 5 -1" MinorAxisEnd3D="0 8 2"/>'
    )
    rect, oval = doc.graphics
    rect.geometry.rotate(90)
    assert rect.center_3d == Point3D(10, 5, 0)
    assert rect.major_axis_end_3d == Point3D(10, 15, 0)
    assert rect.minor_axis_end_3d == Point3D(5, 5, 0)
    assert rect.bounding_box == BoundingBox(15, -5, 5, 15)
    oval.geometry.rotate(90)
    assert oval.geometry.position == Point2D(0, 5)
    assert oval.major_axis_end_3d == Point3D(0, 15, -1)
    assert oval.minor_axis_end_3d == Point3D(-3, 5, 2)
    assert oval.bounding_box == BoundingBox(0, 15, 0, 5)
    _reload(doc)


def test_legacy_arc_controls_solve_for_center_and_keep_unedited_endpoint():
    doc = _example('<graphic GraphicType="Arc" AngularSize="90" BoundingBox="10 0 0 0"/>')
    arc = doc.graphics[0]
    assert arc.geometry.tail == Point2D(0, -10)
    arc.geometry.head = (20, 0)
    assert arc.geometry.head == Point2D(20, 0)
    assert arc.geometry.tail == Point2D(0, -10)
    assert arc.bounding_box == BoundingBox(20, 0, 5, 5)
    arc.geometry.tail = (0, -20)
    assert arc.geometry.head == Point2D(20, 0)
    assert arc.bounding_box == BoundingBox(20, 0, 0, 0)
    assert arc.head_3d is None and arc.tail_3d is None
    _reload(doc)
    arc.angular_size = 0
    before = doc.to_string()
    with pytest.raises(MutationError, match="zero-sweep"):
        arc.geometry.head = (0, 16)
    assert doc.to_string() == before


def test_image_rotation_and_placement_use_different_frames():
    doc = CDXMLDocument.from_file(SAVED / "B40.cdxml")
    image = doc.get(EmbeddedObject, 2)
    old_box = image.bounding_box
    old_png = image.png
    image.geometry.rotate(90)
    assert image.bounding_box == old_box
    assert image.geometry.position == Point2D(270, 360)
    assert image.rotation_angle == 90 * 65536
    assert image.geometry.bounds == doc.root.bounding_box == BoundingBox(262, 344, 278, 376)
    assert 'transform="rotate(90 270 360)"' in doc.to_svg(strict=True)
    copy = _reload(doc).get(EmbeddedObject, 2)
    copy.geometry.scale(2)
    assert copy.geometry.bounds == BoundingBox(254, 328, 286, 392)
    assert copy.png == old_png


def test_captions_keep_their_own_baseline_convention_and_rich_run_sizes():
    doc = _example(
        '<t p="20 30" BoundingBox="20 19 40 33"><s size="12">A</s><s size="8">B</s></t>'
        '<t BoundingBox="20 22 40 33"><s size="10">X</s></t>'
    )
    with_point, by_box = doc.texts
    assert with_point.geometry.position == by_box.geometry.position == Point2D(20, 30)
    doc.geometry(*doc.texts).rotate(90, origin=(0, 0))
    assert with_point.rotation_angle == by_box.rotation_angle == 90 * 65536
    assert with_point.position == by_box.geometry.position == Point2D(-30, 20)
    assert by_box.position is None and by_box.bounding_box.top == 12
    doc.pages[0].geometry.scale(1.5, origin=(0, 0))
    assert with_point.position == by_box.geometry.position == Point2D(-45, 30)
    assert [r.size for r in with_point.runs] == [18, 12]
    assert by_box.runs[0].size == 15
    _reload(doc)


def test_molecular_area_bond_and_atom_share_vertices_but_not_unrelated_neighbors():
    doc = _example(
        '<fragment><n id="1" p="0 0"/><n id="2" p="20 0"/><n id="3" p="0 20"/>'
        '<n id="4" p="50 0"/><b id="5" B="1" E="2"/><b id="6" B="2" E="3"/>'
        '<b id="7" B="3" E="1"/><b id="8" B="2" E="4"/>'
        '<ColoredMolecularArea id="9" BasisObjects="7 5 6" bgcolor="0"/></fragment>'
    )
    area = doc.get(ColoredMolecularArea, 9)
    a, b, c, d = doc.find(Node)
    selection = doc.geometry(a, area, doc.get(Bond, 5), b)
    assert selection.position == Point2D(10, 10)
    selection.rotate(90)
    assert [v.position for v in (a, b, c)] == [Point2D(20, 0), Point2D(20, 20), Point2D(0, 0)]
    area.geometry.translate(5, 5)
    assert d.position == Point2D(50, 0)
    assert area.geometry.bounds == BoundingBox(5, 5, 25, 25)
    assert doc.get(Bond, 8).geometry.tail == Point2D(25, 25)
    _reload(doc)


def test_diagram_captions_and_leaders_use_live_controllers_and_relative_offsets():
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-plasmid-map.cdxml")
    ring = doc.get(PlasmidMap, 37)
    marker = doc.get(PlasmidMarker, 2)
    text = marker.texts[0]
    leader = doc.get(Arrow, 48)
    head, tail = leader.geometry.head, leader.geometry.tail
    assert text.geometry.relative_position == marker.positioning_offset
    original = doc.to_string()
    for item in (ring.texts[0], ring.graphics[0], leader):
        assert item.geometry.controlled_by is (marker if item is leader else ring)
        with pytest.raises(MutationError, match="controlled by"):
            item.geometry.translate(10, 5)
        assert doc.to_string() == original
    text.geometry.relative_position = (-2.4, -172.54)
    assert marker.positioning_offset == Point2D(-2.4, -172.54)
    assert text.position == Point2D(296.1, 25.96)
    assert leader.geometry.head == head and leader.geometry.tail != tail
    saved = _reload(doc)
    assert saved.get(Arrow, 48).geometry.tail == leader.geometry.tail
    ring.geometry.translate(30, -40)
    assert text.geometry.relative_position == marker.positioning_offset == Point2D(-2.4, -172.54)
    assert text.position == Point2D(326.1, -14.04)
    _reload(doc)


def test_automatic_tlc_label_reports_actual_placement_and_rejects_stale_fallback_edits():
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    spot = doc.get(TLCSpot, 41)
    label = spot.object_tags[0].texts[0]
    label.position = (500, 400)
    before = doc.to_string()
    assert label.geometry.controlled_by is spot
    assert label.geometry.position == resolve_page(doc.pages[0])[label].anchor != label.position
    with pytest.raises(MutationError, match="controlled by"):
        label.geometry.position = (15, 25)
    assert doc.to_string() == before


def test_d82_ionic_label_follows_the_atom_instead_of_its_unused_fallback():
    doc = CDXMLDocument.from_file(COLLECTED.parent / "controls/inputs/D82.cdxml")
    atom = doc.get(Node, 3)
    label = atom.texts[0]
    start = label.geometry.position
    assert label.geometry.controlled_by is atom
    assert start != label.position
    original = doc.to_string()
    with pytest.raises(MutationError, match="controlled by Node"):
        label.geometry.position = (217, 242)
    assert doc.to_string() == original
    atom.geometry.translate(0, -12)
    assert label.position == Point2D(217, 242)
    assert astuple(label.geometry.position) == pytest.approx((start.x, start.y - 12), abs=1e-10)
    assert _reload(doc).get(Node, 3).texts[0].geometry.position == label.geometry.position


@pytest.mark.parametrize("via_geometry", [False, True])
def test_n45_moving_a_polymer_bracket_carries_its_repeat_label_once(via_geometry):
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-polymer-brackets.cdxml")
    bracket, other = doc.graphics
    label = bracket.object_tags[0].texts[0]
    assert label.plain_text == "n"
    offset = label.geometry.relative_position
    prior = other.bounding_box
    original = doc.to_svg(strict=True)
    if via_geometry:
        bracket.geometry.translate(0, -12)
    else:
        bracket.bounding_box = (209.62, 108.88, 209.62, 131.75)
    assert bracket.bounding_box == BoundingBox(209.62, 108.88, 209.62, 131.75)
    assert other.bounding_box == prior
    assert label.position == Point2D(211.8, 134.05)
    assert label.bounding_box == BoundingBox(211.8, 129.45, 215.95, 134.05)
    assert label.geometry.relative_position == offset
    restored = _reload(doc)
    moved = restored.graphics[0]
    restored.geometry(moved, moved.object_tags[0].texts[0]).translate(0, 12)
    assert restored.to_svg(strict=True) == original


def test_assigning_a_spatial_only_atom_a_page_position_preserves_depth():
    doc = _example('<fragment><n xyz="1 2 33"/></fragment>')
    atom = doc.find(Node)[0]
    atom.geometry.position = (35, 40)
    assert atom.position == Point2D(35, 40)
    assert atom.xyz == Point3D(35, 40, 33)
    assert resolve_page(doc.pages[0])[atom].anchor == atom.position
    _reload(doc)


def test_rotated_plate_and_biological_shape_keep_usable_controls_after_reload():
    doc = _example(
        '<tlcplate BoundingBox="10 12 40 62"/>'
        '<bioshape BioShapeType="Receptor" BoundingBox="10 12 40 62"/>'
    )
    page = doc.pages[0]
    page.geometry.rotate(90, origin=(0, 0))
    plate = page.tlc_plates[0]
    shape = doc.find(BioShape)[0]
    assert plate.top_left == Point2D(-12, 10)
    assert plate.bottom_right == Point2D(-62, 40)
    assert shape.xyz == Point3D(-37, 25, 0)
    assert shape.major_axis_end_3d == Point3D(-37, 40, 0)
    assert shape.minor_axis_end_3d == Point3D(-62, 25, 0)
    assert astuple(shape.geometry.bounds) == pytest.approx((-62.3, 9.7, -11.7, 40.3))
    _reload(doc)


def test_missing_map_center_uses_its_circle_as_a_live_placement_control():
    doc = _example(
        '<plasmidmap NumberBasePairs="100"><graphic GraphicType="Oval" '
        'BoundingBox="10 10 30 30" Center3D="20 20 0" MajorAxisEnd3D="30 20 0" '
        'MinorAxisEnd3D="20 30 0"/></plasmidmap>'
    )
    ring = doc.find(PlasmidMap)[0]
    assert ring.geometry.controlled_by is ring.graphics[0]
    assert ring.geometry.position == Point2D(20, 20)
    ring.geometry.translate(4, 5)
    assert ring.position is None
    assert ring.graphics[0].center_3d == Point3D(24, 25, 0)
    assert ring.geometry.position == Point2D(24, 25)
    _reload(doc)


def test_a_saved_frame_can_position_an_empty_container():
    doc = _example('<group BoundingBox="0 0 30 10"><fragment BoundingBox="0 0 30 10"/></group>')
    group = doc.groups[0]
    group.geometry.translate(4, 5)
    assert group.geometry.position == Point2D(19, 10)
    assert group.bounding_box == group.fragments[0].bounding_box == BoundingBox(4, 5, 34, 15)
    group.geometry.rotate(90)
    assert group.bounding_box == group.fragments[0].bounding_box == BoundingBox(14, -5, 24, 25)
