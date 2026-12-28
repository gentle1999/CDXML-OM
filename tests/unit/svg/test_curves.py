"""Cubic path bounds must follow the stroke, including the closing segment."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import SAVED, by_id

from cdxml_om import BoundingBox, CDXMLDocument
from cdxml_om.svg import render_page


@pytest.mark.parametrize("name", ["B36", "C36"])
def test_two_cubics_use_the_original_chemdraw_export_grid(name: str) -> None:
    doc = CDXMLDocument.from_file(SAVED / f"{name}.cdxml")
    vector = doc.to_svg(strict=True)
    svg = etree.fromstring(doc.to_svg(strict=True, raster_size=(1405, 383)).encode())
    # At 600 dpi the PNG begins at pixel (660, 724). The two paths set
    # different outer edges. The handles at y=80 and y=140 are outside both.
    assert svg.get("viewBox") == "79.2 86.88 168.6 45.96"
    for identifier in (14629, 14630):
        (path,) = by_id(svg, identifier)
        assert float(path.get("stroke-width")) * 600 / 72 == pytest.approx(11)
        assert path.get("d") == by_id(etree.fromstring(vector.encode()), identifier)[0].get("d")
    assert 'viewBox="78.85 86.6 169.3 46.55"' in vector
    assert doc.to_svg(strict=True) == vector


@pytest.mark.parametrize(
    ("points", "closed", "box"),
    [
        # A quadratic derivative in y with roots at 1/8 and 7/8.
        ("0 0 0 0 1 7 2 -18 3 -11 3 0", "no", (-1, -13.25, 4, 2.25)),
        # A linear derivative in y and a constant x.
        ("3 90 3 0 3 8 3 8 3 0 3 90", "no", (2, -1, 4, 7)),
        # Two endpoints at y=0, but the closing segment rises to y=-9.
        ("0 -12 0 0 3 0 6 0 9 0 9 -12", "yes", (-1, -10, 10, 1)),
    ],
)
def test_cubic_content_frame_uses_only_reached_points(
    points: str, closed: str, box: tuple[float, float, float, float]
) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML LineWidth="2"><page><curve Closed="{closed}" CurvePoints="{points}"/>'
        "</page></CDXML>"
    )
    result = render_page(doc.pages[0], frame="content", padding=0, strict=True)
    assert result.bounds == BoundingBox(*box)
