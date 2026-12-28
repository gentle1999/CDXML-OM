"""Two explicit threecenter edges share an atom. Each keeps its own display."""

from __future__ import annotations

from math import hypot

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, artwork, by_id, coords, render

from cdxml_om import Bond, BondOrder, CDXMLDocument
from cdxml_om.svg import SVGRenderError, render_page

_EXPERIMENTS = FIXTURES / "chemdraw/experiments"
_CASES = {"E84": "02/probes/inputs/E84.cdxml", "D84": "03/controls/inputs/D84.cdxml"}
_SIZE = (590, 312)


@pytest.mark.parametrize("code", _CASES)
def test_native_bridge_keeps_both_edges_and_clips_each_label(code: str) -> None:
    doc = CDXMLDocument.from_file(_EXPERIMENTS / _CASES[code])
    source = doc.to_string()
    result = render_page(doc.pages[0], raster_size=_SIZE, strict=True)
    assert not result.issues
    svg = artwork(result.svg)
    assert [g.get("data-cdxml-id") for g in svg] == ["3", "5", "7", "9", "10"]
    assert list(svg.itertext()) == ["B", "B", "H"]
    # Centers of the end faces of the two filled strokes in ChemDraw EPS,
    # before the application rewrites the order on save.
    endpoints = {
        9: (203.93625, 256.71975, 224.93675, 239.2195),
        10: (255.393, 256.16075, 235.08, 239.2335),
    }
    for identifier, expected in endpoints.items():
        edge = by_id(svg, identifier)
        assert edge.get("data-cdxml-order") == "threecenter"
        (line,) = edge
        assert line.tag == NS + "line" and line.get("stroke-width") == "1"
        assert coords(line) == pytest.approx(expected, abs=0.02)
        if code == "E84":
            assert "stroke-dasharray" not in line.attrib
        else:
            # Four inked dashes and three equally long gaps.
            x, y, a, b = coords(line)
            unit = hypot(a - x, b - y) / 7
            pattern = tuple(map(float, line.attrib["stroke-dasharray"].split()))
            assert pattern == pytest.approx((unit, unit), abs=1e-5)

    assert doc.to_string() == source
    assert doc.to_svg(strict=True, raster_size=_SIZE) == result.svg
    for bond in doc.find(Bond):
        assert bond.order == BondOrder.THREE_CENTER
        bond.order = BondOrder.SINGLE
    # The native threecenter and order=1 PNGs have identical bytes.
    assert doc.to_svg(strict=True, raster_size=_SIZE) == result.svg.replace(
        ' data-cdxml-order="threecenter"', ""
    )


def test_each_arm_keeps_its_display_when_labels_are_generated_from_atoms() -> None:
    svg = render(
        '<fragment><n id="1" Element="5" p="0 25"/><n id="2" Element="1" p="30 0"/>'
        '<n id="3" Element="5" p="60 25"/>'
        '<b id="4" B="1" E="2" Order="threecenter" Display="Dash"/>'
        '<b id="5" B="2" E="3" Order="threecenter"/></fragment>',
        root='LabelSize="10" HashSpacing="2.7" MarginWidth="2"',
    )
    assert list(svg.itertext()) == ["B", "H", "B"]
    dashed, solid = by_id(svg, 4)[0], by_id(svg, 5)[0]
    assert "stroke-dasharray" in dashed.attrib and "stroke-dasharray" not in solid.attrib
    assert coords(dashed) == pytest.approx((3.93625, 21.71975, 24.93675, 4.2195), abs=0.02)
    assert coords(solid) == pytest.approx((35.08, 4.2335, 55.393, 21.16075), abs=0.02)


def test_one_reversed_arm_uses_only_its_own_endpoints_and_style() -> None:
    svg = render(
        '<fragment><n id="21" p="10 25"/><n id="22" p="40 0"/><n id="23" p="70 25"/>'
        '<b id="24" B="22" E="21" Order="threecenter" Display="Bold" color="2"/>'
        '<b id="25" B="23" E="22" Order="1"/></fragment>',
        root='BoldWidth="3.5"',
        resources='<colortable><color r="1" g="0" b="0"/></colortable>',
    )
    assert len(svg) == 2
    assert by_id(svg, 24).get("data-cdxml-order") == "threecenter"
    assert by_id(svg, 25).get("data-cdxml-order") is None
    (stroke,) = by_id(svg, 24)
    assert stroke.get("stroke") == "#ff0000" and stroke.get("stroke-width") == "3.5"
    x, y, a, b = coords(stroke)
    assert x > 40 and y < 0 and (a, b) == (10, 25)
    assert coords(by_id(svg, 25)[0])[:2] == (70, 25)


def test_crossing_at_an_explicit_threecenter_edge_uses_the_visible_stroke() -> None:
    body = (
        '<fragment><n id="1" p="0 0"/><n id="2" p="10 0"/>'
        '<n id="3" p="5 -8"/><n id="4" p="5 0"/>'
        '<b id="5" B="1" E="2" Order="threecenter" CrossingBonds="6" Z="1"/>'
        '<b id="6" B="3" E="4" Z="2"/></fragment>'
    )
    (shape,) = by_id(render(body), 5)
    assert shape.tag == NS + "path" and shape.attrib["d"].count("M ") == 2
    assert shape.attrib == by_id(render(body.replace("threecenter", "1")), 5)[0].attrib


def test_flag_combinations_still_report_unsupported_orders() -> None:
    doc = CDXMLDocument.from_file(_EXPERIMENTS / _CASES["E84"])
    doc.get(Bond, 9).order = BondOrder.SINGLE | BondOrder.THREE_CENTER
    with pytest.raises(SVGRenderError) as caught:
        doc.to_svg(strict=True)
    (issue,) = caught.value.issues
    assert issue.object_id == "9" and "approximated bond order" in issue.message
    svg = etree.fromstring(doc.to_svg().encode())
    assert by_id(svg, 9).get("data-cdxml-order") is None
    assert by_id(svg, 10).get("data-cdxml-order") == "threecenter"


def test_native_content_crop_is_distinct_from_the_draft_sheet() -> None:
    doc = CDXMLDocument.from_file(_EXPERIMENTS / _CASES["E84"])

    def view(**options) -> str:
        return etree.fromstring(doc.to_svg(strict=True, **options).encode()).attrib["viewBox"]

    assert view() == view(frame="page", raster_size=_SIZE) == "58 148 504 244"
    assert view(raster_size=_SIZE) == "194.64 228.48 70.8 37.44"
    assert view(frame="content", raster_size=_SIZE) == view(frame="content")
    for size in [(295, 156), (1180, 624)]:
        assert view(raster_size=size) == view(frame="content")
    assert view(raster_size=(400, 200)) == view()
    # Both candidates now fit. The page and explicit document bounds win.
    doc.pages[0].bounding_box = (0, 0, 291, 152)
    assert view(raster_size=_SIZE) == "-2 -2 295 156"
    doc.root.bounding_box = (0, 0, 90, 70)
    assert view(raster_size=_SIZE) == "-2 -2 94 74"
