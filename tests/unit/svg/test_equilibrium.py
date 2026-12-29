"""Geometry from ChemDraw 25.5 straight equilibrium arrow exports."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import NS, SAVED, artwork, by_id, coords, render

from cdxml_om import CDXMLDocument
from cdxml_om.svg import SVGRenderError


def _pair(
    *,
    tail: str = "100 120",
    head: str = "220 120",
    side: str = "HalfLeft",
    attributes: str = "",
) -> CDXMLDocument:
    return CDXMLDocument.from_string(
        '<CDXML LineWidth="1" HashSpacing="2.49"><page>'
        f'<arrow id="2" Tail3D="{tail} 0" Head3D="{head} 0" ArrowShaftSpacing="300" '
        f'ArrowheadHead="{side}" ArrowheadTail="{side}" HeadSize="1000" '
        f'ArrowheadCenterSize="875" ArrowheadWidth="250" {attributes}/></page></CDXML>'
    )


def _tip(shape: etree.Element) -> tuple[float, float]:
    move, x, y, *rest = shape.attrib["d"].split()
    assert move == "M" and rest[0] == "L" and rest[3] == "C" and rest[-1] == "Z"
    return float(x), float(y)


@pytest.mark.parametrize(("name", "color"), [("B29", "#000000"), ("C29", "#ff0000")])
def test_saved_pair_and_separate_full_arrow(name: str, color: str) -> None:
    doc = CDXMLDocument.from_file(SAVED / f"{name}.cdxml")
    source = doc.to_string()
    vector = artwork(doc.to_svg(strict=True))
    assert vector.get("viewBox") == "116.05 93.12 92.9 80.71"
    assert len(vector) == 2  # No second copy from either superseded graphic.
    ordinary, full = by_id(vector, 14637)
    assert ordinary.get("stroke") == full.get("fill") == color
    assert coords(ordinary) == (187.931, 100, 120, 100)
    lower, left, upper, right = by_id(vector, 14638)
    assert coords(lower) == (135.119, 166.95, 205, 166.95)
    assert coords(upper) == (189.881, 163.05, 120, 163.05)
    assert left.get("fill") == right.get("fill") == "#000000"
    assert left.get("stroke-width") == right.get("stroke-width") == "0"
    assert left.get("d") == (
        "M 118.05 166.3 L 135.119 166.3 C 135.119 169.08362 137.55 171.825 137.55 171.825 Z"
    )
    assert right.get("d") == (
        "M 206.95 163.7 L 189.881 163.7 C 189.881 162.21638 187.45 158.175 187.45 158.175 Z"
    )

    assert doc.to_string() == source


@pytest.mark.parametrize(
    ("size", "viewbox", "pixel", "ordinary_width"),
    [
        ((776, 674), "115.92 93 93.12 80.88", "0.12", "1.32"),  # PNG, 600 dpi.
        ((388, 338), "115.92 92.88 93.12 81.12", "0.24", "1.2"),  # TIFF, 300 dpi.
    ],
)
def test_b29_half_head_outline_tracks_the_native_pixel_size(
    size: tuple[int, int], viewbox: str, pixel: str, ordinary_width: str
) -> None:
    doc = CDXMLDocument.from_file(SAVED / "B29.cdxml")
    vector = etree.fromstring(doc.to_svg(strict=True).encode())
    raster = etree.fromstring(doc.to_svg(strict=True, raster_size=size).encode())
    assert raster.get("viewBox") == viewbox
    assert by_id(raster, 14637)[0].get("stroke-width") == ordinary_width
    head = by_id(raster, 14637)[1]
    assert head.get("stroke-width") == pixel and head.get("stroke-linejoin") == "round"
    assert head.get("d") == by_id(vector, 14637)[1].get("d")
    assert by_id(vector, 14637)[1].get("stroke-width") == "0"
    for a, b in zip(by_id(vector, 14638), by_id(raster, 14638), strict=True):
        if a.tag == NS + "line":
            assert coords(a) == coords(b) and b.get("stroke-width") == "1.3"
        else:
            assert a.get("d") == b.get("d") and b.get("stroke-width") == pixel
    assert etree.tostring(vector, encoding="unicode") == doc.to_svg(strict=True)


def test_impossible_pixel_grid_keeps_the_saved_bounds_and_nominal_pen() -> None:
    # Both 600 and 601 dpi fit the PNG span. An extra row rules out 600,
    # but rounding both outside edges at 601 would need 777 columns.
    doc = CDXMLDocument.from_file(SAVED / "B29.cdxml")
    svg = etree.fromstring(doc.to_svg(strict=True, raster_size=(776, 675)).encode())
    assert svg.get("viewBox") == "116.05 93.12 92.9 80.71"
    assert by_id(svg, 14637)[0].get("stroke-width") == "1.3"


@pytest.mark.parametrize(
    ("head", "tail", "side", "first", "second"),
    [
        ("220 120", "100 120", "HalfRight", (221.5, 121), (98.5, 119)),
        ("120 80", "120 200", "HalfLeft", (119, 78.5), (121, 201.5)),
        ("212 184", "100 100", "HalfLeft", (213.8, 184.1), (98.2, 99.9)),
        ("112 84", "212 159", "HalfRight", (111.4, 82.3), (212.6, 160.7)),
    ],
)
def test_tips_follow_the_local_axis(head, tail, side, first, second) -> None:
    doc = _pair(head=head, tail=tail, side=side)
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert [_tip(p) for p in by_id(svg, 2).findall(NS + "path")] == [first, second]


@pytest.mark.parametrize(
    ("side", "ratio", "ends"),
    [
        ("HalfLeft", 0, (100, 221.5, 220, 98.5)),
        ("HalfLeft", 100, (100, 221.5, 220, 98.5)),
        ("HalfLeft", 50, (130, 192.1875, 220, 100)),
        ("HalfLeft", 200, (100, 220, 192.1875, 127.8125)),
        ("HalfRight", 50, (100, 220, 190, 127.8125)),
        ("HalfRight", 200, (120.859375, 192.1875, 220, 100)),
    ],
)
def test_ratio_positions_both_butts_and_tips(side: str, ratio: int, ends) -> None:
    doc = _pair(side=side, attributes=f'ArrowEquilibriumRatio="{ratio}"')
    a, first, b, second = by_id(etree.fromstring(doc.to_svg(strict=True).encode()), 2)
    assert (coords(a)[2], _tip(first)[0], coords(b)[2], _tip(second)[0]) == pytest.approx(ends)


def test_short_arrow_scales_all_head_dimensions_and_content_bounds() -> None:
    doc = _pair(head="105 120")
    svg = etree.fromstring(doc.to_svg(strict=True, padding=0, frame="content").encode())
    assert svg.get("viewBox") == "98.5 117.66667 8 4.66667"
    line, first, _, _ = by_id(svg, 2)
    assert coords(line) == (103.58333, 118.5, 100, 118.5)
    assert _tip(first) == (106.5, 119)
    assert first.attrib["d"].endswith("103.16667 117.66667 Z")


def test_legacy_equilibrium_and_bold_shaft_use_plain_pen_for_dimensions() -> None:
    legacy = render(
        '<graphic id="3" GraphicType="Line" ArrowType="Equilibrium" '
        'BoundingBox="220 120 100 120" HeadSize="1000"/>',
        root='LineWidth="1"',
    )
    bold = _pair(attributes='LineType="Bold" BoldWidth="4"')
    wide = by_id(etree.fromstring(bold.to_svg(strict=True).encode()), 2)
    assert coords(by_id(legacy, 3)[0]) == coords(wide[0]) == (212.75, 118.5, 100, 118.5)
    assert _tip(by_id(legacy, 3)[1]) == (221.5, 119)
    assert wide[0].get("stroke-width") == "4" and _tip(wide[1]) == (221.5, 120.5)


@pytest.mark.parametrize("side", ["HalfLeft", "HalfRight"])
def test_dashed_shafts_keep_the_head_solid_and_start_from_the_correct_end(side: str) -> None:
    doc = _pair(side=side, attributes='LineType="Dashed"')
    for size, step in [(None, 2.49), ((1270, 120), 2.5)]:
        svg = etree.fromstring(doc.to_svg(strict=True, raster_size=size).encode())
        first, head, second, tail = by_id(svg, 2)
        assert "stroke-dasharray" not in head.attrib and "stroke-dasharray" not in tail.attrib
        assert (coords(first)[0], coords(second)[0]) == (
            (212.75, 107.25) if side == "HalfLeft" else (100, 220)
        )
        for shaft in (first, second):
            assert shaft.get("stroke-linecap") == "round"
            ink, gap = map(float, shaft.attrib["stroke-dasharray"].split())
            assert (ink + 1, gap - 1) == pytest.approx((step, step))
            offset = "0.1" if size and side == "HalfLeft" else None
            assert shaft.get("stroke-dashoffset") == offset


def test_nonpaired_heads_do_not_gain_equilibrium_extensions() -> None:
    svg = render(
        '<arrow id="2" Tail3D="100 120 0" Head3D="220 120 0" ArrowheadHead="HalfLeft"/>'
        '<arrow id="3" Tail3D="100 150 0" Head3D="220 150 0" ArrowheadHead="Full" '
        'ArrowheadTail="Full" ArrowShaftSpacing="300"/>',
        root='LineWidth="1"',
    )
    assert len(by_id(svg, 2)) == 2 and len(by_id(svg, 3)) == 4
    assert _tip(by_id(svg, 2)[1]) == (220, 120.5)
    for shape in by_id(svg, 3).iter(NS + "path"):
        assert " C " not in shape.attrib["d"]
        assert "L 220 " in shape.attrib["d"] or "L 100 " in shape.attrib["d"]


def test_malformed_ratio_is_reported() -> None:
    doc = _pair(attributes='ArrowEquilibriumRatio="-1"')
    with pytest.raises(SVGRenderError, match="arrow dimension"):
        doc.to_svg(strict=True)


@pytest.mark.parametrize("end,tip_y,join", [("Head", 10.5, 2.5), ("Tail", 9.5, 3.5)])
@pytest.mark.parametrize("side", ["HalfLeft", "HalfRight"])
def test_short_spin_heads_leave_a_shaft_and_meet_one_edge(end, tip_y, join, side):
    svg = render(f"""<arrow id="6" Tail3D="0 10 0" Head3D="6 10 0"
        Arrowhead{end}="{side}" ArrowheadType="Solid" HeadSize="1000"
        ArrowheadCenterSize="875" ArrowheadWidth="250" LineWidth="1"/>""")
    shaft, head = by_id(svg, 6)
    assert coords(shaft) == (0 if end == "Head" else 6, 10, join, 10)
    assert _tip(head) == (6 if end == "Head" else 0, tip_y if side == "HalfLeft" else 20 - tip_y)
    assert " C " in head.get("d")
