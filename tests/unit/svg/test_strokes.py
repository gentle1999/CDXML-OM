"""Stroke geometry at document scale and at a specified PNG viewport."""

from __future__ import annotations

from math import hypot

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords, render

from cdxml_om import BoundingBox, CDXMLDocument
from cdxml_om.svg import render_page

CONTROLS = FIXTURES / "chemdraw/experiments/03/controls/saved"


def test_native_diagram_pens_snap_across_the_axis_of_straight_rules_and_arcs():
    doc = CDXMLDocument.from_string("""<CDXML LineWidth="1"><page>
      <arrow id="1" Tail3D="10 20 0" Head3D="60 20 0"/>
      <arrow id="2" Tail3D="70 20 0" Head3D="70 60 0"/>
      <arrow id="3" Tail3D="10 20 0" Head3D="60 60 0"/>
      <arrow id="4" Tail3D="10 20 0" Head3D="60 60 0" AngularSize="90"
             ArrowheadHead="Full" HeadSize="800"/>
    </page></CDXML>""")

    def pens(size):
        result = render_page(
            doc.pages[0], frame=BoundingBox(0, 0, 96, 96), padding=0, raster_size=size, strict=True
        )
        root = etree.fromstring(result.svg.encode())
        return [by_id(root, key)[0] for key in range(1, 5)]

    horizontal, vertical, oblique, arc = pens((400, 400))
    assert all(s.get("stroke-width") == "0.96" for s in (horizontal, vertical, arc))
    # 1 pt perpendicular to (50, 40) projects to 2.60 and 3.25 pixels.
    # Three pixels in each direction put opposite edges 0.36 pt from the centre.
    assert oblique.get("d") == "M 10.36 19.64 L 60.36 59.64 L 59.64 60.36 L 9.64 20.36 Z"
    assert oblique.get("stroke") == "none" and oblique.get("fill") == "#000000"
    for size in ((600, 600), None):
        lines = pens(size)
        assert all(s.get("stroke-width") == "1" for s in lines)
        assert coords(lines[2]) == (10, 20, 60, 60)


def test_native_oblique_shaft_keeps_dash_phase_and_subpixel_ink():
    doc = CDXMLDocument.from_string("""<CDXML LineWidth="1" HashSpacing="2.4"><page>
      <arrow id="1" Tail3D="10 20 0" Head3D="50 50 0" LineType="Dashed"
             ArrowheadType="Solid" ArrowheadHead="Full"/>
      <arrow id="2" Tail3D="10 31 0" Head3D="40 71 0" LineWidth="0.1"/>
      <arrow id="3" Tail3D="40 71 0" Head3D="10 31 0" LineWidth="0.1"/>
    </page></CDXML>""")
    root = etree.fromstring(
        doc.to_svg(
            frame=BoundingBox(0, 0, 96, 96), padding=0, raster_size=(400, 400), strict=True
        ).encode()
    )
    shaft, head = by_id(root, 1)
    assert coords(shaft) == (43, 44.75, 10, 20)
    assert shaft.get("stroke-dasharray") == "2.4 2.4" and "stroke-dasharray" not in head.attrib
    assert by_id(root, 2)[0].get("d") == "M 10.04 30.97 L 40.04 70.97 L 39.96 71.03 L 9.96 31.03 Z"
    assert by_id(root, 3)[0].get("d") == "M 39.96 71.03 L 9.96 31.03 L 10.04 30.97 L 40.04 70.97 Z"


def test_native_solid_tips_share_the_shaft_edge_without_an_added_outline():
    doc = CDXMLDocument.from_string("""<CDXML LineWidth="1"><page>
      <arrow id="1" Tail3D="8 10 0" Head3D="88 10 0"
        ArrowheadType="Solid" ArrowheadHead="Full" ArrowheadTail="Full"/>
      <arrow id="2" Tail3D="8 20 0" Head3D="88 20 0"
        ArrowheadType="Solid" ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft"
        ArrowShaftSpacing="300"/>
      <arrow id="3" Tail3D="8 36 0" Head3D="88 36 0"
        ArrowheadType="Solid" ArrowheadTail="HalfLeft"/>
      <arrow id="4" Tail3D="8 50 0" Head3D="88 50 0"
        ArrowheadType="Hollow" ArrowheadHead="Full"/>
      <arrow id="5" Tail3D="8 60 0" Head3D="88 64 0"
        ArrowheadType="Angle" ArrowheadHead="Full"/>
      <arrow id="6" Tail3D="8 70 0" Head3D="32 88 0"
        ArrowheadType="Solid" ArrowheadHead="Full"/>
      <arrow id="7" Tail3D="80 90 0" Head3D="80 70 0"
        ArrowheadType="Solid" ArrowheadHead="HalfRight"/>
    </page></CDXML>""")

    def view(pixels: int) -> etree.Element:
        result = render_page(
            doc.pages[0],
            frame=BoundingBox(0, 0, 96, 96),
            padding=0,
            raster_size=(pixels, pixels),
            strict=True,
        )
        return etree.fromstring(result.svg.encode())

    legacy = view(800)
    root = view(400)
    # At 300 dpi the first wing includes one extra row. The second tip
    # rotates the same local profile instead of growing on the same side.
    shaft, front, back = by_id(root, 1)
    assert coords(shaft) == (16.51, 10, 79.49, 10)
    assert front.attrib["d"].startswith("M 78 7.26 L 88 10 L 78 12.5 C ")
    assert back.attrib["d"].startswith("M 18 12.74 L 8 10 L 18 7.5 C ")
    top, first, bottom, second = by_id(root, 2)
    assert top.get("stroke-width") == bottom.get("stroke-width") == "0.96"
    assert first.attrib["d"].startswith("M 89.5 18.98 L 80.75 18.98 C ")
    assert second.attrib["d"].startswith("M 6.5 21.02 L 15.25 21.02 C ")
    spin = by_id(root, 3)[1]
    assert spin.attrib["d"].startswith("M 8 35.52 L 16.75 35.52 C ")
    assert spin.attrib["d"].endswith("18 38.74 Z")
    vertical = by_id(root, 7)[1]
    assert vertical.attrib["d"].startswith("M 79.52 70 L 79.52 78.75 C ")
    assert vertical.attrib["d"].endswith("82.5 80 Z")
    oblique, head = by_id(root, 6)
    assert oblique.attrib["d"].startswith("M 8.36 69.64 L ")
    assert oblique.get("stroke") == "none" and oblique.get("fill") == "#000000"
    assert head.get("d") == by_id(legacy, 6)[1].get("d")
    for tip in (front, back, first, second, spin, vertical, head):
        assert tip.get("fill") == "#000000"
        assert tip.get("stroke") == "none" and tip.get("stroke-width") == "0"
    for key, fill in [(4, "#ffffff"), (5, "none")]:
        outline = by_id(root, key)[1]
        assert outline.get("fill") == fill
        assert outline.get("stroke") == "#000000" and outline.get("stroke-width") == "1"
    assert by_id(legacy, 1)[1].get("stroke-width") == "0.12"
    assert by_id(legacy, 2)[1].get("stroke-width") == "0.12"
    assert etree.tostring(view(800)) == etree.tostring(legacy)


def test_native_rounded_frame_starts_dashes_at_tangent_and_uses_plain_width_for_radius():
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1.08" BoldWidth="2.16" HashSpacing="2.16"><page>'
        '<graphic id="1" GraphicType="Rectangle" RectangleType="RoundEdge Dashed Bold" '
        'CornerRadius="600" BoundingBox="100 45 12 6"/>'
        "</page></CDXML>"
    )
    for size, lead in [(None, False), ((500, 250), False), ((1000, 500), True)]:
        result = render_page(
            doc.pages[0], frame=BoundingBox(0, 0, 120, 60), padding=0, raster_size=size
        )
        group = by_id(etree.fromstring(result.svg.encode()), 1)
        if size == (500, 250):
            path = group[0].get("d")
            assert group[0].tag == NS + "path"
            assert path.startswith("M 6.48 0 L 32.52 0 C ")
            assert "39 6.48 L 39 81.52" in path and path.endswith(" 6.48 0 Z")
            assert path.count(" C ") == 64
            assert group[0].get("stroke-dasharray") == "2.16 2.16"
            assert group[0].get("transform") == "translate(12 45) rotate(-90)"
        else:
            assert group[0].get("rx") == "6.48"
        assert group[0].get("stroke-width") == "2.16"
        assert ("stroke-dashoffset" in group[0].attrib) == lead
        assert len(group) == (2 if lead else 1)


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
            edge(f'Order="1.5" Display="Dash" Display2="Dash" {extra}', 14.4),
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


@pytest.mark.parametrize("angle,command", [(-90, "C"), (-130, "A")])
def test_dashed_arc_starts_at_the_head_without_reversing_its_bend(angle, command):
    svg = render(
        '<arrow id="3" Head3D="40 40 0" Tail3D="20 20 0" LineType="Dashed" '
        f'AngularSize="{angle}" Center3D="20 40 0" MajorAxisEnd3D="40 40 0" '
        'MinorAxisEnd3D="20 60 0" HashSpacing="2.7"/>'
    )
    path = by_id(svg, 3)[0]
    assert pattern(path) == (2.7, 2.7)
    parts = path.get("d").split()
    assert parts[:4] == ["M", "40", "40", command]
    assert parts[-2:] == ["20", "20"]
    if command == "A":
        assert parts[-3] == "0"
    else:
        assert parts[4] == "40" and parts[7] == "20"
