"""Contact points measured in ChemDraw EPS exports of the manual molecules."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords, render

from cdxml_om import CDXMLDocument


def _molecule(stem: str) -> etree.Element:
    path = FIXTURES / f"chemdraw/manual/molecules/mol-{stem}.cdxml"
    doc = CDXMLDocument.from_file(path)
    before = doc.to_string()
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert doc.to_string() == before
    return svg


def test_radical_dot_is_raised_and_does_not_consume_the_right_hand_bond() -> None:
    svg = _molecule("radical-methyl")
    base, dot = by_id(svg, 14631).findall(f".//{NS}tspan")
    assert base.text == "C" and dot.text == "•"
    assert dot.get("font-size") == "7.5" and dot.get("font-weight") == "bold"
    assert float(dot.get("dy")) == pytest.approx(-3.925, abs=0.03)
    assert coords(by_id(svg, 14634)[0]) == pytest.approx(
        (314.128, 87.989, 317.132, 89.724), abs=0.35
    )


def test_literal_bullet_and_hydrate_separator_remain_on_the_baseline() -> None:
    svg = render('<t p="0 0"><s face="1">•</s><s face="97">·</s><s face="96">C•</s></t>')
    spans = svg.findall(f".//{NS}tspan")
    assert [s.text for s in spans] == ["•", "·", "C", "•"]
    assert [s.get("dy") for s in spans] == [None, None, None, "-3.9"]


def test_vertical_bond_below_isotope_label_stops_at_c_and_clears_the_count() -> None:
    svg = _molecule("isotope-13c")
    assert list(by_id(svg, 14637).itertext()) == ["13", "CH", "2"]
    assert coords(by_id(svg, 14644)[0])[2:] == pytest.approx((328.97, 117.49), abs=0.11)
    # The oblique upper bond must still stop before the mass number.
    assert coords(by_id(svg, 14645)[0])[:2] == pytest.approx((317.534, 105.197), abs=0.02)


def test_short_ring_keeps_the_inner_stroke_clear_of_the_outer_stroke() -> None:
    svg = _molecule("organic-multi-fragment")
    primary, inner = by_id(svg, 14641)
    assert coords(inner) == pytest.approx((291.78, 101.176, 291.78, 111.824), abs=0.001)
    assert coords(inner)[0] - coords(primary)[0] == pytest.approx(3.25)


@pytest.mark.parametrize(("width", "radius"), [(0.6, 3.59), (1.3, 3.87), (2, 4.15)])
def test_circled_charge_radius_tracks_pen_width(width: float, radius: float) -> None:
    svg = render(
        '<graphic id="1" GraphicType="Symbol" SymbolType="CirclePlus" BoundingBox="8 5 0.5 5"/>'
        '<graphic id="2" GraphicType="Symbol" SymbolType="CircleMinus" BoundingBox="0 0 0 7.5"/>',
        root=f'LineWidth="{width}"',
    )
    for identifier in (1, 2):
        assert float(by_id(svg, identifier)[0].get("r")) == pytest.approx(radius)
