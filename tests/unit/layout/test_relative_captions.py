"""Relative labels must follow the same host both in the OM and on the page."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from tests.unit.svg.support import COLLECTED

from cdxml_om import (
    Bond,
    CDXMLDocument,
    Graphic,
    Point2D,
    PositioningType,
    TLCPlate,
    TLCSpot,
)
from cdxml_om.geometry import resolve_page


def _check_label(doc, host, fixed=None):
    tag = host.object_tags[0]
    text = tag.texts[0]
    projected = resolve_page(doc.pages[0])[text].anchor
    assert not doc.validate().errors
    assert astuple(projected) == pytest.approx(astuple(text.geometry.position))
    assert astuple(projected) == pytest.approx(astuple(tag.geometry.position))
    if fixed is not None:
        assert text.position == fixed
    elif tag.positioning_type is PositioningType.OFFSET:
        assert astuple(text.geometry.relative_position) == pytest.approx(
            astuple(tag.positioning_offset)
        )


def _roundtrip(doc, host, fixed=None):
    _check_label(doc, host, fixed)
    saved = doc.to_string()
    restored = CDXMLDocument.from_string(saved)
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    _check_label(restored, restored.get(type(host), host.id), fixed)


@pytest.mark.parametrize("mode", ["offset", "auto", "absolute", "untracked"])
@pytest.mark.parametrize("action", ["rf", "corner", "tail", "plate"])
def test_spot_tag_and_text_follow_the_same_anchor(mode, action):
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    spot = doc.get(TLCSpot, 41)
    tag = spot.object_tags[0]
    if mode != "auto":
        tag.positioning_type = (
            PositioningType.ABSOLUTE if mode == "absolute" else PositioningType.OFFSET
        )
        if mode == "untracked":
            tag.tracking = False
        tag.positioning_offset = (10, 20)
    fixed = tag.texts[0].position if mode in {"absolute", "untracked"} else None
    _check_label(doc, spot, fixed)
    plate = doc.find(TLCPlate)[0]
    if action == "rf":
        spot.rf = 0.75
    elif action == "plate":
        plate.geometry.translate(20, 10)
    elif action == "tail":
        spot.tail_value = -10 * 65536
    else:
        p = plate.top_left
        plate.top_left = (p.x + 16, p.y + 5)
    _roundtrip(doc, spot, fixed)


_HOSTS = {
    "fragment": (
        '<fragment id="5" BoundingBox="0 -10 40 34"><n id="1" p="0 12"/>'
        '<n id="2" p="40 12"/><b id="3" B="1" E="2"/>{}</fragment>'
    ),
    "group": (
        '<group id="5" BoundingBox="-0.3 -10 40.3 34">'
        '<graphic id="1" GraphicType="Line" BoundingBox="0 12 40 12"/>{}</group>'
    ),
    "text": '<t p="20 12" id="5"><s>X</s>{}</t>',
    "graphic": '<graphic id="5" GraphicType="Line" BoundingBox="0 12 40 12">{}</graphic>',
}


@pytest.mark.parametrize("mode", ["absolute", "offset"])
@pytest.mark.parametrize("scope", _HOSTS)
@pytest.mark.parametrize("direct", [True, False])
def test_caption_tracks_host_movement_through_either_entry_point(mode, scope, direct):
    tag = (
        f'<objecttag Name="T" Tracking="yes" PositioningType="{mode}" PositioningOffset="2 4">'
        '<t id="88" p="22 16" BoundingBox="22 10 29 18"><s>A</s></t></objecttag>'
    )
    doc = CDXMLDocument.from_string(f"<CDXML><page>{_HOSTS[scope].format(tag)}</page></CDXML>")
    host = doc.pages[0].children[0]
    fixed = Point2D(22, 16) if mode == "absolute" else None
    _check_label(doc, host, fixed)
    if direct:
        host.geometry.translate(15, 0)
    elif scope in ("fragment", "group"):
        child = doc.get(Bond, 3) if scope == "fragment" else doc.get(Graphic, 1)
        child.geometry.translate(15, 0)
    elif scope == "text":
        host.position = (35, 12)
    else:
        host.bounding_box = (15, 12, 55, 12)
    if mode == "offset":
        assert host.geometry.position == Point2D(35, 12)
        assert host.object_tags[0].texts[0].position == Point2D(37, 16)
    _roundtrip(doc, host, fixed)
