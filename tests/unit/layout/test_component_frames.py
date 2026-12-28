"""Automatic diagram frames, local coordinates and clipped embedded pages."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import COLLECTED, NS, by_id

from cdxml_om import (
    BioShape,
    BoundingBox,
    CDXMLDocument,
    Page,
    PlasmidMap,
    PlasmidMarker,
    Point2D,
    PositioningType,
    Table,
    TLCPlate,
    TLCSpot,
)
from cdxml_om.geometry import Role, coordinates_of
from cdxml_om.svg import render_page


@pytest.mark.parametrize(
    "name,kind,field,value",
    [
        ("advanced-bio-shape-pathway", BioShape, "major_axis_end_3d", (500, 132, 0)),
        ("advanced-tlc-plate", TLCPlate, "top_right", (700, 73)),
        ("advanced-plasmid-map", PlasmidMap, "position", (850, 30)),
        ("document-tables", Page, "bounds_in_parent", (65.4, 72.9, 905.77, 181.79)),
    ],
)
def test_outward_diagram_edits_reach_saved_ancestors_without_resizing_paper(
    name, kind, field, value
):
    doc = CDXMLDocument.from_file(COLLECTED / f"{name}.cdxml")
    sheet = doc.pages[0]
    owner = doc.find(Table)[0] if kind is Page else doc.find(kind)[0]
    target = owner.pages[0] if kind is Page else owner
    initial = getattr(target, field)
    old = doc.root.bounding_box
    spellings = [obj.raw_attributes.get("BoundingBox") for obj in (sheet, doc.root, owner, target)]
    setattr(target, field, value)
    frame = render_page(sheet, frame="content", padding=0, strict=True).bounds
    assert frame.right > old.right
    # Small pen allowances in an imported component survive remeasurement.
    allowance = {BioShape: 0.15, TLCPlate: 0.51}.get(kind, 0.0)
    assert doc.root.bounding_box.right == pytest.approx(frame.right + allowance, abs=0.0051)
    if spellings[2] is None:
        assert owner.bounding_box is None
    else:
        assert owner.bounding_box.right == doc.root.bounding_box.right
    assert sheet.raw_attributes["BoundingBox"] == spellings[0]
    if kind is Page:
        assert target.raw_attributes["BoundingBox"] == spellings[3]
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    assert not restored.validate().issues
    setattr(target, field, initial)
    assert [
        obj.raw_attributes.get("BoundingBox") for obj in (sheet, doc.root, owner, target)
    ] == spellings
    doc.auto_layout = False
    setattr(target, field, value)
    assert doc.root.bounding_box == old


def _group(contents):
    return CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 50 50"><page BoundingBox="0 0 600 800">'
        f'<group BoundingBox="0 0 50 50">{contents}</group></page></CDXML>'
    )


def test_position_only_box_is_never_its_own_expansion_input():
    doc = _group(
        '<tlcplate BoundingBox="5 5 45 45"><tlclane>'
        '<tlcspot Width="655360" Rf="0.5" ShowRf="yes"/></tlclane></tlcplate>'
    )
    plate = doc.find(TLCPlate)[0]
    assert next(c for c in coordinates_of(plate) if c.name == "bounding_box").role is Role.PLACEMENT
    plate.label_size = 80
    ink = render_page(doc.pages[0], frame="content", padding=0, strict=True).bounds
    assert doc.root.bounding_box.right == ink.right > 120
    assert plate.bounding_box == BoundingBox(5, 5, 45, 45)
    plate.label_size = 10
    assert doc.root.bounding_box == BoundingBox(0, 0, 50, 50)


def test_nested_label_and_border_edits_use_cell_local_coordinates():
    doc = _group(
        '<table BoundingBox="0 0 50 50"><page BoundsInParent="1 1 49 49">'
        '<border Side="right" LineWidth="1"/><t p="1 9"><s>x</s></t></page></table>'
    )
    table = doc.find(Table)[0]
    page = table.pages[0]
    page.texts[0].position = (800, 600)
    assert table.bounding_box == doc.root.bounding_box == BoundingBox(0, 0, 50, 50)
    page.borders[0].line_width = 10
    assert table.bounding_box == doc.root.bounding_box == BoundingBox(0, -4, 54, 54)
    assert page.bounds_in_parent == BoundingBox(1, 1, 49, 49)
    assert page.bounding_box is None
    page.borders[0].line_width = 1
    assert doc.root.bounding_box == BoundingBox(0, 0, 50, 50)


def test_unboxed_plate_inherits_new_pen_and_reacts_to_lane_membership():
    doc = _group('<tlcplate TopLeft="1 1" TopRight="49 1" BottomLeft="1 49" BottomRight="49 49" />')
    plate = doc.find(TLCPlate)[0]
    doc.root.line_width = 8
    assert doc.root.bounding_box == BoundingBox(-3, -3, 53, 53)
    assert plate.bounding_box is None
    lane = plate.tlc_lanes.create()
    lane.tlc_spots.create(rf=0.5, width=200 * 65536)
    assert doc.root.bounding_box.right >= 129
    plate.tlc_lanes.remove(lane)
    assert doc.root.bounding_box == BoundingBox(-3, -3, 53, 53)


def _svg_label(doc, oid):
    item = by_id(etree.fromstring(doc.to_svg(strict=True).encode()), oid).find(".//" + NS + "text")
    return (float(item.get("x")), float(item.get("y")))


@pytest.mark.parametrize("override", [False, True])
def test_rf_baseline_follows_the_effective_pen_and_can_still_track_the_spot(override):
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    plate = doc.find(TLCPlate)[0]
    spot = doc.get(TLCSpot, 41)
    tag = spot.object_tags[0]
    text = tag.texts[0]
    if override:
        plate.line_width = doc.root.line_width
    old = (doc.root.line_width, spot.rf, text.position, text.bounding_box, doc.root.bounding_box)
    doc.root.line_width = 7.2
    assert text.position == (old[2] if override else Point2D(122.36, 107.51))
    assert text.bounding_box.left == text.position.x
    spot.rf = 0.75
    assert _svg_label(doc, tag.id) == pytest.approx((text.position.x, text.position.y), abs=0.01)
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == doc.to_svg(strict=True)
    spot.rf = old[1]
    doc.root.line_width = old[0]
    assert (text.position, text.bounding_box, doc.root.bounding_box) == old[2:]


@pytest.mark.parametrize(
    "field,value", [("tracking", False), ("positioning_type", PositioningType.ABSOLUTE)]
)
def test_switching_to_a_saved_rf_position_refreshes_the_plate_and_viewport(field, value):
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    plate = doc.find(TLCPlate)[0]
    tag = doc.get(TLCSpot, 41).object_tags[0]
    tag.texts[0].position = (350, 110)
    before = (plate.bounding_box, doc.root.bounding_box)
    assert before[1].right < 350
    mode = getattr(tag, field)
    setattr(tag, field, value)
    assert _svg_label(doc, tag.id) == (350, 110)
    assert doc.root.bounding_box.right == plate.bounding_box.right > 350
    setattr(tag, field, mode)
    assert (plate.bounding_box, doc.root.bounding_box) == before


def test_n49_marker_offset_moves_the_stored_caption_and_the_rendered_leader():
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-plasmid-map.cdxml")
    marker = doc.get(PlasmidMarker, 2)
    caption = marker.texts[0]
    old = (marker.positioning_offset, caption.position, caption.bounding_box, doc.root.bounding_box)
    marker.positioning_offset = (350, -180)
    assert caption.position == Point2D(648.5, 18.5)
    assert _svg_label(doc, 2) == (648.5, 18.5)
    assert doc.root.bounding_box.right >= caption.bounding_box.right
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert float(by_id(svg, 48)[0].get("x2")) > 630
    marker.positioning_offset = old[0]
    assert (caption.position, caption.bounding_box, doc.root.bounding_box) == old[1:]


@pytest.mark.parametrize("mode", ["auto", "manual", "absolute", "untracked"])
def test_rf_label_follows_only_automatic_placements(mode):
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    spot = doc.get(TLCSpot, 41)
    tag = spot.object_tags[0]
    text = tag.texts[0]
    if mode == "manual":
        text.position = (190, 100)
    if mode == "absolute":
        tag.positioning_type = PositioningType.ABSOLUTE
    if mode == "untracked":
        tag.tracking = False
    old = (text.position, text.bounding_box)
    before = spot.rf
    spot.rf = 0.75
    if mode == "auto":
        assert text.position.y == pytest.approx(98.035, abs=0.001)
    else:
        assert (text.position, text.bounding_box) == old
    if mode == "manual":
        # A non-matching baseline is retained in CDXML. Explicit tracking
        # settings decide whether it overrides the live Rf in the drawing.
        assert _svg_label(doc, tag.id) == pytest.approx((119.41, 98.04), abs=0.01)
    else:
        assert _svg_label(doc, tag.id) == pytest.approx(
            (text.position.x, text.position.y), abs=0.01
        )
    spot.rf = before
    assert (text.position, text.bounding_box) == old


def test_graphic_tags_and_captions_share_the_same_ancestor_frame():
    doc = _group(
        '<graphic GraphicType="Line" BoundingBox="30 12 10 12">'
        '<t p="12 12" BoundingBox="12 6 23 15"><s>x</s></t>'
        '<objecttag Name="note" PositioningType="offset" PositioningOffset="2 4">'
        '<t p="22 16" BoundingBox="22 12 40 18"><s>AB</s></t></objecttag></graphic>'
    )
    graphic = doc.pages[0].groups[0].graphics[0]
    graphic.texts[0].position = (90, 12)
    assert doc.root.bounding_box.right == 101
    tag = graphic.object_tags[0]
    tag.positioning_offset = (202, 4)
    assert tag.texts[0].position == Point2D(222, 16)
    assert doc.root.bounding_box.right == 240
    tag.visible = False
    assert doc.root.bounding_box.right == 101
    tag.tracking = False
    tag.positioning_offset = (2, 4)
    assert tag.texts[0].position == Point2D(222, 16)
