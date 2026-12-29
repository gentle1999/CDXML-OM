"""Frame selection through the public renderer, independently of the PNG matcher."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import NS, by_id

from cdxml_om import BoundingBox, CDXMLDocument
from cdxml_om.svg import render_page


def test_fixed_frame_accepts_padding_and_matches_both_axes_before_snapping_pens() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1.3"><page><graphic id="2" GraphicType="Rectangle" '
        'BoundingBox="10 10 50 30"/></page></CDXML>'
    )
    box = BoundingBox(-2, 3, 54, 35)
    result = render_page(doc.pages[0], frame=box, raster_size=(500, 300))
    assert result.bounds == BoundingBox(-4, 1, 56, 37)
    assert 'viewBox="-4 1 60 36"' in result.svg
    assert 'stroke-width="1.32"' in result.svg
    for pixels in (None, (501, 300), (500, 301), (501, 301)):
        svg = doc.to_svg(frame=result.bounds, padding=0, raster_size=pixels, strict=True)
        assert 'viewBox="-4 1 60 36"' in svg
        assert 'stroke-width="1.3"' in svg


@pytest.mark.parametrize(
    "box",
    [
        BoundingBox(1, 0, 1, 10),
        BoundingBox(1, 5, 10, 0),
        BoundingBox(0, 0, float("inf"), 10),
        BoundingBox(0, float("nan"), 10, 10),
    ],
)
def test_fixed_frame_rejects_invalid_dimensions_before_padding(box: BoundingBox) -> None:
    doc = CDXMLDocument.from_string("<CDXML><page/></CDXML>")
    with pytest.raises(ValueError, match="frame bounds"):
        doc.to_svg(frame=box, raster_size=(100, 100))


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("vertical", [False, True])
@pytest.mark.parametrize(
    ("line_width", "dpi", "across", "start", "stop"),
    [
        (0.6, 600, 61, 29, 34),
        (1.3, 600, 90, 40, 51),
        (0.6, 300, 32, 16, 18),
        (1.3, 300, 46, 21, 26),
    ],
)
def test_saved_arrow_shaft_matches_native_pixel_span(
    reverse: bool, vertical: bool, line_width: float, dpi: int, across: int, start: int, stop: int
) -> None:
    # Mid-shaft foreground spans [start, stop) from independent ChemDraw 25.5
    # PNG and TIFF exports. The thin horizontal box includes 0.01 pt rounding.
    a = "100.24 80.08"
    if vertical:
        b = "100.24 200"
        saved = "98.24 80.08 101.74 200" if line_width == 0.6 else "96.49 80.08 103.49 200"
        size = (across, 1034 if dpi == 600 else 517)
    else:
        b = "220 80.08"
        saved = "100.24 78.07 220 81.58" if line_width == 0.6 else "100.24 76.33 220 83.33"
        size = (1033 if dpi == 600 else 517, across)
    head, tail = (b, a) if reverse else (a, b)
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="{saved}" LineWidth="{line_width}"><page>'
        f'<arrow id="2" BoundingBox="{saved}" Head3D="{head} 0" Tail3D="{tail} 0" '
        'ArrowheadHead="Full" ArrowheadType="Solid" ArrowheadWidth="250"/></page></CDXML>'
    )
    vector = doc.to_svg()
    result = render_page(doc.pages[0], raster_size=size, strict=True)
    box = result.bounds
    scale = min(size[0] / (box.right - box.left), size[1] / (box.bottom - box.top))
    assert scale == pytest.approx(dpi / 72)
    shaft = by_id(etree.fromstring(result.svg.encode()), 2)[0]
    center = (100.24 - box.left if vertical else 80.08 - box.top) * scale
    width = float(shaft.attrib["stroke-width"]) * scale
    assert width == pytest.approx(stop - start)
    assert (round(center - width / 2), round(center + width / 2)) == (start, stop)
    assert doc.to_svg() == vector


@pytest.mark.parametrize(
    ("size", "pixel"),
    [((422, 222), 0.1), ((212, 222), 0.2), ((422, 112), 0.2)],
)
def test_rectangle_reserves_pixels_on_both_axes_after_padding(
    size: tuple[int, int], pixel: float
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1" BoundingBox="9 9 51 31"><page BoundingBox="0 0 120 80">'
        '<graphic GraphicType="Rectangle" BoundingBox="50 30 10 10"/></page></CDXML>'
    )
    page = doc.pages[0]
    box = render_page(page, padding=0.5, raster_size=size, strict=True).bounds
    assert box == BoundingBox(9 - pixel, 9 - pixel, 51 + pixel, 31 + pixel)
    assert render_page(page, padding=0).bounds == BoundingBox(9, 9, 51, 31)
    assert render_page(page, padding=0, frame="page", raster_size=size).bounds == BoundingBox(
        0, 0, 120, 80
    )
    assert render_page(page, padding=0, frame="content", raster_size=size).bounds == BoundingBox(
        9.5, 9.5, 50.5, 30.5
    )


@pytest.mark.parametrize(
    ("width", "radius", "saved", "geometry", "size"),
    [
        (0.6, 800, "109.33 89.92 210.05 147.78", "209.25 147.08 110.13 90.34", (868, 514)),
        (1.3, 600, "108.98 89.35 210.40 148.07", "209.25 147.08 110.13 90.34", (873, 520)),
        (1.3, 600, "69.88 80.48 114.52 174.48", "113.53 173.33 71.03 81.63", (402, 811)),
    ],
)
def test_enclosing_rounded_frame_can_have_smaller_saved_margins(
    width: float, radius: int, saved: str, geometry: str, size: tuple[int, int]
) -> None:
    # In these independent exports the rounded shape sets all four edges.
    # A smaller saved gap at a corner must not change the dash period.
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="{saved}" LineWidth="{width}" HashSpacing="2.49"><page>'
        f'<graphic id="3" GraphicType="Rectangle" RectangleType="RoundEdge Dashed" '
        f'BoundingBox="{geometry}" CornerRadius="{radius}"/></page></CDXML>'
    )
    result = render_page(doc.pages[0], raster_size=size, strict=True)
    shape = by_id(etree.fromstring(result.svg.encode()), 3)[0]
    box = result.bounds
    scale = 600 / 72
    assert (box.right - box.left, box.bottom - box.top) == pytest.approx(
        (size[0] / scale, size[1] / scale)
    )
    assert sum(map(float, shape.attrib["stroke-dasharray"].split())) * scale == pytest.approx(42)


def test_rounding_on_a_tight_frame_does_not_introduce_four_pixel_margins() -> None:
    # All four saved edges are 0.005 pt outside the ink. None carries the
    # half-point allowance of an enclosing rounded rectangle.
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="0.99" BoundingBox="9.50 19.50 50.50 30.50"><page>'
        '<graphic GraphicType="Rectangle" RectangleType="RoundEdge" CornerRadius="300" '
        'BoundingBox="50 30 10 20"/></page></CDXML>'
    )
    assert doc.to_svg(raster_size=(450, 150), strict=True) == doc.to_svg(strict=True)


def test_ambiguous_density_preserves_the_nominal_pen_and_uses_the_meet_scale() -> None:
    # Both 600 and 601 dpi fit the rounded output dimensions of B09.
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1.3" BoundingBox="70.85 76.85 169.15 179.15"><page>'
        '<graphic id="1" GraphicType="Rectangle" BoundingBox="168 178 72 78"/></page></CDXML>'
    )
    result = render_page(doc.pages[0], raster_size=(848, 881), strict=True)
    scale = min((848 - 2) / 101.3, (881 - 2) / 105.3)
    assert result.bounds.left == pytest.approx(71.35 - 2 - 1 / scale)
    assert by_id(etree.fromstring(result.svg.encode()), 1)[0].get("stroke-width") == "1.3"


def test_full_point_margin_needs_matching_edges_and_unique_density() -> None:
    def frame(saved: str, graphic: str, pixels: tuple[int, int]) -> tuple[float, ...]:
        doc = CDXMLDocument.from_string(
            f'<CDXML LineWidth="1" BoundingBox="{saved}"><page>'
            f'<graphic GraphicType="Rectangle" BoundingBox="{graphic}"/></page></CDXML>'
        )
        svg = doc.to_svg(padding=0.5, raster_size=pixels, strict=True)
        return tuple(map(float, etree.fromstring(svg.encode()).attrib["viewBox"].split()))

    large = "8.5 8.5 211.5 131.5", "210 130 10 10"
    assert frame(*large, (2022, 1222)) == (8.9, 8.9, 202.2, 122.2)
    assert frame(*large, (150, 130)) == (8, 8, 204, 124)
    assert frame("8.5 8.5 211.5 131.25", large[1], (2022, 1222)) == (8, 8, 204, 123.75)
    assert frame("8.5 8.5 51.5 31.5", "50 30 10 10", (422, 222)) == (8, 8, 44, 24)


def _rectangle(
    size: tuple[int, int] | None, box: str = "155 143 85 97", style: str = 'RectangleType="Plain"'
) -> etree.Element:
    doc = CDXMLDocument.from_string(
        f'<CDXML LineWidth="1.3"><page><graphic id="1" GraphicType="Rectangle" '
        f'BoundingBox="{box}" {style}/></page></CDXML>'
    )
    svg = doc.to_svg(frame=BoundingBox(0, 0, 180, 144), padding=0, raster_size=size, strict=True)
    return by_id(etree.fromstring(svg.encode()), 1)


@pytest.mark.parametrize(
    ("size", "tip_x", "tip_y"), [((1500, 1200), 83.68, 95.833), ((2000, 1600), 83.921, 96.03)]
)
def test_plain_rectangle_keeps_its_sides_and_clips_the_upper_miters(
    size: tuple[int, int], tip_x: float, tip_y: float
) -> None:
    group = _rectangle(size)
    assert etree.tostring(_rectangle(size, style="")) == etree.tostring(group)
    rect, caps = group
    assert rect.tag == NS + "rect" and rect.get("stroke-linejoin") == "round"
    assert [rect.get(k) for k in ("x", "y", "width", "height")] == ["85", "97", "70", "46"]
    assert caps.tag == NS + "path" and caps.get("fill") == rect.get("stroke")
    vertices = [float(x) for x in caps.attrib["d"].split() if x not in {"M", "L", "Z"}]
    assert min(vertices[::2]) == pytest.approx(tip_x, abs=0.001)
    assert min(vertices[1::2]) == pytest.approx(tip_y, abs=0.001)


@pytest.mark.parametrize("size", [None, (1250, 1000), (1500, 1201)])
def test_vector_and_unmeasured_grids_keep_native_svg_joins(size: tuple[int, int] | None) -> None:
    (rect,) = _rectangle(size)
    assert rect.tag == NS + "rect" and rect.get("stroke-linejoin") is None


@pytest.mark.parametrize(
    ("span", "clipped"),
    [
        ("30.71", False),
        ("30.73", True),
        ("36", False),
        ("36.01", True),
        ("122.75", True),
        ("122.77", False),
    ],
)
def test_plain_miter_depends_on_pixel_span_and_subpixel_phase(span: str, clipped: bool) -> None:
    group = _rectangle((1500, 1200), f"{float(span) + 36} 72 36 36")
    assert (group.find(NS + "path") is not None) == clipped


def test_direct_corners_preserve_an_odd_hundredth_across_a_rounded_center() -> None:
    (rect,) = _rectangle(
        None,
        "120.01 72.01 84 36.01",
        'Center3D="102 54.01 0" MajorAxisEnd3D="120.01 54.01 0" MinorAxisEnd3D="102 72.01 0"',
    )
    assert rect.get("x") == "84" and rect.get("width") == "36.01"


def test_raster_rectangle_projects_the_face_and_shadow_from_the_same_handles() -> None:
    style = (
        'Center3D="102 54.01 0" MajorAxisEnd3D="120.01 54.01 0" MinorAxisEnd3D="102 72.01 0" '
        'RectangleType="RoundEdge Shadow" ShadowSize="400"'
    )
    box = "120.01 72.01 84 36.01"
    shadow, front = _rectangle((750, 600), box, style)
    assert [front.get(attr) for attr in ("x", "y", "width", "height")] == [
        "83.99",
        "36.01",
        "36.02",
        "36",
    ]
    assert shadow.get("x") == "89.19" and shadow.get("width") == front.get("width")
    assert _rectangle(None, box, style)[-1].get("x") == "84"
    assert _rectangle((751, 600), box, style)[-1].get("x") == "84"


@pytest.mark.parametrize(
    ("saved", "extra", "size"),
    [
        ("7.97 20 11.5 100", "", (60, 840)),  # Custom margin.
        ("8 20 11.5 100", '<graphic GraphicType="Line" BoundingBox="8.3 30 8.3 40"/>', (60, 840)),
        ("8 20 11.5 100", "", (1, 1)),  # No space for the margin.
        ("8 20 11.5 100", "", (80, 40)),  # Reduced thumbnail, no matching native grid.
    ],
)
def test_unconfirmed_or_obstructed_frame_edge_keeps_the_saved_bounds(
    saved: str, extra: str, size: tuple[int, int]
) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="{saved}" LineWidth="0.6"><page>'
        '<arrow BoundingBox="8 20 11.5 100" Head3D="10 20 0" Tail3D="10 100 0" '
        'ArrowheadHead="Full" ArrowheadType="Solid" ArrowheadWidth="250"/>'
        f"{extra}</page></CDXML>"
    )
    assert doc.to_svg(raster_size=size, strict=True) == doc.to_svg(strict=True)
