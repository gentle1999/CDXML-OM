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
def test_single_bar_starts_at_the_first_end_even_when_the_wedge_is_reversed(display: str) -> None:
    (bar,) = _bond(display, True, True, 7)
    corners = _corners(bar)
    assert [p[0] for p in corners] == [2.49, 2.49, 3.79, 3.79]
    assert corners[0][1] == (0.65 if display == "WedgedHashBegin" else 1.725)
