"""Partial occlusion of a bond at the end of a higher stroke."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords, render, saved

from cdxml_om import Bond, CDXMLDocument, Node

_EXPERIMENT = FIXTURES / "chemdraw/experiments/03"
_Point = tuple[float, float]


def _polygons(shape: etree.Element) -> list[list[_Point]]:
    assert shape.tag == NS + "path" and shape.get("stroke") == "none"
    paths = shape.attrib["d"].removesuffix(" Z").removeprefix("M ").split(" Z M ")
    return [
        [(float(x), float(y)) for x, y in (pair.split() for pair in path.split(" L "))]
        for path in paths
    ]


# Vertices measured from the filled paths in ChemDraw 25.5 EPS, in points.
# Moving B36 right by 1 pt in C25 leaves just one small triangle.
_ORIGINAL = [
    [(338.1335, 177.6515), (338.3735, 177.513), (338.304, 177.9465)],
    [(338.7835, 178.777), (338.4145, 178.138), (339.5705, 178.323)],
]
_MOVED = [[(339.7405, 178.6055), (339.562, 178.3215), (340.0645, 178.402)]]


@pytest.mark.parametrize(
    "source,expected",
    [
        ("collected/bond-three-center.cdxml", _ORIGINAL),
        ("paired/saved/B25.cdxml", _ORIGINAL),
        ("paired/saved/C25.cdxml", _MOVED),
    ],
)
def test_attachment_leaves_only_the_native_boron_bond_tips(
    source: str, expected: list[list[_Point]]
) -> None:
    doc = CDXMLDocument.from_file(_EXPERIMENT / source)
    before = doc.to_string()
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    (shape,) = by_id(svg, 39)
    assert shape.get("fill") == "#000000"
    actual = _polygons(shape)
    for part, reference in zip(sorted(map(sorted, actual)), expected, strict=True):
        for point, target in zip(part, sorted(reference), strict=True):
            assert point == pytest.approx(target, abs=0.02)
    assert coords(by_id(svg, 48)[0])[2:] == (340.74, 176.90)
    assert list(svg.itertext()) == ["B", "B", "H"]
    assert not svg.findall(f".//{NS}g[@data-cdxml-id='40']")
    assert doc.to_string() == before


def test_attachment_keeps_color_and_stops_cutting_when_foreground_is_hidden() -> None:
    doc = CDXMLDocument.from_file(_EXPERIMENT / "collected/bond-three-center.cdxml")
    doc.get(Bond, 39).color = 4
    svg = etree.fromstring(doc.to_svg(strict=True, raster_size=(193, 340)).encode())
    assert by_id(svg, 39)[0].get("fill") == "#ff0000"
    assert by_id(svg, 48)[0].get("stroke") == "#000000"
    doc.get(Bond, 48).visible = False
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    (line,) = by_id(svg, 39)
    assert line.tag == NS + "line" and line.get("stroke") == "#ff0000"
    assert not svg.findall(f".//{NS}g[@data-cdxml-id='40']")


@pytest.mark.parametrize("width,dx", [(0.6, 2.0785), (1.3, 4.5035)])
def test_deleting_the_bond_exposes_the_unconnected_attachment_marker(
    width: float, dx: float
) -> None:
    # Removing bond 48 entirely in ChemDraw leaves a six-arm mark on 40.
    doc = CDXMLDocument.from_file(_EXPERIMENT / "collected/bond-three-center.cdxml")
    doc.get(Bond, 39).crossing_bonds = ()
    doc.delete(doc.get(Bond, 48))
    doc.get(Node, 40).color = 4
    doc.root.line_width = width
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert by_id(svg, 39)[0].tag == NS + "line"
    vertical, down, up = by_id(svg, 40)
    x, y = 340.74, 176.90
    assert coords(vertical) == pytest.approx((x, y - 4 * width, x, y + 4 * width))
    for stroke in (vertical, down, up):
        assert stroke.get("stroke") == "#ff0000"
        assert float(stroke.attrib["stroke-width"]) == width
    assert coords(down) == pytest.approx((x - dx, y - 2 * width, x + dx, y + 2 * width), abs=0.001)
    assert coords(up) == pytest.approx((x + dx, y - 2 * width, x - dx, y + 2 * width), abs=0.001)


def _crossing(
    end: float, *, lower: str = "", upper: str = "", reverse: bool = False, margin: float = 1
) -> etree.Element:
    start, stop = (4, 3) if reverse else (3, 4)
    return render(
        '<fragment><n id="1" p="0 0"/><n id="2" p="10 0"/>'
        f'<n id="3" p="5 -6"/><n id="4" p="5 {end}"/>'
        f'<b id="5" B="1" E="2" CrossingBonds="6" Z="1" {lower}/>'
        f'<b id="6" B="{start}" E="{stop}" CrossingBonds="5" Z="2" {upper}/></fragment>',
        root=f'LineWidth="2" BoldWidth="4" MarginWidth="{margin}"',
    )


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "end,lower,upper,margin,area",
    [
        (0, "", "", 1, 12),  # Exactly at the intersection. Two 3 x 2 strips survive.
        (-0.5, "", "", 1, 14),  # The strip beyond the end adds 4 x 0.5.
        (0, "", "", 0, 18),
        (0, 'Display="Bold"', "", 1, 28),
        (0, "", 'Display="Bold"', 1, 8),
    ],
)
def test_end_cut_depends_on_both_widths_and_the_margin(
    reverse: bool, end: float, lower: str, upper: str, margin: float, area: float
) -> None:
    svg = _crossing(end, lower=lower, upper=upper, reverse=reverse, margin=margin)
    (shape,) = by_id(svg, 5)
    total = 0.0
    for part in _polygons(shape):
        edges = zip(part, part[1:] + part[:1], strict=True)
        total += abs(sum(x * v - y * u for (x, y), (u, v) in edges)) / 2
    assert total == pytest.approx(area)
    assert len(by_id(svg, 6)) == 1
    assert not svg.findall(".//" + NS + "rect")


def test_disjoint_and_fully_covered_strokes() -> None:
    (unchanged,) = by_id(_crossing(-2.5), 5)
    assert coords(unchanged) == (0, 0, 10, 0)
    covered = _crossing(0, upper='LineWidth="8"')
    assert not covered.findall(f".//{NS}g[@data-cdxml-id='5']")
    assert coords(by_id(covered, 6)[0]) == (5, -6, 5, 0)


@pytest.mark.parametrize("reverse", [False, True])
def test_oblique_gap_follows_both_sides_of_the_upper_stroke(reverse: bool) -> None:
    start, end = (4, 3) if reverse else (3, 4)
    svg = render(
        '<fragment><n id="1" p="0 0"/><n id="2" p="20 0"/>'
        '<n id="3" p="5 10"/><n id="4" p="15 -10"/>'
        '<b id="5" B="1" E="2" CrossingBonds="6" Z="1" alpha="0.5"/>'
        f'<b id="6" B="{start}" E="{end}" CrossingBonds="5" Z="2"/></fragment>',
        root='LineWidth="2" MarginWidth="1"',
    )
    lower = by_id(svg, 5)
    assert lower.get("opacity") == "0.5"
    (shape,) = lower
    left, right = sorted(_polygons(shape), key=lambda poly: min(p[0] for p in poly))
    for piece, side in [(left, -1), (right, 1)]:
        cuts = [(x, y) for x, y in piece if 0 < x < 20]
        assert sorted(y for x, y in cuts) == [-1, 1]
        # The line 2x + y = 20 has an exclusion radius of 1 + 1 points.
        for x, y in cuts:
            assert (2 * x + y - 20) / 5**0.5 == pytest.approx(2 * side, abs=1e-5)


@pytest.mark.parametrize("name", ["B42", "C42"])
def test_ch3_contacts_and_gap_follow_the_edited_label(name: str) -> None:
    svg = saved(name)
    # The other bond is unchanged when the top left carbon is moved.
    (upper,) = by_id(svg, 14638)
    assert coords(upper) == pytest.approx((91.39075, 138.60925, 126.2035, 103.7965), abs=0.02)
    lower = by_id(svg, 14633)
    if name == "B42":
        first, last = map(coords, lower)
        assert first[:2] == pytest.approx((94.899, 104.899), abs=0.02)
        assert last[2:] == pytest.approx((126.637, 136.637), abs=0.02)
    else:
        (shape,) = lower
        parts = _polygons(shape)
        assert len(parts) == 2
        start, end = sorted(p for part in parts for p in part if p[0] < 100)
        assert start == pytest.approx((98.5605, 108.6855), abs=0.05)
        assert end == pytest.approx((99.491, 107.778), abs=0.05)
