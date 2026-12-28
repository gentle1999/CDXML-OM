from __future__ import annotations

import base64

import pytest
from lxml import etree
from tests.unit.svg.support import COLLECTED, NS, by_id, coords, render, saved

from cdxml_om import CDXMLDocument
from cdxml_om.svg import SVGRenderError, render_page


def test_arrow_endpoints_heads_and_legacy_direction() -> None:
    svg = render(
        '<arrow id="2" Tail3D="0 10 0" Head3D="40 10 0" ArrowheadHead="Full" '
        'HeadSize="1000" ArrowheadCenterSize="800" ArrowheadWidth="300"/>'
        '<graphic id="3" GraphicType="Line" BoundingBox="15 10 0 10" ArrowType="FullHead"/>',
        root='LineWidth="1"',
    )
    shaft, head = by_id(svg, 2)
    assert coords(shaft) == (0, 10, 32, 10)
    assert head.get("d") == "M 30 7 L 40 10 L 30 13 L 32 10 Z"
    assert "L 15 10" in by_id(svg, 3)[1].attrib["d"]


def test_curved_and_equilibrium_arrows() -> None:
    svg = render(
        '<arrow id="2" Tail3D="10 0 0" Head3D="0 10 0" Center3D="0 0 0" '
        'AngularSize="-90" ArrowheadHead="Full"/>'
        '<arrow id="3" Tail3D="0 20 0" Head3D="60 20 0" ArrowShaftSpacing="300" '
        'ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft" LineWidth="1"/>'
    )
    arc, head = by_id(svg, 2)
    assert arc.get("d").startswith("M 10 0 A 10 10 0 0 1 ")
    assert "L 0 10" in head.attrib["d"]
    assert arc.get("d").split()[-2:] == head.get("d").split()[-3:-1]
    lines = by_id(svg, 3).findall(NS + "line")
    assert len(lines) == 2
    assert abs(coords(lines[0])[1] - coords(lines[1])[1]) == 3
    assert len(by_id(svg, 3).findall(NS + "path")) == 2


@pytest.mark.parametrize(
    ("angle", "viewbox"),
    [(-90, "-0.5 -0.5 11 11"), (-270, "-0.5 -0.5 21 21"), (270, "-10.5 -10.5 21 21")],
)
def test_content_frame_includes_arc_extrema_after_edits(angle: int, viewbox: str) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><arrow Tail3D="10 0 0" Head3D="0 10 0" LineWidth="1" '
        f'AngularSize="{angle}" BoundingBox="45 45 55 55"/></page></CDXML>'
    )
    svg = etree.fromstring(doc.to_svg(frame="content", padding=0, strict=True).encode())
    assert svg.get("viewBox") == viewbox


def test_cubic_handles_and_closed_shape() -> None:
    svg = render(
        '<curve Closed="yes" id="4" CurvePoints="1 2 3 4 5 6 7 8 9 10 11 12" FillType="Solid"/>'
    )
    path = by_id(svg, 4)[0]
    assert path.attrib["d"] == "M 3 4 C 5 6 7 8 9 10 C 11 12 1 2 3 4 Z"
    assert path.attrib["fill"] == "#000000"
    assert saved("B36").find(".//" + NS + "path").get("d").startswith("M 82 110 C 85 133")


def test_brackets_ovals_and_oriented_rectangles() -> None:
    svg = render(
        '<graphic id="2" GraphicType="Bracket" BracketType="Square" '
        'BoundingBox="12 0 12 40" LipSize="60"/>'
        '<graphic id="3" GraphicType="Bracket" BracketType="Square" '
        'BoundingBox="-10 40 -10 0" LipSize="60"/>'
        '<graphic id="4" GraphicType="Rectangle" RectangleType="RoundEdge Dashed" '
        'CornerRadius="600" BoundingBox="45 20 5 0"/>'
        '<graphic id="5" GraphicType="Oval" BoundingBox="40 50 20 50" Center3D="20 50 0" '
        'MajorAxisEnd3D="40 50 0" MinorAxisEnd3D="20 60 0"/>'
    )
    assert by_id(svg, 2)[0].get("d") == ("M 9.08654 0 L 12 0 M 12 0 L 12 40 M 12 40 L 9.08654 40")
    assert by_id(svg, 3)[0].get("d") == (
        "M -7.08654 40 L -10 40 M -10 40 L -10 0 M -10 0 L -7.08654 0"
    )
    rect = by_id(svg, 4)[0]
    assert rect.get("transform") == "translate(5 20) rotate(-90)"
    assert rect.get("x") == rect.get("y") == "0"
    assert rect.get("width") == "20" and rect.get("height") == "40"
    assert rect.get("rx") == "3.6" and rect.get("stroke-dasharray") == "2.5 2.5"
    ellipse = by_id(svg, 5)[0]
    assert ellipse.get("rx") == "20" and ellipse.get("ry") == "10"


def test_sru_bracket_arms_face_inward_and_have_independent_caps() -> None:
    doc = CDXMLDocument.from_file(COLLECTED / "advanced-polymer-brackets.cdxml")
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    # N45 EPS has three separate strokes on each side and a 1.678 pt arm.
    for identifier, tip, stem in ((46, 207.942, 209.62), (47, 186.678, 185)):
        (path,) = by_id(svg, identifier)
        parts = path.attrib["d"].split()
        assert parts[::3] == ["M", "L"] * 3
        assert tuple(map(float, parts[1::3])) == pytest.approx(
            (tip, stem, stem, stem, stem, tip), abs=0.001
        )
    assert "".join(svg.itertext()) == "n"


@pytest.mark.parametrize("lip", ["", 'LipSize="0"', 'LipSize="30"', 'LipSize="120"'])
def test_square_arm_scales_with_directed_shaft_length(lip: str) -> None:
    svg = render(
        f'<graphic id="2" GraphicType="Bracket" BracketType="Square" {lip} '
        'BoundingBox="10 40 0 40"/>'
        f'<graphic id="3" GraphicType="Bracket" BracketType="Square" {lip} '
        'BoundingBox="0 0 20 20"/>'
    )
    assert by_id(svg, 2)[0].get("d").startswith("M 10 39.25 L 10 40 ")
    tip = by_id(svg, 3)[0].get("d").split()[1:3]
    assert tuple(map(float, tip)) == pytest.approx((-1.4625, 1.4625), abs=0.001)


def test_plus_handle_controls_size_but_does_not_rotate_or_translate_the_mark() -> None:
    mark = by_id(saved("B06"), 14640)
    horizontal, vertical = map(coords, mark)
    assert horizontal == pytest.approx((120.83584, 116, 127.16416, 116))
    assert vertical == pytest.approx((124, 112.83584, 124, 119.16416))
    assert mark[0].get("stroke-width") == "1.04"


def test_centered_circle_minus_and_radical_with_separate_charge_handle() -> None:
    svg = render(
        '<graphic id="2" GraphicType="Symbol" SymbolType="CircleMinus" BoundingBox="10 20 10 30"/>'
        '<graphic id="3" GraphicType="Symbol" SymbolType="RadicalCation" BoundingBox="1 4 6 4"/>'
        '<graphic id="4" GraphicType="Symbol" SymbolType="Electron" BoundingBox="20 30 11 30"/>'
    )
    circle, minus = by_id(svg, 2)
    assert circle.get("cx") == "10" and circle.get("cy") == "20"
    assert coords(minus)[1::2] == (20, 20)
    dot, _, vertical = by_id(svg, 3)
    assert dot.get("cx") == "1" and coords(vertical)[::2] == (6, 6)
    assert by_id(svg, 4)[0].get("r") == "1"


def test_embedded_png_is_local_and_other_payloads_are_not_replayed() -> None:
    image = saved("B40").find(".//" + NS + "image")
    assert image is not None
    prefix, content = image.attrib["href"].split(",")
    assert prefix == "data:image/png;base64"
    assert base64.b64decode(content).startswith(bytes.fromhex("89504e470d0a1a0a"))
    doc = CDXMLDocument.from_string(
        '<CDXML><page><embeddedobject id="1" BoundingBox="0 0 1 1" PNG="3c7376672f3e"/>'
        '<embeddedobject id="2" PNG="https://invalid" BoundingBox="0 0 3 3"/></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert len(result.issues) == 2 and "href" not in result.svg


@pytest.mark.parametrize("value", ["nan", "-5", "inf", "not-a-size"])
def test_unusable_dimensions_are_identified(value: str) -> None:
    with pytest.raises(SVGRenderError, match="arrow dimension|arrowhead_width"):
        render(f'<arrow Head3D="10 10 0" Tail3D="0 0 0" ArrowheadWidth="{value}"/>')
