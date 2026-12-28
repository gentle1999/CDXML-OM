"""TLC plate geometry depends on the corners, lane count and retention factors."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import COLLECTED, NS, by_id, coords, render

from cdxml_om import CDXMLDocument, TLCPlate, TLCSpot


def test_n46_origin_front_lane_ticks_and_spots() -> None:
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    original = doc.to_string()
    svg = etree.fromstring(doc.to_svg(strict=True, raster_size=(531, 861)).encode())
    plate = by_id(svg, 39)
    assert plate[0].get("points") == "104 73 140 73 140 169.5 104 169.5"
    origin, front = plate.findall(NS + "line")
    assert coords(origin) == (104, 159.85, 140, 159.85)
    assert coords(front) == (104, 82.65, 140, 82.65)
    assert origin.get("stroke-dasharray") and origin.get("stroke-dasharray") == front.get(
        "stroke-dasharray"
    )
    assert coords(by_id(svg, 40)[0]) == (115.5, 163.75, 115.5, 155.95)
    for identifier, x, y, legend in [
        (41, 115.5, 114.37503, "Rf = 0.59"),
        (43, 128.5, 148.27, "Rf = 0.15"),
    ]:
        spot = by_id(svg, identifier)
        ellipse = spot[0]
        assert ellipse.tag == NS + "ellipse" and ellipse.get("fill") == "#000000"
        assert (float(ellipse.get("cx")), float(ellipse.get("cy"))) == pytest.approx((x, y))
        assert float(ellipse.get("rx")) == pytest.approx(427270 / 131072 + 0.65, abs=1e-5)
        assert "".join(spot.itertext()) == legend
        assert float(spot.find(f".//{NS}tspan[2]").get("dy")) > 0
    assert doc.to_string() == original
    first = doc.get(TLCSpot, 41)
    first.rf = 0.75
    doc.get(TLCSpot, 43).show_rf = False
    after = doc.to_string()
    updated = etree.fromstring(doc.to_svg(strict=True).encode())
    assert list(updated.itertext()) == ["R", "f", " = 0.75"]
    assert by_id(updated, 41)[0].get("cy") == "101.95"
    assert float(by_id(updated, 46)[0].get("y")) == pytest.approx(98.04, abs=0.001)
    assert doc.to_string() == after and "0.59" in after


def test_rotated_plate_scales_lane_positions_and_keeps_hidden_lanes() -> None:
    # The plate runs to the right. The middle lane still occupies its slot.
    svg = render(
        '<tlcplate id="1" TopLeft="100 0" TopRight="100 40" BottomRight="0 40" BottomLeft="0 0" '
        'OriginFraction="0.2" SolventFrontFraction="0.1" ShowOrigin="no" ShowSolventFront="no" '
        'ShowSideTicks="yes" ShowBorders="no" Transparent="yes" LineWidth="1">'
        '<tlclane id="2"><tlcspot id="3" Width="262144" Height="131072" '
        'Rf="0.5" ShowRf="yes"/></tlclane>'
        '<tlclane id="4" Visible="no"><tlcspot Rf="0.9"/></tlclane>'
        '<tlclane id="5"><tlcspot id="6" Rf="1" Tail="262144" CurveType="128"/></tlclane>'
        "</tlcplate>"
    )
    plate = by_id(svg, 1)
    assert plate.find(NS + "polygon") is None
    assert len(plate.findall(NS + "line")) == 22
    assert len(plate.findall(NS + "g")) == 2
    a = by_id(svg, 3)[0]
    assert (a.get("cx"), a.get("cy"), a.get("rx"), a.get("ry")) == ("55", "10", "2.5", "1.5")
    assert a.get("transform") == "rotate(90 55 10)"
    assert a.get("fill") == "none" and "".join(by_id(svg, 3).itertext()) == "Rf = 0.50"
    b = by_id(svg, 6)[0]
    assert b.tag == NS + "path" and b.get("transform") == "translate(90 30) rotate(90)"
    assert b.get("d").count(" C ") == 4


def test_lane_count_and_fixed_dimensions_are_independent() -> None:
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-tlc-plate.cdxml")
    plate = doc.get(TLCPlate, 39)
    plate.tlc_lanes.remove(plate.tlc_lanes[1])
    plate.top_right, plate.bottom_right = (184, 73), (184, 169.5)
    spot = doc.get(TLCSpot, 41)
    spot.object_tags[0].texts[0].visible = False
    result = etree.fromstring(doc.to_svg(strict=True).encode())
    assert by_id(result, 41)[0].get("cx") == "144"
    assert by_id(result, 41)[0].get("ry") == "3.90981"
    assert not list(result.itertext())
