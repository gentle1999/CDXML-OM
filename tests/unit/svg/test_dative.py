"""A coordination arrow is fitted to the space between the two atoms."""

from __future__ import annotations

from math import hypot

import pytest
from lxml import etree
from tests.unit.svg.support import SAVED, by_id, coords, render

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page


def _vertices(head: etree.Element) -> list[tuple[float, float]]:
    assert head.get("stroke") == "none" and head.get("fill") == "#000000"
    points = head.attrib["d"].removeprefix("M ").removesuffix(" Z").split(" L ")
    return [(float(x), float(y)) for x, y in (point.split() for point in points)]


@pytest.mark.parametrize(
    "name,start,notch,base,half",
    [("B22", 98.0065, 105.431, 103.946, 3.02), ("C22", 99.0065, 106.014, 104.612, 2.85)],
)
def test_dative_head_refits_after_moving_the_donor(
    name: str, start: float, notch: float, base: float, half: float
) -> None:
    doc = CDXMLDocument.from_file(SAVED / f"{name}.cdxml")
    before = doc.to_string()
    shaft, head = by_id(etree.fromstring(doc.to_svg(strict=True).encode()), 14633)
    # The native dative head is a filled polygon without the reaction outline.
    assert coords(shaft) == pytest.approx((start, 120, notch, 120), abs=0.02)
    upper, tip, lower, join = _vertices(head)
    assert tip == pytest.approx((115.825, 120), abs=0.03)
    assert upper == pytest.approx((base, 120 - half), abs=0.06)
    assert lower == pytest.approx((base, 120 + half), abs=0.06)
    assert join == coords(shaft)[2:]
    assert doc.to_string() == before


@pytest.mark.parametrize(
    "x,y,width,depth",
    [(40, 0, 0.6, 6), (0, 40, 1.3, 13), (-40, 0, 2, 20), (6, 8, 1.3, 20 / 3)],
)
def test_dative_dimensions_follow_the_pen_and_available_span(
    x: int, y: int, width: float, depth: float
) -> None:
    svg = render(
        f'<fragment><n id="1" p="0 0"/><n id="2" p="{x} {y}"/>'
        f'<b id="3" B="1" E="2" Order="dative" LineWidth="{width}"/></fragment>'
    )
    shaft, head = by_id(svg, 3)
    upper, tip, lower, join = _vertices(head)
    assert tip == (x, y)
    assert coords(shaft) == (0, 0, *join)
    assert float(shaft.attrib["stroke-width"]) == width
    length = hypot(x, y)
    for (a, b), offset in zip((upper, lower, join), (-depth / 4, depth / 4, 0), strict=True):
        assert (b * x - a * y) / length == pytest.approx(offset, abs=1e-5)
        inset = depth if offset else depth * 7 / 8
        assert (a * x + b * y) / length == pytest.approx(length - inset, abs=1e-5)


def test_dative_tip_and_whole_head_are_kept_at_a_connected_acceptor() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="2" BoldWidth="2"><page><fragment>'
        '<n id="1" p="0 0"/><n id="2" p="40 0"/><n id="3" p="60 0"/>'
        '<b id="4" B="1" E="2" Order="dative"/><b id="5" B="2" E="3"/>'
        "</fragment></page></CDXML>"
    )
    result = render_page(doc.pages[0], frame="content", padding=0, strict=True)
    shaft, head = by_id(etree.fromstring(result.svg.encode()), 4)
    assert coords(shaft) == (0, 0, 22.5, 0)
    assert _vertices(head)[1] == (40, 0)
    assert result.bounds.top <= -5 and result.bounds.bottom >= 5


@pytest.mark.parametrize("explicit", [False, True])
def test_terminal_dative_contact_matches_both_chemdraw_label_directions(explicit):
    # ChemDraw 25.5 writes NH3 and Cu2+ in logical order for both orientations.
    # Only LabelAlignment and the ink boxes distinguish the saved labels.
    def label(position, bounds, side, formula):
        if not explicit:
            return ""
        return (
            f'<t p="{position} 38.90" BoundingBox="{bounds}" LabelAlignment="{side}" '
            f'Justification="{side}">{formula}</t>'
        )

    ammonia = '<s face="96">NH3</s>'
    copper = '<s face="96">Cu</s><s face="64">2</s><s face="96">+</s>'
    doc = CDXMLDocument.from_string(
        '<CDXML LabelFace="96" LabelSize="10" LineWidth="0.85" MarginWidth="1.59">'
        '<page><fragment><n id="3" p="45 35" Element="7" NumHydrogens="3">'
        + label(48.61, "30 30.56 48.61 41.20", "Right", ammonia)
        + '</n><n id="4" p="75 35" Element="29" Charge="2">'
        + label(71.39, "71.39 27.35 92.72 39", "Left", copper)
        + '</n><b id="5" Order="dative" B="3" E="4"/></fragment>'
        '<fragment><n id="7" p="195 35" Element="7" NumHydrogens="3">'
        + label(191.39, "191.39 30.56 210 41.20", "Left", ammonia)
        + '</n><n id="8" p="165 35" Element="29" Charge="2">'
        + label(167.78, "146.45 27.35 167.78 39", "Right", copper)
        + '</n><b id="9" Order="dative" B="7" E="8"/></fragment></page></CDXML>'
    )
    raw = doc.to_string()
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert ["".join(line.itertext()) for line in svg.iter("{*}text")] == [
        "H3N",
        "Cu2+",
        "NH3",
        "2+Cu",
    ]
    for identifier, start, tip in ((5, 49.38, 70.715), (9, 190.60, 168.455)):
        shaft, head = by_id(svg, identifier)
        assert coords(shaft)[0] == pytest.approx(start, abs=0.04)
        assert _vertices(head)[1] == pytest.approx((tip, 35), abs=0.01)
    assert doc.to_string() == raw


def test_charge_follows_the_radical_in_a_free_copper_ion():
    svg = render(
        '<fragment><n id="2" p="50 20" Element="29" Charge="2" Radical="Doublet"/></fragment>'
    )
    assert list(by_id(svg, 2).itertext()) == ["Cu", "•", "2+"]
