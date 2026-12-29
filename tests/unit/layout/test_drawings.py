"""Typed graphic edits, native control handles and automatic frames."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from tests.unit.svg.support import SAVED

from cdxml_om import Arrow, BoundingBox, CDXMLDocument, Curve, Graphic, OvalStyle, Point3D
from cdxml_om.svg import render_page


def _drawing(item: str, box: str = "0 0 20 10") -> CDXMLDocument:
    return CDXMLDocument.from_string(
        f'<CDXML BoundingBox="{box}"><page BoundingBox="-10 -10 500 500">'
        f'<group BoundingBox="{box}">{item}</group></page></CDXML>'
    )


def _ink(doc: CDXMLDocument) -> BoundingBox:
    return render_page(doc.pages[0], strict=True, frame="content", padding=0).bounds


def _assert_edges(doc: CDXMLDocument, expected: BoundingBox) -> None:
    assert doc.pages[0].bounding_box == BoundingBox(-10, -10, 500, 500)
    assert doc.pages[0].groups[0].bounding_box == doc.root.bounding_box == expected
    assert astuple(_ink(doc)) == pytest.approx(astuple(expected), abs=0.0051)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)


@pytest.mark.parametrize("kind", ["Rectangle", "Oval"])
def test_axes_preserve_both_directed_corner_orders(kind):
    doc = _drawing(
        f'<graphic GraphicType="{kind}" BoundingBox="20 10 0 0" '
        'Center3D="10 5 0" MajorAxisEnd3D="20 5 0" MinorAxisEnd3D="10 10 0"/>',
        "-0.3 -0.3 20.3 10.3",
    )
    shape = doc.find(Graphic)[0]
    shape.major_axis_end_3d = (50, 5, 0)
    assert shape.bounding_box == BoundingBox(50, 10, -30, 0)
    _assert_edges(doc, BoundingBox(-30.3, -0.3, 50.3, 10.3))
    shape.minor_axis_end_3d = (10, 35, 0)
    assert shape.bounding_box == BoundingBox(50, 35, -30, -25)
    _assert_edges(doc, BoundingBox(-30.3, -25.3, 50.3, 35.3))


@pytest.mark.parametrize(
    "spec,handles,initial,expected",
    [
        (
            'GraphicType="Line" ArrowType="FullHead"',
            "20 0 0 0",
            "-0.3 -1.8 20.3 1.8",
            (-22, -12, 22, 12),
        ),
        (
            'GraphicType="Symbol" SymbolType="DoubleDagger"',
            "8 5 8 15",
            "5.4 0.4 10.6 9.6",
            (2, -3, 14, 13),
        ),
        (
            'GraphicType="Bracket" BracketType="Square"',
            "10 0 10 20",
            "8.23 -0.3 10.3 20.3",
            (6.53, -2, 12, 22),
        ),
    ],
)
def test_pen_changes_only_the_ink_not_the_legacy_input_handles(spec, handles, initial, expected):
    doc = _drawing(f'<graphic {spec} BoundingBox="{handles}"/>', initial)
    graphic = doc.find(Graphic)[0]
    doc.root.line_width = 4.0
    assert graphic.raw_attributes["BoundingBox"] == handles
    _assert_edges(doc, BoundingBox(*expected))


def test_3d_bezier_and_inherited_width_reflow_only_measured_extrema():
    doc = _drawing(
        '<curve CurvePoints3D="-5 0 0 0 0 0 0 20 0 20 20 0 20 0 0 25 0 0" '
        'BoundingBox="-0.3 -0.3 20.3 15.3"/>',
        "-0.3 -0.3 20.3 15.3",
    )
    curve = doc.find(Curve)[0]
    curve.curve_points_3d = tuple(Point3D(p.x, -2 * p.y, 7) for p in curve.curve_points_3d)
    assert curve.bounding_box == BoundingBox(-0.3, -30.3, 20.3, 0.3)
    _assert_edges(doc, curve.bounding_box)
    doc.root.line_width = 2
    _assert_edges(doc, BoundingBox(-1, -31, 21, 1))
    curve.line_width = 1
    doc.root.line_width = 4
    _assert_edges(doc, BoundingBox(-0.5, -30.5, 20.5, 0.5))


def test_unboxed_arrow_and_a_hidden_fallback_do_not_duplicate_the_drawing():
    doc = _drawing(
        '<graphic id="12" GraphicType="Line" BoundingBox="100 80 0 0" SupersededBy="13"/>'
        '<arrow id="13" Head3D="20 0 0" Tail3D="0 0 0"/>',
        "-0.3 -0.3 20.3 0.3",
    )
    arrow = doc.get(Arrow, 13)
    arrow.tail_3d = (-25, -10, 0)
    assert arrow.bounding_box is None
    _assert_edges(doc, BoundingBox(-25.3, -10.3, 20.3, 0.3))
    arrow.visible = False
    _assert_edges(doc, BoundingBox(-0.3, -0.3, 100.3, 80.3))
    arrow.visible = True
    _assert_edges(doc, BoundingBox(-25.3, -10.3, 20.3, 0.3))


def test_b08_radius_handles_are_not_the_oval_frame():
    doc = CDXMLDocument.from_file(SAVED / "B08.cdxml")
    shape = doc.get(Graphic, 14648)
    assert shape.bounding_box == BoundingBox(1240, 120, 1200, 120)
    shape.major_axis_end_3d = (1500, 120, 0)
    assert shape.bounding_box == BoundingBox(1500, 120, 1200, 120)
    # The author left half a point outside the pen on these three edges.
    assert _ink(doc).right == 1500.65
    assert doc.root.bounding_box.right == 1501.15
    shape.minor_axis_end_3d = (1200, 320, 0)
    assert shape.bounding_box == BoundingBox(1500, 120, 1200, 120)
    assert _ink(doc).bottom == 320.65 and _ink(doc).top == -80.65
    assert doc.root.bounding_box.bottom == 321.15
    assert doc.root.bounding_box.top == -81.15
    again = CDXMLDocument.from_string(doc.to_string())
    assert again.to_svg(strict=True) == doc.to_svg(strict=True)
    assert again.get(Graphic, 14648).bounding_box == shape.bounding_box


def test_reverse_radius_order_and_pen_only_edits():
    doc = _drawing(
        '<graphic GraphicType="Oval" BoundingBox="10 5 20 5" '
        'Center3D="10 5 0" MajorAxisEnd3D="20 5 0" MinorAxisEnd3D="10 10 0"/>',
        "-0.3 -0.3 20.3 10.3",
    )
    oval = doc.find(Graphic)[0]
    oval.line_width = 2
    assert oval.raw_attributes["BoundingBox"] == "10 5 20 5"
    oval.major_axis_end_3d = (50, 5, 1)
    assert oval.bounding_box == BoundingBox(10, 5, 50, 5)
    _assert_edges(doc, BoundingBox(-31, -1, 51, 11))


def test_circle_fill_changes_painted_extents_without_moving_the_handles():
    doc = _drawing(
        '<graphic GraphicType="Oval" OvalType="Circle" BoundingBox="20 10 10 10" '
        'Center3D="10 10 0" MajorAxisEnd3D="20 10 0" MinorAxisEnd3D="10 20 0"/>',
        "-0.3 -0.3 20.3 20.3",
    )
    circle = doc.find(Graphic)[0]
    circle.oval_type = OvalStyle.CIRCLE_FILLED
    _assert_edges(doc, BoundingBox(0, 0, 20, 20))
    circle.line_width = 2
    _assert_edges(doc, BoundingBox(0, 0, 20, 20))
    circle.oval_type = OvalStyle.CIRCLE_SHADED
    _assert_edges(doc, BoundingBox(-1, -1, 21, 21))
    assert circle.bounding_box == BoundingBox(20, 10, 10, 10)


@pytest.mark.parametrize("kind", ["Oval", "Rectangle"])
def test_complete_axes_are_sufficient_without_saved_handles(kind):
    doc = _drawing(
        f'<graphic GraphicType="{kind}" Center3D="10 5 3" '
        'MajorAxisEnd3D="20 5 3" MinorAxisEnd3D="10 10 3"/>',
        "-0.3 -0.3 20.3 10.3",
    )
    shape = doc.find(Graphic)[0]
    assert _ink(doc) == BoundingBox(-0.3, -0.3, 20.3, 10.3)
    shape.major_axis_end_3d = (16, 13, 3)
    assert shape.bounding_box is None
    if kind == "Oval":
        # The stored minor handle is still (0, 5) relative to the center.
        # The affine ellipse has half-extents hypot(6, 0) and hypot(8, 5).
        assert shape.minor_axis_end_3d == Point3D(10, 10, 3)
        _assert_edges(doc, BoundingBox(3.7, -4.73, 16.3, 14.73))
        # Turning the minor handle as well makes the axes perpendicular.
        shape.minor_axis_end_3d = (6, 8, 3)
        _assert_edges(doc, BoundingBox(2.49, -3.84, 17.51, 13.84))
    else:
        _assert_edges(doc, BoundingBox(-0.3, -6.3, 20.3, 16.3))
