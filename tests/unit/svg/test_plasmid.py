"""Plasmid map layout in document coordinates, including edits to the ring."""

from __future__ import annotations

import math

import pytest
from lxml import etree
from tests.unit.svg.support import COLLECTED, NS, by_id, coords, render

from cdxml_om import (
    CDXMLDocument,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Point2D,
    PositioningType,
    TagType,
)

_MAP = COLLECTED / "advanced-plasmid-map.cdxml"


def _view(doc: CDXMLDocument) -> etree.Element:
    return etree.fromstring(doc.to_svg(strict=True).encode())


def test_new_marker_uses_typed_offset_without_a_saved_caption() -> None:
    doc = CDXMLDocument.new()
    ring = doc.pages.create().plasmid_maps.create(
        number_base_pairs=100, ring_radius=100 * 65536, position=(120, 120)
    )
    marker = ring.plasmid_markers.create(
        name="marker",
        tag_type=TagType.LONG,
        value=0,
        display_name="M1",
        positioning_type=PositioningType.OFFSET,
        positioning_offset=(10, -18),
    )
    first = by_id(_view(doc), marker.id)
    assert (first[0].get("x"), first[0].get("y")) == ("130", "102")
    assert coords(first[1])[:2] == (120, 20)
    marker.positioning_offset = (-40, 8)
    moved = by_id(_view(doc), marker.id)
    assert (moved[0].get("x"), moved[0].get("y")) == ("80", "128")
    assert coords(moved[1])[:2] == (120, 20)


def test_legacy_marker_keeps_its_numeric_string_for_the_caption() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><plasmidmap NumberBasePairs="100" RingRadius="3276800" p="80 55">'
        '<plasmidmarker id="2" Name="marker" Value="025"/></plasmidmap></page></CDXML>'
    )
    marker = doc.get(PlasmidMarker, 2)
    assert marker.value == "025"
    assert marker.numeric_value == 25.0
    group = by_id(_view(doc), 2)
    assert list(group.itertext()) == ["025"]
    assert coords(group.find(NS + "line"))[:2] == (130, 55)


def test_n49_origin_leader_and_band_match_eps_coordinates() -> None:
    doc = CDXMLDocument.from_file(_MAP)
    original = doc.to_string()
    svg = _view(doc)
    ring = by_id(svg, 37)
    assert list(ring.itertext()) == ["M1", "1000000 bp"]
    assert "".join(by_id(svg, 44).itertext()) == "Region R1"
    circle = ring.find(f".//{NS}circle")
    assert (circle.get("cx"), circle.get("cy")) == ("298.5", "198.5")
    assert float(circle.get("r")) == pytest.approx(6626755 / 65536)
    assert coords(ring.find(NS + "line")) == pytest.approx((298.5, 92.33, 298.5, 102.44), abs=0.01)
    assert coords(by_id(svg, 48)[0]) == pytest.approx(
        (304.849, 97.5835, 307.614, 50.505), abs=0.001
    )
    band = by_id(svg, 3)
    assert band.get("transform") == "translate(298.5 198.5)"
    path = band[0].get("d")
    assert band[0].get("stroke-linejoin", "miter") == "miter"
    assert path.count(" C ") == 2 and path.endswith(" Z")
    # Each side has its own radius and angular span where it meets the wing.
    assert "C 84.45037 55.71426 97.21626 28.01684 97.21626 0" in path
    assert "L 105.01626 0 C 105.01626 30.3696 91.12619 60.38828 67.97753 80.04667" in path
    # Both the tip and the wing are relative to the ring center.
    tip, wing = path.split(" L ")[:2]
    x, y = map(float, tip.split()[1:])
    assert math.degrees(math.atan2(y, x)) == pytest.approx(54)
    assert (x + 298.5, y + 198.5) == pytest.approx((357.93, 280.3), abs=0.01)
    a, b = map(float, wing.split())
    assert (a + 298.5, b + 198.5) == pytest.approx((359.24, 269.35), abs=0.01)
    assert doc.to_string() == original


def test_unheaded_band_uses_the_native_tangents_on_both_edges() -> None:
    # The four innermost sectors of Codon Triplets almost span a quarter turn.
    # Exact circular arcs uncover the underlying black border and overshoot
    # the next coloured band.
    svg = render(
        '<plasmidmap NumberBasePairs="64000" RingRadius="3932160" p="100 100" LineWidth="2">'
        '<plasmidregion id="4" RegionStart="1" RegionEnd="16000" ArrowheadType="Hollow" '
        'ArrowShaftSpacing="2767"/></plasmidmap>'
    )
    path = by_id(svg, 4)[0].get("d")
    _, inner, outer = path.split(" C ")
    assert tuple(map(float, inner.split(" L ")[0].split())) == pytest.approx(
        (32.33, -17.10, 17.1031, -32.3283, 0.0032, -32.33), abs=0.005
    )
    assert tuple(map(float, outer.removesuffix(" Z").split())) == pytest.approx(
        (46.379, -87.6654, 87.67, -46.3704, 87.67, 0), abs=0.005
    )


def test_generated_length_label_remains_centered_without_saved_alignment() -> None:
    svg = render(
        '<plasmidmap NumberBasePairs="100" RingRadius="6553600" p="120 120">'
        '<t id="3" p="120 120"><s>100 bp</s></t></plasmidmap>'
    )
    assert by_id(svg, 3)[0].get("text-anchor") == "middle"


@pytest.mark.parametrize("via_geometry", [False, True])
@pytest.mark.parametrize("absolute", [False, True])
def test_marker_and_ring_edits_ignore_stale_arrow_endpoints(
    via_geometry: bool, absolute: bool
) -> None:
    doc = CDXMLDocument.from_file(_MAP)
    marker = doc.get(PlasmidMarker, 2)
    assert marker.positioning_type is PositioningType.OFFSET
    if absolute:
        marker.positioning_type = PositioningType.ABSOLUTE
    marker.value = 750000
    assert coords(by_id(_view(doc), 48)[0]) == pytest.approx(
        (197.3835, 198.5, 303.405, 50.505), abs=0.01
    )
    marker.value = 10000
    ring = doc.get(PlasmidMap, 37)
    if via_geometry:
        ring.geometry.translate(21.5, 11.5)
    else:
        ring.position = (320, 210)
    # With a fixed caption the leader meets a different spot on the text.
    # With a ring-relative caption both ends translate by the same vector.
    caption = Point2D(307.99, 47.68) if absolute else Point2D(329.49, 59.18)
    end = (309.7985, 50.505) if absolute else (307.614 + 21.5, 50.505 + 11.5)
    for drawing in (doc, CDXMLDocument.from_string(doc.to_string())):
        assert drawing.get(PlasmidMarker, 2).texts[0].position == caption
        assert coords(by_id(_view(drawing), 48)[0]) == pytest.approx(
            (326.349, 109.0835, *end), abs=0.01
        )
    ring.ring_radius = 50 * 65536
    ring.number_base_pairs = 2000000
    marker.texts[0].visible = False
    svg = _view(doc)
    assert svg.find(f".//{NS}circle").get("r") == "50"
    assert by_id(svg, 3).get("transform") == "translate(320 210)"
    assert list(svg.itertext()) == ["2000000 bp", "Region R1"]


def test_region_uses_the_current_interval_and_arrow_dimensions() -> None:
    doc = CDXMLDocument.from_file(_MAP)
    region = doc.get(PlasmidRegion, 3)
    region.arrowhead_center_size = 300
    wing = by_id(_view(doc), 3)[0].get("d").split(" L ")[1]
    assert tuple(map(float, wing.split())) == pytest.approx(
        (361.8 - 298.5, 272.49 - 198.5), abs=0.01
    )
    region.region_start, region.region_end = 900000, 120000
    region.region_offset = 100
    region.arrow_shaft_spacing = 300
    path = by_id(_view(doc), 3)[0].get("d")
    x, y = map(float, path.split()[1:3])
    assert math.hypot(x, y) == pytest.approx(6626755 / 65536 * (1 + 100 * 20 / 65536))
    assert math.degrees(math.atan2(y, x)) == pytest.approx(-46.8)
    assert " 0 1 1 " not in path
    region.region_start, region.region_end = 0, 750000
    assert " 0 1 1 " in by_id(_view(doc), 3)[0].get("d")


def test_minimal_map_can_draw_a_full_interval_and_an_unlabelled_marker() -> None:
    svg = render(
        '<plasmidmap id="1" NumberBasePairs="100" RingRadius="3276800" p="80 55">'
        '<plasmidmarker id="2" Name="marker" TagType="Long" Value="25"/>'
        '<plasmidregion id="3" RegionStart="0" RegionEnd="100" LineType="Dashed"/>'
        '<plasmidregion id="4" RegionStart="0" RegionEnd="25"/>'
        "</plasmidmap>"
    )
    assert list(svg.itertext()) == ["25", "100 bp"]
    assert coords(by_id(svg, 2).find(NS + "line"))[:2] == (130, 55)
    assert by_id(svg, 3)[0].get("d").count(" A ") == 2
    assert by_id(svg, 3)[0].get("stroke-dasharray")
    assert by_id(svg, 4)[0].get("d") == "M 0 -50 A 50 50 0 0 1 50 0"


def test_straight_marker_curve_meets_the_type_and_follows_ring_edits():
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1"><fonttable><font id="4" name="Times New Roman"/></fonttable>'
        '<page><plasmidmap NumberBasePairs="100" RingRadius="2359296" p="155 112">'
        '<plasmidmarker id="2" Name="marker" TagType="Long" Value="5" MarkerOffset="3276">'
        '<t p="163 37" Justification="Center"><s font="4" size="8">Abc(1)</s></t>'
        '<curve id="3" CurvePoints="166.12 77.76 166.12 77.76 166.12 77.76 163 37 163 37 163 37"/>'
        "</plasmidmarker></plasmidmap></page></CDXML>"
    )
    original = doc.to_string()
    marker = doc.get(PlasmidMarker, 2)
    line = by_id(_view(doc), 3)[0]
    assert line.tag == NS + "line"
    assert coords(line) == pytest.approx((166.12, 77.76, 163.15, 38.84), abs=0.01)
    assert doc.to_string() == original
    marker.value = 25
    marker.texts[0].position = (204, 37)
    moved = by_id(_view(doc), 3)[0]
    x, y, end_x, end_y = coords(moved)
    assert (x, y, end_y) == pytest.approx((191, 112, 38.836), abs=0.001)
    assert 202 < end_x < 204
    assert coords(by_id(_view(CDXMLDocument.from_string(doc.to_string())), 3)[0]) == coords(moved)


def test_marker_keeps_an_authored_curved_leader():
    svg = render(
        '<plasmidmap NumberBasePairs="100" RingRadius="2359296" p="155 112">'
        '<plasmidmarker id="2" Name="marker" TagType="Long" Value="5" MarkerOffset="3276">'
        '<t p="163 37"><s size="8">X</s></t>'
        '<curve id="3" CurvePoints="166 78 166 78 186 78 183 37 163 37 163 37"/>'
        "</plasmidmarker></plasmidmap>"
    )
    assert by_id(svg, 3)[0].get("d") == "M 166 78 C 186 78 183 37 163 37"
