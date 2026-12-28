"""Equivalent edits must agree on the OM, attached labels and the rendered frame."""

from __future__ import annotations

import pytest
from tests.unit.svg.support import SAVED

from cdxml_om import (
    Arrow,
    Bond,
    BoundingBox,
    CDXMLDocument,
    EmbeddedObject,
    Graphic,
    Node,
    Point2D,
    Point3D,
    Table,
)
from cdxml_om.geometry import resolve_page
from cdxml_om.svg import render_page

_HOSTS = {
    Arrow: '<arrow id="1" Head3D="30 12 0" Tail3D="10 12 0">{tag}</arrow>',
    Graphic: '<graphic id="1" GraphicType="Line" BoundingBox="30 12 10 12">{tag}</graphic>',
    Bond: '<fragment><n id="2" p="10 12"/><n id="3" p="30 12"/>'
    '<b id="1" B="2" E="3">{tag}</b></fragment>',
    Node: '<fragment><n id="1" p="20 12">{tag}</n></fragment>',
    Table: '<table id="1"><page BoundsInParent="0 0 40 24"/>{tag}</table>',
}


def _read(content):
    return CDXMLDocument.from_string(f"<CDXML><page>{content}</page></CDXML>")


def _reopen(doc):
    assert not doc.validate().errors
    other = CDXMLDocument.from_string(doc.to_string())
    assert not other.validate().errors
    assert doc.to_svg(strict=True) == other.to_svg(strict=True)
    return other


@pytest.mark.parametrize("owner", _HOSTS)
@pytest.mark.parametrize("mode", ["offset", "absolute", "untracked"])
@pytest.mark.parametrize("gesture", ["translate", "move_control"])
def test_tag_baseline_and_stored_frame_follow_the_anchor_once(owner, mode, gesture):
    tracking = "no" if mode == "untracked" else "yes"
    positioning = "absolute" if mode == "absolute" else "offset"
    tag = (
        f'<objecttag Name="note" Tracking="{tracking}" PositioningType="{positioning}" '
        'PositioningOffset="2 4"><t p="22 16" BoundingBox="22 12 40 18">'
        "<s>AB</s></t></objecttag>"
    )
    doc = _read(_HOSTS[owner].format(tag=tag))
    item = doc.get(owner, 1)
    if gesture == "translate":
        item.geometry.translate(10, 0)
    elif owner is Node:
        item.geometry.position = (30, 12)
    elif owner is Table:
        item.pages[0].bounds_in_parent = (10, 0, 50, 24)
    else:
        item.geometry.head = (50, 12)
    for drawing in (doc, _reopen(doc)):
        host = drawing.get(owner, 1)
        assert host.geometry.position == Point2D(30, 12)
        note = host.object_tags[0]
        text = note.texts[0]
        x = 32 if mode == "offset" else 22
        assert note.geometry.position == Point2D(x, 16)
        assert text.position == text.geometry.position == note.geometry.position
        assert text.bounding_box == BoundingBox(x, 12, x + 18, 18)
        assert resolve_page(drawing.pages[0])[text].anchor == note.geometry.position
        if mode == "offset":
            assert text.geometry.relative_position == note.positioning_offset == Point2D(2, 4)


@pytest.mark.parametrize("name", ["B40", "C40"])
@pytest.mark.parametrize("angle", [30, 60, 90, 180, 270])
def test_image_angle_field_and_geometry_rotation_update_the_same_viewport(name, angle):
    path = SAVED / f"{name}.cdxml"
    raw = CDXMLDocument.from_file(path)
    edited = CDXMLDocument.from_file(path)
    raw.find(EmbeddedObject)[0].rotation_angle = angle * 65536
    edited.find(EmbeddedObject)[0].geometry.rotate(angle)
    image = raw.find(EmbeddedObject)[0]
    assert raw.to_svg(frame="content", strict=True) == edited.to_svg(frame="content", strict=True)
    assert raw.root.bounding_box == edited.root.bounding_box
    frame = render_page(raw.pages[0], strict=True).bounds
    ink = image.geometry.bounds
    assert frame.top <= ink.top < ink.bottom <= frame.bottom
    assert frame.left <= ink.left < ink.right <= frame.right
    assert _reopen(raw).to_svg(strict=True) == _reopen(edited).to_svg(strict=True)


@pytest.mark.parametrize("both", [True, False])
@pytest.mark.parametrize("head", [True, False])
def test_bond_endpoint_and_atom_position_share_spatial_projection(both, head):
    extra = ' p="1 2"' if both else ""
    content = (
        f'<fragment><n id="1" p="0 0"/><n id="2" xyz="1 2 3"{extra}/>'
        f'<b id="3" B="{1 if head else 2}" E="{2 if head else 1}"/></fragment>'
    )
    direct, via_bond = _read(content), _read(content)
    direct.get(Node, 2).geometry.position = (21, 23)
    edge = via_bond.get(Bond, 3)
    if head:
        edge.geometry.head = (21, 23)
    else:
        edge.geometry.tail = (21, 23)
    for drawing in (_reopen(via_bond), _reopen(direct)):
        atom = drawing.get(Node, 2)
        assert atom.position == Point2D(21, 23)
        assert atom.xyz == Point3D(21, 23, 3)
    assert via_bond.to_string() == direct.to_string()


def test_cross_cell_origin_matches_fixed_absolute_pivot():
    def transform(local):
        doc = _read(
            '<table><page BoundsInParent="100 200 200 300">'
            '<fragment><n id="1" p="65 30"/></fragment></page>'
            '<page BoundsInParent="200 200 500 500"><group><fragment>'
            '<n id="2" p="10 20"/><n id="3" p="50 20"/><b id="4" B="2" E="3"/>'
            "</fragment></group></page></table>"
        )
        node = doc.get(Node, 1)
        handle = doc.groups[0].geometry
        if local:
            handle = handle.in_space(node.geometry.local_space)
            origin = (0, 0)
        else:
            handle = handle.in_space(handle.page_space.absolute)
            origin = node.geometry.absolute_position
        handle.rotate(30, origin=origin)
        handle.scale(1.5, origin=origin)
        assert node.geometry.absolute_position == Point2D(165, 230)
        point = doc.get(Node, 2).geometry.absolute_position
        assert (point.x, point.y) == pytest.approx((230.9567147554496, 250.75961894323342))
        return _reopen(doc).to_string()

    assert transform(True) == transform(False)


def test_repair_explicit_control_when_a_legacy_kind_cannot_be_decoded():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic GraphicType="Invalid" BoundingBox="0 0 1 1"/></page></CDXML>'
    )
    graphic = doc.pages[0].graphics[0]
    graphic.bounding_box = BoundingBox(3, 4, 5, 6)
    assert graphic.bounding_box == BoundingBox(3, 4, 5, 6)
    assert 'GraphicType="Invalid"' in doc.to_string()


@pytest.mark.parametrize("activation", ["offset", "mode", "tracking", "defaults"])
def test_enabling_relative_placement_moves_the_caption_to_the_anchor(activation):
    from cdxml_om import PositioningType

    tracking = "no" if activation in ("tracking", "defaults") else "yes"
    mode = "absolute" if activation == "mode" else "offset"
    offset = "" if activation == "offset" else ' PositioningOffset="10 -3"'
    tag = (
        f'<objecttag Name="T" Tracking="{tracking}" PositioningType="{mode}"{offset}>'
        '<t p="20 30" BoundingBox="20 24 27 32"><s>A</s></t></objecttag>'
    )
    doc = _read(_HOSTS[Arrow].format(tag=tag))
    note = doc.get(Arrow, 1).object_tags[0]
    if activation == "mode":
        note.positioning_type = PositioningType.OFFSET
    elif activation == "offset":
        note.positioning_offset = (10, -3)
    else:
        note.tracking = None if activation == "defaults" else True
    for drawing in (doc, _reopen(doc)):
        note = drawing.get(Arrow, 1).object_tags[0]
        assert note.geometry.position == note.texts[0].position == Point2D(30, 9)
        assert note.texts[0].bounding_box == BoundingBox(30, 3, 37, 11)
        assert note.texts[0].geometry.relative_position == Point2D(10, -3)
        note.positioning_type = None
        note.positioning_offset = (80, 90)
        assert note.texts[0].position == Point2D(30, 9)


@pytest.mark.parametrize("edit", ["baseline", "offset", "gesture"])
def test_typed_caption_fields_and_geometry_agree_with_an_existing_offset(edit):
    tag = (
        '<objecttag Name="T" PositioningType="offset" PositioningOffset="2 4">'
        '<t p="22 16" BoundingBox="22 10 29 18"><s>A</s></t></objecttag>'
    )
    doc = _read(_HOSTS[Arrow].format(tag=tag))
    note = doc.get(Arrow, 1).object_tags[0]
    if edit == "baseline":
        note.texts[0].position = (30, 9)
    elif edit == "offset":
        note.positioning_offset = (10, -3)
    else:
        note.texts[0].geometry.position = (30, 9)
    result = _reopen(doc).get(Arrow, 1).object_tags[0]
    assert result.positioning_offset == Point2D(10, -3)
    assert result.geometry.position == result.texts[0].position == Point2D(30, 9)
    assert result.texts[0].bounding_box == BoundingBox(30, 3, 37, 11)


def test_typed_angle_preserves_the_same_caption_margins_as_a_gesture():
    source = (
        '<CDXML BoundingBox="18 17 43 32"><page><t p="20 30" BoundingBox="18 17 43 32">'
        '<s size="10">Hello</s></t></page></CDXML>'
    )
    direct, gesture = (CDXMLDocument.from_string(source) for _ in range(2))
    direct.texts[0].rotation_angle = 90 * 65536
    gesture.texts[0].geometry.rotate(90)
    assert direct.texts[0].bounding_box == gesture.texts[0].bounding_box
    assert direct.root.bounding_box == gesture.root.bounding_box
    assert _reopen(direct).to_svg(strict=True) == _reopen(gesture).to_svg(strict=True)
    direct.texts[0].rotation_angle = None
    assert direct.texts[0].bounding_box == direct.root.bounding_box == BoundingBox(18, 17, 43, 32)


@pytest.mark.parametrize("via_geometry", [True, False])
def test_n49_marker_offset_tracks_caption_in_both_directions(via_geometry):
    from tests.unit.svg.support import COLLECTED

    from cdxml_om import PlasmidMarker

    doc = CDXMLDocument.from_file(COLLECTED / "advanced-plasmid-map.cdxml")
    marker = doc.get(PlasmidMarker, 2)
    text = marker.texts[0]
    saved = (text.position, text.bounding_box, marker.positioning_offset, doc.root.bounding_box)
    if via_geometry:
        text.geometry.translate(0, -12)
    else:
        text.position = (307.99, 35.68)
    for drawing in (doc, _reopen(doc)):
        marker = drawing.get(PlasmidMarker, 2)
        caption = marker.texts[0]
        assert caption.geometry.position == Point2D(307.99, 35.68)
        assert (
            marker.positioning_offset
            == caption.geometry.relative_position
            == Point2D(9.49, -162.82)
        )
        caption.position = saved[0]
        assert (
            caption.position,
            caption.bounding_box,
            marker.positioning_offset,
            drawing.root.bounding_box,
        ) == saved


@pytest.mark.parametrize("parent_type", [Graphic, Arrow, Table])
@pytest.mark.parametrize("active", [False, True])
def test_automatic_annotations_follow_a_control_even_outside_a_group_gesture(parent_type, active):
    author = (
        '<objecttag Name="T" Tracking="' + ("yes" if active else "no") + '">'
        '<t p="22 16" BoundingBox="22 10 29 18"><s>A</s></t></objecttag>'
    )
    doc = _read(_HOSTS[parent_type].format(tag=author))
    host = doc.get(parent_type, 1)
    if parent_type is Graphic:
        host.bounding_box = (40, 12, 20, 12)
    elif parent_type is Table:
        host.pages[0].bounds_in_parent = (10, 0, 50, 24)
    else:
        host.head_3d = (50, 12, 0)
    text = _reopen(doc).get(parent_type, 1).object_tags[0].texts[0]
    expected = 32 if active else 22
    assert text.position == Point2D(expected, 16)
    assert text.bounding_box == BoundingBox(expected, 10, expected + 7, 18)


@pytest.mark.parametrize("via_geometry", [True, False])
@pytest.mark.parametrize("mode", ["auto", "offset", "absolute"])
def test_saved_plasmid_marker_captions_follow_their_positioning_mode(via_geometry, mode):
    from cdxml_om import PlasmidMap, PlasmidMarker

    doc = _read(
        '<plasmidmap p="100 100" RingRadius="3276800" NumberBasePairs="50000">'
        f'<plasmidmarker id="2" Value="2" Name="M" PositioningType="{mode}" '
        'PositioningOffset="10 20"><t p="110 120"><s>label</s></t></plasmidmarker></plasmidmap>'
    )
    ring = doc.find(PlasmidMap)[0]
    if via_geometry:
        ring.geometry.translate(20, 30)
    else:
        ring.position = (120, 130)
    tag = _reopen(doc).get(PlasmidMarker, 2)
    expected = Point2D(110, 120) if mode == "absolute" else Point2D(130, 150)
    assert tag.texts[0].geometry.position == tag.texts[0].position == expected
    assert tag.positioning_offset == Point2D(10, 20)


def test_atom_projection_retains_the_difference_between_spatial_and_drawing_positions():
    body = (
        '<fragment><n id="1" p="1 2" xyz="11 22 9"/><n id="2" p="33 4"/>'
        '<b id="3" B="1" E="2"/></fragment>'
    )
    doc = _read(body)
    doc.get(Bond, 3).geometry.tail = (4, 6)
    atom = _reopen(doc).get(Node, 1)
    assert atom.position == Point2D(4, 6)
    assert atom.xyz == Point3D(14, 26, 9)
    atom.position = (1, 2)
    assert atom.xyz == Point3D(14, 26, 9)
