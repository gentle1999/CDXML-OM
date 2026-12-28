"""Stroke geometry at document scale and at a specified PNG viewport."""

from __future__ import annotations

from math import hypot

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords, render

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page

CONTROLS = FIXTURES / "chemdraw/experiments/03/controls/saved"


def edge(style: str, length: float = 30) -> str:
    return (
        f'<fragment><n id="1" p="0 0"/><n id="2" p="{length} 0"/>'
        f'<b id="3" B="1" E="2" {style}/></fragment>'
    )


def pattern(line: etree.Element) -> tuple[float, ...]:
    return tuple(float(x) for x in line.attrib["stroke-dasharray"].split())


def assert_dashes(line: etree.Element, count: int) -> None:
    x, y, x2, y2 = coords(line)
    step = hypot(x2 - x, y2 - y) / (2 * count - 1)
    assert pattern(line) == pytest.approx((step, step), abs=1e-5)
    assert "stroke-linecap" not in line.attrib


@pytest.mark.parametrize(
    ("length", "spacing", "count"),
    [
        (6, 2.7, 1),
        (7.01, 2.7, 1),
        (7.02, 2.7, 1),
        (7.03, 2.7, 2),
        (14.04, 2.7, 3),
        (14.4, 2.49, 3),
        (30, 2.7, 5),
        (30, 4, 3),
        (39, 3, 6),
        (100, 2.7, 15),
    ],
)
def test_dashes_fill_each_bond_between_two_inked_ends(
    length: float, spacing: float, count: int
) -> None:
    svg = render(edge(f'Display="Dash" HashSpacing="{spacing}"', length), root='HashSpacing="5"')
    assert_dashes(by_id(svg, 3)[0], count)


def test_ring_tracks_have_independent_lengths_and_counts() -> None:
    for name in ("A12", "A13"):
        doc = CDXMLDocument.from_file(CONTROLS / f"{name}.cdxml")
        svg = etree.fromstring(doc.to_svg(strict=True).encode())
        bond = by_id(svg, 10)
        outer, inner = bond.findall(NS + "line")
        assert len(bond.findall(NS + "path")) == (1 if name == "A13" else 0)
        if name == "A12":
            assert "stroke-dasharray" not in outer.attrib
        else:
            assert_dashes(outer, 5)
        assert_dashes(inner, 4)


def test_short_dashed_bonds_keep_their_pattern_after_diagonal_label_trimming() -> None:
    doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026/FigS31.cdxml")
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert_dashes(by_id(svg, 82517)[0], 3)
    raster = etree.fromstring(doc.to_svg(strict=True, raster_size=(5512, 3484)).encode())
    assert_dashes(by_id(raster, 82517)[0], 2)
    assert_dashes(by_id(svg, 86814)[0], 2)
    before, after = by_id(svg, 85948)
    assert pattern(before) == pattern(after)
    x, y, *_ = coords(before)
    a, b, x2, y2 = coords(after)
    assert float(after.attrib["stroke-dashoffset"]) == pytest.approx(hypot(a - x, b - y))
    assert pattern(after)[0] == pytest.approx(hypot(x2 - x, y2 - y) / 5, abs=1e-5)


def test_thick_aromatic_tracks_keep_clearance_unless_spacing_is_explicit() -> None:
    for extra, separation in [("", 3.25), ('BondSpacingAbs="2"', 2)]:
        svg = render(
            edge(f'Order="1.5" Display="Dash" {extra}', 14.4),
            root='BondSpacing="12" LineWidth="1.3"',
        )
        outer, inner = by_id(svg, 3)
        assert coords(inner)[1] - coords(outer)[1] == pytest.approx(separation)


@pytest.mark.parametrize(
    "style",
    [
        'Display="DottedHydrogen"',
        'Display2="DottedHydrogen"',
        'Display="Dash" Display2="DottedHydrogen"',
    ],
)
def test_hydrogen_dots_compensate_for_both_round_caps(style: str) -> None:
    svg = render(edge(style), root='LineWidth="1" HashSpacing="2.7"')
    (line,) = by_id(svg, 3)
    assert line.get("stroke-linecap") == "round"
    assert line.get("stroke-width") == "1.2"
    assert pattern(line) == pytest.approx((0.15, 2.55))
    thick = render(edge(style), root='LineWidth="1.3" HashSpacing="2.49"')
    assert pattern(by_id(thick, 3)[0]) == pytest.approx((0, 2.805))


def test_secondary_dots_on_double_bond_keep_the_primary_dash() -> None:
    svg = render(edge('Order="2" Display="Dash" Display2="DottedHydrogen"'))
    primary, secondary = by_id(svg, 3)
    assert_dashes(primary, 5)
    assert secondary.get("stroke-linecap") == "round"


@pytest.mark.parametrize("display", ["Dash", "Dot", "DashDot", "DottedHydrogen"])
def test_crossing_clips_a_pattern_without_restarting_it(display: str) -> None:
    svg = render(
        '<fragment><n id="1" p="0 0"/><n id="2" p="30 0"/>'
        '<n id="3" p="12 -10"/><n id="4" p="12 10"/>'
        f'<b id="5" B="1" E="2" Display="{display}" CrossingBonds="6" Z="1"/>'
        '<b id="6" B="3" E="4" Order="2" Display="Bold" DoublePosition="Left" Z="2"/>'
        "</fragment>",
        root='HashSpacing="2.7" MarginWidth="1.6"',
    )
    left, right = by_id(svg, 5)
    expected = by_id(render(edge(f'Display="{display}"'), root='HashSpacing="2.7"'), 3)[0]
    assert pattern(left) == pattern(right) == pattern(expected)
    assert "stroke-dashoffset" not in left.attrib
    assert float(right.attrib["stroke-dashoffset"]) == pytest.approx(coords(right)[0])
    # A mixed double bond in ChemDraw has equal clearance outside both
    # tracks, half the mean width plus the margin on each side.
    main, thin = by_id(svg, 6)
    assert [float(line.attrib["stroke-width"]) for line in (main, thin)] == [2.0, 0.6]
    xs = [coords(line)[0] for line in (main, thin)]
    clearance = 1.6 + (2.0 + 0.6) / 4
    assert coords(left)[2] == pytest.approx(min(xs) - clearance)
    assert coords(right)[0] == pytest.approx(max(xs) + clearance)


@pytest.mark.parametrize(
    ("pixels", "frame_step", "dot_pitch"),
    [
        (None, 2.49, 2.49),
        ((400, 200), 2.5, 2.5),
        ((400, 300), 2.5, 2.5),
        ((800, 300), 2.5, 7 / 3),
        ((1000, 500), 2.5, 2.4),
    ],
)
def test_viewport_selects_the_grid_without_resizing_the_svg(
    pixels: tuple[int, int] | None, frame_step: float, dot_pitch: float
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 100 50" HashSpacing="2.49" LineWidth="0.6"><page>'
        + edge('Display="Dash" Display2="DottedHydrogen"')
        + '<graphic id="4" GraphicType="Rectangle" RectangleType="RoundEdge Dashed" '
        'CornerRadius="600" BoundingBox="95 45 5 5"/>'
        '<arrow id="5" Tail3D="0 10 0" Head3D="40 10 0" LineType="Dashed"/>'
        '<curve id="6" CurvePoints="0 0 1 1 2 1 3 2 4 0 5 0" LineType="Dashed"/>'
        '<b id="7" B="1" E="2" Display="Dash"/></page></CDXML>'
    )
    before = doc.to_string()
    vector = doc.to_svg(padding=0)
    result = render_page(doc.pages[0], padding=0, raster_size=pixels, strict=True)
    assert result.svg == doc.to_svg(padding=0, raster_size=pixels)
    assert doc.to_string() == before and doc.to_svg(padding=0) == vector
    svg = etree.fromstring(result.svg.encode())
    assert svg.attrib["viewBox"] == "0 0 100 50" and svg.attrib["width"] == "100pt"
    assert_dashes(by_id(svg, 7)[0], 5)
    assert sum(pattern(by_id(svg, 3)[0])) == pytest.approx(dot_pitch, abs=1e-5)
    for i in (4, 5, 6):
        assert pattern(by_id(svg, i)[0]) == pytest.approx((frame_step, frame_step))
    frame = by_id(svg, 4)[0]
    assert frame.get("transform") == "translate(5 45) rotate(-90)"
    assert ("stroke-dashoffset" in frame.attrib) == (pixels is not None)
    assert coords(by_id(svg, 5)[0]) == (40, 10, 0, 10)


@pytest.mark.parametrize(
    ("pixels", "narrow", "wide"),
    [
        ((545, 1287), (14, 6), (14, 8)),
        ((851, 2010), (20, 10), (22, 12)),
        ((1135, 2679), (28, 14), (30, 14)),
        ((1361, 3215), (34, 16), (36, 18)),
        ((1701, 4018), (42, 20), (44, 22)),
        ((2042, 4822), (50, 24), (54, 26)),
    ],
)
def test_native_frame_and_dot_periods_at_six_export_sizes(
    pixels: tuple[int, int], narrow: tuple[int, int], wide: tuple[int, int]
) -> None:
    # Measured on ChemDraw 25.5.0.5789 PNGs. Each cell gives a full frame
    # period and the distance between dot centers, in pixels. The 200 x 478 pt
    # sheet has 2 pt padding per side. The dashed bond is 80 pt long.
    scale = min(pixels[0] / 204, pixels[1] / 482)
    for width, spacing, periods, count in [(0.6, 2.49, narrow, 13), (1, 2.7, wide, 12)]:
        doc = CDXMLDocument.from_string(
            f'<CDXML LineWidth="{width}" HashSpacing="{spacing}" BoundingBox="0 0 200 478">'
            '<page><graphic id="4" GraphicType="Rectangle" RectangleType="RoundEdge Dashed" '
            'CornerRadius="600" BoundingBox="169.12 126.74 70 70"/>'
            + edge('Display="Dash" Display2="DottedHydrogen"', 80)
            + '<b id="5" B="1" E="2" Display="Dash"/></page></CDXML>'
        )
        svg = etree.fromstring(doc.to_svg(raster_size=pixels, strict=True).encode())
        lengths = [sum(pattern(by_id(svg, i)[0])) * scale for i in (4, 3)]
        assert lengths == pytest.approx(periods, abs=0.001)
        assert_dashes(by_id(svg, 5)[0], count)


def test_pixel_pitch_includes_the_rounded_diameter_of_thick_dots() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 200 478" LineWidth="0.6"><page>'
        + edge('Display2="DottedHydrogen" HashSpacing="0.9"')
        + "</page></CDXML>"
    )
    svg = etree.fromstring(doc.to_svg(raster_size=(2042, 4822)).encode())
    on, off = pattern(by_id(svg, 3)[0])
    assert on == 0 and off * (4822 / 482) == pytest.approx(11, abs=0.001)


def test_frame_seam_preserves_orientation_and_fits_small_corners() -> None:
    svg = render(
        '<graphic id="1" GraphicType="Rectangle" RectangleType="Dashed" BoundingBox="40 20 0 0"/>'
        '<graphic id="2" GraphicType="Rectangle" RectangleType="RoundEdge" LineType="Dashed" '
        'CornerRadius="2000" BoundingBox="20 40 0 0" Center3D="10 20 0" '
        'MajorAxisEnd3D="10 40 0" MinorAxisEnd3D="0 20 0"/>'
        '<graphic id="3" GraphicType="Rectangle" BoundingBox="40 20 0 0"/>'
    )
    plain = by_id(svg, 1)[0]
    assert plain.get("transform") == "translate(40 20) rotate(-90) scale(1 -1)"
    rounded = by_id(svg, 2)
    assert rounded.get("transform") == "rotate(90 10 20)"
    assert rounded[0].get("transform") == "translate(-10 30) rotate(-90)"
    assert rounded[0].get("rx") == "10"
    solid = by_id(svg, 3)[0]
    assert solid.get("width") == "40" and not solid.get("transform")
    assert not solid.get("stroke-dasharray")


@pytest.mark.parametrize("pixels", [(0, 100), (-1, 20), (10, 0), (False, 100), (1.5, 2)])
def test_invalid_viewport_is_rejected(pixels: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match="raster_size"):
        CDXMLDocument.from_string("<CDXML><page/></CDXML>").to_svg(raster_size=pixels)
