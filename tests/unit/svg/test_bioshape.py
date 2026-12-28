"""The two native pathway outlines retain independent axes, styles and edits."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import COLLECTED, NS, artwork, by_id, render

from cdxml_om import BioShape, CDXMLDocument

_PATHWAY = COLLECTED / "advanced-bio-shape-pathway.cdxml"


def _first_curve(path: etree.Element) -> tuple[float, ...]:
    data = path.get("d").split()
    assert data[0] == "M" and data[3] == "C" and data[-1] == "Z"
    return tuple(map(float, data[1:3] + data[4:10]))


def test_n48_outlines_and_only_the_replacement_arrow() -> None:
    doc = CDXMLDocument.from_file(_PATHWAY)
    original = doc.to_string()
    svg = artwork(doc.to_svg(strict=True))
    assert [e.get("data-cdxml-id") for e in svg] == ["36", "37", "43"]
    assert by_id(svg, 43).find(NS + "line") is not None
    enzyme, receptor = by_id(svg, 36)[0], by_id(svg, 37)[0]
    assert enzyme.get("fill") == receptor.get("fill") == "#b3b3b3"
    assert enzyme.get("d").count(" C ") == 6
    assert receptor.get("d").count(" C ") == 8
    # First control polygon on each native EPS outline in document points.
    assert _first_curve(enzyme) == pytest.approx(
        (114.43, 132, 114.43, 128.72, 116.97, 125.43, 122.04, 125.43), abs=0.01
    )
    assert _first_curve(receptor) == pytest.approx(
        (325.5, 138.07, 331.68, 138.07, 328.59, 134.78, 326.27, 134.78), abs=0.01
    )
    # Only the two sharp tips of the solid receptor need a clipped join.
    (rim,) = by_id(svg, 37)[1:]
    assert rim.get("fill") == receptor.get("stroke")
    assert rim.attrib["d"].count(" Z") == 2
    vertices = [float(v) for v in rim.attrib["d"].split() if v not in {"M", "L", "Z"}]
    assert min(vertices[1::2]) == pytest.approx(123.61, abs=0.01)
    assert min(vertices[::2]) + max(vertices[::2]) == pytest.approx(2 * 325.5)
    assert len(by_id(svg, 36)) == 1
    assert doc.to_string() == original


def test_moving_the_axes_rotates_the_shape_and_preserves_the_major_direction() -> None:
    doc = CDXMLDocument.from_file(_PATHWAY)
    base = etree.fromstring(doc.to_svg(strict=True).encode())
    enzyme, receptor = doc.get(BioShape, 36), doc.get(BioShape, 37)
    enzyme.major_axis_end_3d = (121, 138.57, 0)
    enzyme.minor_axis_end_3d = (127.57, 132, 0)
    receptor.minor_axis_end_3d = (325.5, 138.07, 0)
    moved = etree.fromstring(doc.to_svg(strict=True).encode())
    assert _first_curve(by_id(moved, 36)[0]) == pytest.approx(
        (121, 125.43, 124.28, 125.43, 127.57, 127.97, 127.57, 133.04), abs=0.01
    )
    assert by_id(moved, 37)[0].get("d") == by_id(base, 37)[0].get("d")
    enzyme.major_axis_end_3d = (141, 132, 0)
    enzyme.minor_axis_end_3d = (121, 122, 0)
    wide = etree.fromstring(doc.to_svg(strict=True).encode())
    assert _first_curve(by_id(wide, 36)[0]) == pytest.approx(
        (101, 132, 101, 127, 108.72, 122, 124.16, 122), abs=0.01
    )


def test_opening_neck_and_fade_are_independent_of_the_saved_box() -> None:
    doc = CDXMLDocument.from_file(_PATHWAY)
    enzyme, receptor = doc.get(BioShape, 36), doc.get(BioShape, 37)
    enzyme.enzyme_receptor_size = 40
    receptor.neck_width = 50
    enzyme.color, enzyme.fade_percent = 4, 600
    receptor.color, receptor.fade_percent = 6, 0
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    a, b = by_id(svg, 36)[0], by_id(svg, 37)[0]
    assert _first_curve(a)[-2:] == pytest.approx((122.44, 125.43), abs=0.01)
    assert _first_curve(b)[-2:] == pytest.approx((326.88, 134.78), abs=0.01)
    assert (a.get("stroke"), a.get("fill")) == ("#ff0000", "#ff6666")
    assert (b.get("stroke"), b.get("fill")) == ("#00ff00", "#ffffff")


def test_shape_with_only_bounds_uses_its_local_axes_and_shared_dash_style() -> None:
    result = render(
        '<bioshape id="1" BioShapeType="Receptor" BoundingBox="0 0 40 20" '
        'LineType="Dashed" FadePercent="1000" FillType="None"/>'
    )
    (path,) = by_id(result, 1)
    assert path.get("d").startswith("M 20 20 C ") and path.get("stroke-dasharray")
    assert path.get("fill") == "none"
