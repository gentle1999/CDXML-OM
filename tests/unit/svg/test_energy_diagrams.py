"""Regressions from the Feng drawings. See the source and CC BY notice with the fixtures."""

from __future__ import annotations

from collections import Counter

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import NS, by_id, coords

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page

FENG = FIXTURES / "literature/feng-2026"


@pytest.mark.parametrize(
    ("figure", "bonds", "labels", "arrows", "graphics", "areas", "frame"),
    [
        ("FigS27", 293, 149, 25, 12, 2, "167.1 66.28 639.08 438.29"),
        ("FigS31", 254, 120, 24, 1, 0, "172.24 211.08 661.7 417.84"),
    ],
)
def test_render_matches_application_counts_and_preserves_drawings(
    figure: str, bonds: int, labels: int, arrows: int, graphics: int, areas: int, frame: str
) -> None:
    doc = CDXMLDocument.from_file(FENG / f"{figure}.cdxml")
    before = doc.to_string()
    result = render_page(doc.pages[0], strict=True)
    assert doc.to_string() == before
    svg = etree.fromstring(result.svg.encode())
    assert svg.attrib["viewBox"] == frame
    assert not svg.findall(".//" + NS + "image")
    displayed = Counter(g.get("data-cdxml-tag") for g in svg.iter(NS + "g"))
    assert displayed["b"] == bonds
    assert displayed["t"] == labels
    assert displayed["arrow"] == arrows
    assert displayed["graphic"] == graphics
    assert displayed["ColoredMolecularArea"] == areas
    assert result.svg == CDXMLDocument.from_string(before).to_svg(strict=True)
    text = "".join(svg.itertext())
    assert "ΔG" in text and "kcal/mol" in text
    assert all(greek in text for greek in "αβγ")
    caption = "C-H activation" if figure == "FigS27" else "C-H bond activation"
    assert "Deuteration" in text and caption in text


def test_s27_perimeters_arc_direction_and_inner_ring() -> None:
    svg = etree.fromstring(CDXMLDocument.from_file(FENG / "FigS27.cdxml").to_svg().encode())
    assert len(svg.findall(".//" + NS + "polygon")) == 2
    for i, identifier in enumerate([104198, 104205]):
        assert svg[i] == by_id(svg, identifier)
        polygon = svg[i][0]
        assert polygon.get("fill") == "#ebebeb"
        assert len(polygon.attrib["points"].split()) == 16
    assert by_id(svg, 48277)[0].get("stroke-width") == "2.01"
    stem, top, bottom = by_id(svg, 81927)
    assert coords(stem) == pytest.approx((800.12, 69.18, 800.12, 75.78))
    assert coords(top) == pytest.approx((801.92, 70.98, 798.32, 70.98))
    assert coords(bottom)[1::2] == pytest.approx((73.98, 73.98))
    arc, head = by_id(svg, 104219)
    assert arc.attrib["d"].startswith("M 285.06 289.08 A 14.11 14.11 0 0 1 ")
    assert "L 307.14 286.04" in head.attrib["d"]
    for identifier in (3112, 90452, 103895):
        outer, inner = map(coords, by_id(svg, identifier))
        assert inner[1] - outer[1] == pytest.approx(13.5 * 0.18)


def test_s31_crossing_energy_paths_and_conjugated_ring() -> None:
    svg = etree.fromstring(CDXMLDocument.from_file(FENG / "FigS31.cdxml").to_svg().encode())
    (blue,) = by_id(svg, 82027)
    (red,) = by_id(svg, 82173)
    assert blue.get("fill") == "#0000ff" and blue.get("d").count("Z") == 2
    assert red.get("stroke") == "#ff0000"
    # Each bold energy level meets two oblique connectors on the same side.
    # Compare the three vertices of its end face in the native EPS.
    for identifier, face in (
        (49941, (212.122, 458.865, 211.82, 459.87, 211.304, 460.875)),
        (82229, (794.815, 474.505, 794.38, 473.50, 794.090, 472.495)),
    ):
        (level,) = by_id(svg, identifier)
        vertices = [float(x) for x in level.attrib["d"].split() if x not in {"M", "L", "Z"}]
        assert vertices[:6] == pytest.approx(face, abs=0.003)
    # The two cut faces run parallel to red 82173. These vertices are
    # measured in the original ChemDraw EPS, independently of PNG scaling.
    points = [float(c) for c in blue.get("d").split() if c not in {"M", "L", "Z"}]
    cuts = sorted((x, y) for x, y in zip(points[::2], points[1::2], strict=True) if 580 < x < 590)
    expected = [(581.71, 328.923), (583.18, 327.776), (588.15, 319.101), (589.62, 317.954)]
    for point, native in zip(cuts, expected, strict=True):
        assert point == pytest.approx(native, abs=0.01)
    assert by_id(svg, 63929)[0].attrib["stroke-dasharray"]
    outer, inner = map(coords, by_id(svg, 86797))
    assert inner[1] < outer[1]
    # Both tracks stop on a common plane at N 86789.
    dx, dy = outer[2] - outer[0], outer[3] - outer[1]
    assert (outer[2] - inner[2]) * dx + (outer[3] - inner[3]) * dy == pytest.approx(0, abs=1e-4)


def test_s31_native_viewport_aligns_the_axis_and_both_sides_of_the_frame() -> None:
    doc = CDXMLDocument.from_file(FENG / "FigS31.cdxml")
    before = doc.to_string()
    width, height = 5512, 3484
    result = render_page(doc.pages[0], raster_size=(width, height), strict=True)
    svg = etree.fromstring(result.svg.encode())
    box = result.bounds
    scale = min(width / (box.right - box.left), height / (box.bottom - box.top))
    offset = (width - scale * (box.right - box.left)) / 2

    # The arrow and frame retain their drawing coordinates. At 600 dpi,
    # rounding the padded crop adds one column and two rows to the viewport.
    axis = coords(by_id(svg, 87241)[0])[0]
    rect, lead = by_id(svg, 63929)
    assert rect.get("transform") == "translate(185.13 312.08) rotate(-90)"
    # The first visible dash starts on the arc just before the tangent.
    assert lead.get("transform") == rect.get("transform")
    assert coords(lead) == pytest.approx((2.89767, 0.06917, 3.6, 0))
    assert lead.get("stroke-width") == rect.get("stroke-width")
    assert axis == 176.24 and rect.get("height") == "99.12"
    assert scale == pytest.approx(600 / 72)
    assert (box.left * scale, box.top * scale) == pytest.approx((1438, 1758))
    # Center columns of the three five-pixel strokes in FigS31.png (zero based).
    columns = [int(offset + (x - box.left) * scale) for x in (axis, 185.13, 284.25)]
    assert columns == [30, 104, 930]
    assert sum(map(float, rect.attrib["stroke-dasharray"].split())) * scale == pytest.approx(
        42, abs=0.001
    )
    assert doc.to_string() == before
    assert 'viewBox="172.24 211.08 661.7 417.84"' in doc.to_svg()
