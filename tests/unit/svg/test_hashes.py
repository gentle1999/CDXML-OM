"""Transverse bars retain the outline and spacing of the displayed bond."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import NS, SAVED, by_id, coords, render, saved

from cdxml_om import CDXMLDocument


def _corners(bar: etree.Element) -> list[tuple[float, float]]:
    assert bar.tag == NS + "path" and bar.get("fill") == "#000000"
    pairs = bar.attrib["d"].removeprefix("M ").removesuffix(" Z").split(" L ")
    return [(float(x), float(y)) for x, y in (point.split() for point in pairs)]


def _bond(display: str, start: bool, end: bool, length: float = 24) -> etree.Element:
    left = '<n id="4" p="-10 8"/><b B="4" E="1"/>' if start else ""
    right = '<n id="5" p="34 8"/><b B="2" E="5"/>' if end else ""
    svg = render(
        f'<fragment><n id="1" p="0 0"/><n id="2" p="{length} 0"/>{left}{right}'
        f'<b id="3" B="1" E="2" Display="{display}"/></fragment>',
        root='LineWidth="1.3" BoldWidth="2.3" HashSpacing="2.49"',
    )
    return by_id(svg, 3)


@pytest.mark.parametrize(
    "start,end,count,left,right",
    [
        (False, False, 10, 0, 24),
        (True, False, 9, 2.49, 24),
        (False, True, 9, 0, 21.51),
        (True, True, 8, 2.49, 21.51),
    ],
)
@pytest.mark.parametrize("display", ["WedgedHashBegin", "WedgedHashEnd", "Hash"])
def test_hash_spacing_leaves_one_pitch_at_each_junction(
    start: bool, end: bool, count: int, left: float, right: float, display: str
) -> None:
    bars = _bond(display, start, end)
    assert len(bars) == count
    if display == "Hash":
        assert coords(bars[0]) == pytest.approx((left + 0.65, -1.15, left + 0.65, 1.15))
        assert coords(bars[-1]) == pytest.approx((right - 0.65, -1.15, right - 0.65, 1.15))
        return
    narrow, wide = (0.65, 1.725) if display == "WedgedHashBegin" else (1.725, 0.65)
    for i, bar in enumerate(bars):
        x = left + (right - left - 1.3) * i / (count - 1)
        vertices = _corners(bar)
        assert [p[0] for p in vertices] == pytest.approx([x, x, x + 1.3, x + 1.3], abs=1e-5)
        for px, py in vertices:
            half = narrow + (wide - narrow) * (px - left) / (right - left)
            assert abs(py) == pytest.approx(half, abs=1e-5)


@pytest.mark.parametrize(
    "name,identifier,first,last",
    [
        ("B02", 14642, 116.8555, 106.2235),
        ("B03", 14656, 116.8555, 106.2235),
        ("B17", 14648, 133.143, 144.6185),
        ("B18", 14648, 133.143, 144.6185),
        ("B33", 14657, 116.8555, 106.2235),
    ],
)
def test_stereo_and_product_wedges_clear_the_junction_and_terminal_label(
    name: str, identifier: int, first: float, last: float
) -> None:
    bars = by_id(saved(name), identifier)
    assert len(bars) == 5
    for bar, y in [(bars[0], first), (bars[-1], last)]:
        vertices = _corners(bar)
        assert sum(p[1] for p in vertices) / 4 == pytest.approx(y, abs=0.01)
        assert abs(vertices[0][1] - vertices[2][1]) == pytest.approx(1.3)
        assert abs(vertices[0][0] - vertices[1][0]) < abs(vertices[2][0] - vertices[3][0])


def test_hashes_against_the_flat_edge_of_a_raster_label_keep_their_spacing() -> None:
    doc = CDXMLDocument.from_file(SAVED / "B02.cdxml")
    vector = doc.to_svg(strict=True)
    raster = etree.fromstring(doc.to_svg(strict=True, raster_size=(473, 329)).encode())
    bars = by_id(raster, 14642)
    assert [_corners(p)[0][1] for p in bars] == pytest.approx(
        [117.51, 114.83, 112.15, 109.47, 106.79]
    )
    assert _corners(bars[-1])[-1][1] == 105.49
    assert _corners(by_id(etree.fromstring(vector.encode()), 14642)[-1])[-1][1] == 105.57
    assert doc.to_svg(strict=True) == vector


@pytest.mark.parametrize("display", ["WedgedHashBegin", "WedgedHashEnd"])
def test_wide_end_clears_the_second_glyph_of_a_slanted_hn_contact(display: str) -> None:
    begin, end = (1, 2) if display == "WedgedHashBegin" else (2, 1)
    svg = render(
        '<fragment><n id="1" p="881.41 516.58"/>'
        '<n id="2" p="890.68 545.11" Element="7" NumHydrogens="1" NeedsClean="yes">'
        '<t p="894.28 549.01" BoundingBox="879.84 540.67 894.28 549.01" '
        'LabelAlignment="Right" Justification="Right" LabelJustification="Right">'
        '<s font="1" face="96" size="10">NH</s></t></n>'
        '<n id="4" p="851.41 516.58"/><b B="1" E="4"/>'
        f'<b id="3" B="{begin}" E="{end}" Display="{display}"/></fragment>',
        root='LineWidth="1" MarginWidth="2" HashSpacing="2.7" BoldWidth="4"',
        resources='<fonttable><font id="1" name="Arial"/></fonttable>',
    )
    bars = by_id(svg, 3)
    assert len(bars) == 8
    # Lower corner of the broad bar in ChemDraw's Cyclic Peptide export.
    assert max(y for bar in bars for _, y in _corners(bar)) == pytest.approx(539.316, abs=0.15)


@pytest.mark.parametrize(
    "runs",
    [
        '<s font="1" size="10" face="96">NH2</s>',
        '<s font="1" size="10">NH</s><s font="1" size="10" face="32">2</s>',
    ],
)
def test_subscript_to_the_right_does_not_shorten_the_bond_below_n(runs: str) -> None:
    svg = render(
        '<fragment><n id="1" p="193.96 31.28" Element="7" NumHydrogens="2">'
        '<t p="190.36 34.85" BoundingBox="190.36 26.51 208.92 36.95" '
        f'LabelAlignment="Left">{runs}</t></n><n id="2" p="193.96 61.28"/>'
        '<n id="3" p="219.94 76.28"/><b B="2" E="3"/>'
        '<b id="4" B="1" E="2" Display="WedgedHashEnd"/></fragment>',
        root='LineWidth="1" MarginWidth="2" HashSpacing="2.7" BoldWidth="4"',
        resources='<fonttable><font id="1" name="Arial"/></fonttable>',
    )
    bars = by_id(svg, 4)
    assert len(bars) == 8
    assert _corners(bars[0])[0][1] == pytest.approx(36.80, abs=0.02)


@pytest.mark.parametrize("display", ["WedgedHashBegin", "WedgedHashEnd"])
def test_single_bar_starts_at_the_first_end_even_when_the_wedge_is_reversed(display: str) -> None:
    (bar,) = _bond(display, True, True, 7)
    corners = _corners(bar)
    assert [p[0] for p in corners] == [2.49, 2.49, 3.79, 3.79]
    assert corners[0][1] == (0.65 if display == "WedgedHashBegin" else 1.725)
