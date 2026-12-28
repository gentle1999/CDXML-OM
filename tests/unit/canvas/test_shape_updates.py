"""Authored and retained shapes must agree on active native controls."""

from __future__ import annotations

import pytest

from cdxml_om import LineType, RectangleStyle
from cdxml_om.canvas import Canvas, Rectangle


def imported(element: str, defaults: str = "") -> Canvas:
    return Canvas.from_string(
        f'<CDXML {defaults}><page BoundingBox="0 0 360 240">{element}</page></CDXML>',
        unit="pt",
    )


@pytest.mark.parametrize("grouped", [True, False])
@pytest.mark.parametrize("before_layout", [True, False])
def test_half_turn_keeps_the_authored_corner_and_the_next_resize(grouped, before_layout):
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=500, height=500).group(at=(100, 100))
    box = group.rectangle(at=(23, 42), size=(45, 33), radius=3, dashed=True)
    if not before_layout:
        canvas.layout()
    (group if grouped else box).rotate(180)
    other = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    (reloaded,) = other.find(Rectangle)
    assert reloaded.position == pytest.approx(box.position, abs=1e-8)
    assert reloaded.page_position == pytest.approx(box.page_position, abs=1e-8)
    reloaded.size = box.size = (65, 48)
    assert canvas.to_svg() == other.to_svg()


@pytest.mark.parametrize("style", ["Plain", "RoundEdge", "RoundEdge Dashed", "Filled"])
def test_edit_the_actual_dash_selector_without_replacing_a_manual_radius(style):
    canvas = imported(
        f'<graphic id="5" GraphicType="Rectangle" BoundingBox="20 50 70 90" '
        f'LineType="Dashed" RectangleType="{style}" CornerRadius="5220"/>'
    )
    box = canvas.get(5)
    assert box.dashed
    for dashed in (False, True, False):
        box.dashed = dashed
        native = canvas.to_document()
        assert native.get(5).corner_radius == 5220
        if style == "Filled":
            assert native.get(5).rectangle_type == RectangleStyle.FILLED
        saved = Canvas.from_document(native, unit="pt")
        assert saved.get(5).dashed is dashed
        assert saved.get(5).radius == pytest.approx(box.radius)
        assert saved.to_svg() == canvas.to_svg()


@pytest.mark.parametrize(
    "shape,root,width",
    [('BoldWidth="2.4"', "", 2.4), ("", 'BoldWidth="1.6"', 1.6), ("", "", 2.0)],
)
@pytest.mark.parametrize("kind", ["Line", "Rectangle", "Arrow", "Equilibrium"])
def test_scale_the_active_bold_pen_and_keep_the_authored_line_width(shape, root, width, kind):
    if kind in ("Line", "Rectangle"):
        figure = f'<graphic GraphicType="{kind}" BoundingBox="20 50 70 90" '
    else:
        figure = '<arrow Head3D="70 90 0" Tail3D="20 50 0" '
        if kind == "Equilibrium":
            figure += 'ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft" '
    canvas = imported(figure + f'id="5" LineType="Bold" LineWidth="0.8" {shape}/>', root)
    obj = canvas.get(5)
    obj.scale(1.5)
    if kind == "Rectangle":
        obj.radius = 3
    native = canvas.to_document().get(5)
    assert native.line_type == LineType.BOLD
    assert native.line_width == 0.8
    assert native.bold_width == pytest.approx(width * 1.5)
    reloaded = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    if kind == "Rectangle":
        assert reloaded.get(5).radius == pytest.approx(3, abs=width / 200)
    assert reloaded.to_svg() == canvas.to_svg()


@pytest.mark.parametrize("edit", ["rectangle", "sweep", "endpoint"])
def test_resize_shapes_preserves_custom_axis_depths(edit):
    shape = (
        '<graphic GraphicType="Rectangle" BoundingBox="20 50 70 90" '
        if edit == "rectangle"
        else '<arrow Head3D="70 70 1" Tail3D="45 90 9" AngularSize="90" '
    )
    canvas = imported(
        shape + 'id="5" Center3D="45 70 8" MajorAxisEnd3D="70 70 4" MinorAxisEnd3D="45 90 5"/>'
    )
    obj = canvas.get(5)
    if edit == "rectangle":
        obj.size = (60, 47)
    elif edit == "sweep":
        obj.sweep = 45
    else:
        obj.end = (93, 66)
    updated = canvas.to_document().get(5)
    assert (updated.center_3d.z, updated.major_axis_end_3d.z, updated.minor_axis_end_3d.z) == (
        8,
        4,
        5,
    )
    if edit != "rectangle":
        assert (updated.head_3d.z, updated.tail_3d.z) == (1, 9)
    assert Canvas.from_string(canvas.to_cdxml()).to_svg() == canvas.to_svg()


@pytest.mark.parametrize("angle", [0, 180])
@pytest.mark.parametrize("grouped", [False, True])
def test_rounding_the_saved_frame_does_not_replace_exact_rectangle_axes(angle, grouped):
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=500, height=500).group(at=(100, 100))
    box = group.rectangle(at=(23, 42), size=(45, 33), radius=3)
    canvas.layout()
    target = group if grouped else box
    target.scale(0.625, origin=(4, 3))
    target.rotate(angle)
    other = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    (reloaded,) = other.find(Rectangle)
    assert reloaded.position == pytest.approx(box.position, abs=1e-8)
    assert reloaded.page_position == pytest.approx(box.page_position, abs=1e-8)
    assert reloaded.size == pytest.approx(box.size, abs=1e-8)
    box.size = reloaded.size = (20, 19)
    assert canvas.to_svg() == other.to_svg()


@pytest.mark.parametrize("rotation", [0, 90, 150])
@pytest.mark.parametrize("sweep", [90, -45, 225])
def test_editing_an_elliptical_arc_preserves_orientation_and_axes_ratio(rotation, sweep):
    from math import cos, radians, sin

    canvas = imported(
        '<arrow id="5" Tail3D="70 52 7" Head3D="79 70 8" AngularSize="-90" '
        'Center3D="70 70 1" MajorAxisEnd3D="79 70 2" MinorAxisEnd3D="70 88 3"/>'
    )
    stroke = canvas.get(5)
    stroke.rotate(rotation, origin=(70, 70))
    stroke.end = (118, 92)
    stroke.sweep = sweep
    native = canvas.to_document().get(5)
    center = native.center_3d
    major, minor = native.major_axis_end_3d, native.minor_axis_end_3d
    ux, uy = cos(radians(rotation)), sin(radians(rotation))
    rx = (major.x - center.x) * ux + (major.y - center.y) * uy
    assert rx > 0
    assert (major.x - center.x, major.y - center.y) == pytest.approx((ux * rx, uy * rx), abs=1e-7)
    assert (minor.x - center.x, minor.y - center.y) == pytest.approx(
        (-2 * uy * rx, 2 * ux * rx), abs=1e-7
    )
    dx, dy = native.tail_3d.x - center.x, native.tail_3d.y - center.y
    a, b = (dx * ux + dy * uy) / rx, (dy * ux - dx * uy) / (2 * rx)
    assert a * a + b * b == pytest.approx(1)
    ca, sa = cos(radians(sweep)), sin(radians(sweep))
    x, y = rx * (a * ca - b * sa), 2 * rx * (b * ca + a * sa)
    assert (center.x + x * ux - y * uy, center.y + x * uy + y * ux) == pytest.approx(stroke.end)
    other = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    assert canvas.to_svg() == other.to_svg()


@pytest.mark.parametrize(
    "saved,resized",
    [
        ("70 90 20 50", (100, 96, 20, 50)),
        ("20 90 70 50", (20, 96, 100, 50)),
        ("70 50 20 90", (100, 50, 20, 96)),
    ],
)
@pytest.mark.parametrize("with_axes", [False, True])
def test_resize_keeps_directed_rectangle_handles(saved, resized, with_axes):
    axes = (
        'Center3D="45 70 0" MajorAxisEnd3D="70 70 0" MinorAxisEnd3D="45 90 0"' if with_axes else ""
    )
    canvas = imported(f'<graphic id="5" GraphicType="Rectangle" BoundingBox="{saved}" {axes}/>')
    box = canvas.get(5)
    box.size = (80, 46)
    frame = canvas.to_document().get(5).bounding_box
    assert (frame.left, frame.top, frame.right, frame.bottom) == resized
    reopened = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    assert reopened.get(5).size == pytest.approx(box.size)
    assert reopened.to_svg() == canvas.to_svg()


def test_adjusting_the_radius_does_not_move_dashes_to_a_second_selector():
    canvas = imported(
        '<graphic id="5" GraphicType="Rectangle" BoundingBox="70 90 20 50" '
        'LineType="Dashed" RectangleType="RoundEdge"/>'
    )
    box = canvas.get(5)
    box.radius = 5
    native = canvas.to_document().get(5)
    assert native.line_type == LineType.DASHED
    assert native.rectangle_type == RectangleStyle.ROUND_EDGE
    lowered = Canvas.from_string(canvas.to_cdxml(), unit="pt").get(5)
    assert lowered.dashed
    assert lowered.radius == pytest.approx(5, abs=0.003)


@pytest.mark.parametrize("mode", ["move", "length", "add", "scale", "outer", "both"])
def test_equilibrium_edits_preserve_per_run_caption_sizes(mode):
    canvas = imported(
        '<group id="2"><group id="3">'
        '<arrow id="5" Tail3D="40 50 0" Head3D="140 50 0" '
        'ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft"/>'
        '<t id="6" p="90 41" Justification="Center" CaptionSize="12">'
        '<s>step</s><s size="6" face="64">1</s>'
        '<annotation Keyword="cdxml-om.side" Content="above"/></t>'
        "</group></group>"
    )
    obj = canvas.get(5)
    if mode == "move":
        obj.translate(2, 4)
    elif mode == "length":
        obj.length = 88
    elif mode == "add":
        obj.label("next", side="above", gap=3)
    local = 0.5 if mode in ("scale", "both") else 1.0
    outer = 1.5 if mode in ("outer", "both") else 1.0
    if outer != 1:
        obj.parent.scale(outer)
    if local != 1:
        obj.scale(local)
    text = canvas.to_document().get(6)
    factor = outer * local
    assert text.runs[0].size == (12 * factor if factor != 1 else None)
    assert text.runs[1].size == 6 * factor
    assert text.runs[1].face == 64
    reopened = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    assert reopened.to_svg() == canvas.to_svg()
    assert len(reopened.get(5).labels) == (2 if mode == "add" else 1)


@pytest.mark.parametrize("modern", [True, False])
@pytest.mark.parametrize("local", [True, False])
def test_bold_equilibrium_scales_the_head_and_spacing_as_well_as_the_shaft(modern, local):
    shape = (
        '<arrow Head3D="140 50 0" Tail3D="40 50 0" ArrowheadHead="HalfLeft" '
        'ArrowheadTail="HalfLeft" ArrowShaftSpacing="300" '
        if modern
        else '<graphic GraphicType="Line" BoundingBox="140 50 40 50" ArrowType="Equilibrium" '
    )
    ordinary = 'LineWidth="0.8"' if local else ""
    canvas = imported(shape + f'id="5" LineType="Bold" BoldWidth="1.6" {ordinary}/>')
    before = canvas.to_document().get(5).geometry.bounds
    canvas.get(5).scale(1.5, origin=(0, 0))
    native = canvas.to_document().get(5)
    assert native.bold_width == pytest.approx(2.4)
    assert native.line_width == pytest.approx(1.2 if local else 0.9)
    after = native.geometry.bounds
    assert (after.left, after.top, after.right, after.bottom) == pytest.approx(
        (before.left * 1.5, before.top * 1.5, before.right * 1.5, before.bottom * 1.5)
    )
    assert Canvas.from_string(canvas.to_cdxml()).to_svg() == canvas.to_svg()
