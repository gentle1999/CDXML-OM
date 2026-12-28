"""A positive rectangle can be thinner than either coordinate cleanup grid."""

from math import ulp

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Graphic
from cdxml_om.canvas import Canvas, Component, Rectangle


def _xml(fields):
    return (
        '<CDXML><page id="1" BoundingBox="0 0 225 175"><group id="15">'
        f'<graphic id="2" GraphicType="Rectangle" {fields}/>'
        "</group></page></CDXML>"
    )


def _reopen(document):
    canvas = Canvas.from_string(document.to_string(), unit="pt")
    (rectangle,) = canvas.find(Rectangle)
    assert min(rectangle.size) > 0
    return rectangle


@pytest.mark.parametrize("vertical", [False, True])
def test_short_nonzero_axis_defines_the_same_corner_before_and_after_a_drag(vertical):
    a, b = (5e-10, 20) if vertical else (20, 5e-10)
    xml = _xml(
        f'BoundingBox="{50 - a} {25 - b} {50 + a} {25 + b}" Center3D="50 25 1" '
        f'MajorAxisEnd3D="{50 + a} 25 2" MinorAxisEnd3D="50 {25 + b} 3"'
    )
    native = CDXMLDocument.from_string(xml)
    native.get(2).geometry.translate(3, 0)
    canvas = Canvas.from_string(xml, unit="pt")
    rectangle = canvas.get(2)
    assert rectangle.page_position == pytest.approx((50 - a, 25 - b), abs=1e-12)
    rectangle.translate(3, 0)
    for document in (native, canvas.to_document(), canvas.rebuild().to_document()):
        restored = _reopen(document)
        assert restored.page_position == pytest.approx((53 - a, 25 - b), abs=1e-12)
        assert restored.size == pytest.approx((2 * a, 2 * b), abs=1e-12)
        (mark,) = document.find(Graphic)
        assert mark.center_3d.y == 25
        assert mark.major_axis_end_3d.x == pytest.approx(53 + a, abs=1e-12)
        assert mark.minor_axis_end_3d.y == pytest.approx(25 + b, abs=1e-12)
        assert svg_without_cdxml_ids(document.to_svg()) == svg_without_cdxml_ids(native.to_svg())


def test_short_oblique_handle_keeps_its_own_direction_when_resized():
    canvas = Canvas.from_string(
        _xml('Center3D="0 0 1" MajorAxisEnd3D="20 0 2" MinorAxisEnd3D="3e-10 -4e-10 9"'),
        unit="pt",
    )
    rectangle = canvas.get(2)
    rectangle.size = (40, 20)
    for document in (canvas.to_document(), canvas.rebuild().to_document()):
        (mark,) = document.find(Graphic)
        center, minor = mark.center_3d, mark.minor_axis_end_3d
        assert (minor.x - center.x, minor.y - center.y, minor.z) == pytest.approx((6, -8, 9))
        assert _reopen(document).size == pytest.approx((40, 20))


_TINY_AXES = 'Center3D="55 1e-14 1e-14" MajorAxisEnd3D="80 1e-14 12" MinorAxisEnd3D="55 2e-14 16"'
_TINY_BOX = 'BoundingBox="30 0 80 2e-14"'


@pytest.mark.parametrize(
    "box", [_TINY_BOX, 'BoundingBox="80 2e-14 30 0"', 'BoundingBox="30 0 80 0"']
)
def test_distinct_axes_survive_a_rounded_or_reversed_frame(box):
    xml = _xml(f"{box} {_TINY_AXES}")
    native = CDXMLDocument.from_string(xml)
    old = native.to_string()
    native.to_svg()
    assert native.to_string() == old
    native.get(2).geometry.translate(3, 0)
    canvas = Canvas.from_string(xml, unit="pt")
    canvas.get(2).translate(3, 0)
    for document in (native, canvas.to_document(), canvas.rebuild().to_document()):
        assert _reopen(document).size == pytest.approx((50, 2e-14), abs=1e-25)
        (mark,) = document.find(Graphic)
        assert mark.center_3d.z == 1e-14
        assert mark.minor_axis_end_3d.z == 16
        assert mark.bounding_box.top != mark.bounding_box.bottom
        assert (mark.bounding_box.left > mark.bounding_box.right) == box.startswith(
            'BoundingBox="80'
        )


@pytest.mark.parametrize(
    "fields", [_TINY_AXES, _TINY_BOX, f"{_TINY_AXES} {_TINY_BOX}"], ids=["axes", "box", "complete"]
)
@pytest.mark.parametrize("target", [2, 15], ids=["rectangle", "group"])
@pytest.mark.parametrize("operation", ["translate", "rotate", "scale"])
def test_explicit_and_inherited_motion_keep_distinct_handles(fields, target, operation):
    xml = _xml(fields)
    native = CDXMLDocument.from_string(xml)
    canvas = Canvas.from_string(xml, unit="pt")
    origin = (55, 0)
    item = canvas.get(target)
    for handle, pivot in (
        (native.get(target).geometry, origin),
        (item, item.parent.from_page(origin)),
    ):
        if operation == "translate":
            handle.translate(3, 3)
        elif operation == "rotate":
            handle.rotate(90, origin=pivot)
        else:
            handle.scale(2, origin=pivot)
    expected = (100, 4e-14) if operation == "scale" else (50, 2e-14)
    for document in (native, canvas.to_document(), canvas.rebuild().to_document()):
        rectangle = _reopen(document)
        (mark,) = document.find(Graphic)
        if mark.bounding_box:
            assert mark.bounding_box.top != mark.bounding_box.bottom
            assert mark.bounding_box.left != mark.bounding_box.right
        # A box-only translation or scale can retain its original representation.
        if center := mark.center_3d:
            for endpoint in (mark.major_axis_end_3d, mark.minor_axis_end_3d):
                assert (center.x, center.y) != (endpoint.x, endpoint.y)
        # A half-length is the difference between two absolute positions.
        # Quarter turns put the small dimension near x=55 instead of y=0.
        magnitude = {"translate": 3, "rotate": 55, "scale": 4e-14}[operation]
        size = tuple(length * rectangle.world.zoom for length in rectangle.size)
        assert size == pytest.approx(expected, rel=1e-14, abs=2 * ulp(magnitude))


@pytest.mark.parametrize(
    "origin,height", [(0, 2e-14), (25, 2e-14), (3.1, 2 * ulp(3.1)), (49.7, 256 * ulp(49.7))]
)
def test_new_rectangle_keeps_its_small_dimension_when_exported(origin, height):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=225, height=175)
    page.rectangle(at=(30, origin), size=(50, height))
    for document in (canvas.to_document(), canvas.rebuild().to_document()):
        rectangle = _reopen(document)
        assert rectangle.size == pytest.approx((50, height), rel=1e-14, abs=ulp(origin))


@pytest.mark.parametrize(
    "fields",
    [
        'BoundingBox="30 0 80 0"',
        'Center3D="55 0 0" MajorAxisEnd3D="55 0 2" MinorAxisEnd3D="55 5 3"',
        'Center3D="55 0 0" MajorAxisEnd3D="80 0 2" MinorAxisEnd3D="55 0 3"',
    ],
)
def test_exact_zero_extent_is_not_promoted_to_a_rectangle(fields):
    xml = _xml(fields)
    canvas = Canvas.from_string(xml, unit="pt")
    assert isinstance(canvas.get(2), Component)
    assert not canvas.find(Rectangle)
    assert not Canvas.from_string(canvas.to_cdxml()).find(Rectangle)


@pytest.mark.parametrize("target", [2, 15], ids=["rectangle", "group"])
def test_round_trip_turn_still_cancels_ordinary_axis_roundoff(target):
    doc = CDXMLDocument.from_string(
        _xml('Center3D="0 20 1" MajorAxisEnd3D="30 20 1" MinorAxisEnd3D="0 5 2"')
    )
    shape = doc.get(2)
    initial = shape.center_3d, shape.major_axis_end_3d, shape.minor_axis_end_3d
    for angle in (3, -3):
        doc.get(target).geometry.rotate(angle, origin=(13, 17))
        doc.to_string()
    assert (shape.center_3d, shape.major_axis_end_3d, shape.minor_axis_end_3d) == initial


@pytest.mark.parametrize("target", [2, 15], ids=["rectangle", "group"])
@pytest.mark.parametrize("angle", [30, 60])
def test_oblique_turn_preserves_the_displacement_of_the_shorter_axis(target, angle):
    # At 30° both y coordinates would otherwise snap to 27.5. At 60°
    # the same cancellation affects x.
    xml = _xml(f"{_TINY_AXES} {_TINY_BOX}")
    native = CDXMLDocument.from_string(xml)
    native.get(target).geometry.rotate(angle, origin=(0, 0))
    canvas = Canvas.from_string(xml, unit="pt")
    item = canvas.get(target)
    item.rotate(angle, origin=item.parent.from_page((0, 0)))
    for document in (native, canvas.to_document(), canvas.rebuild().to_document()):
        rectangle = _reopen(document)
        assert rectangle.size == pytest.approx((50, 2e-14), rel=1e-14, abs=2 * ulp(55))


@pytest.mark.parametrize("target", [2, 15], ids=["rectangle", "group"])
def test_rotation_about_offset_pivot_rounds_after_translation(target):
    # Rounding the rotated vector before restoring the pivot collapses these
    # two distinct y coordinates, even without snapping to a display grid.
    center, endpoint = 18 + 1e-14, 18 + 2e-14
    xml = _xml(
        f'Center3D="40 {center} 3" MajorAxisEnd3D="65 {center} 1" MinorAxisEnd3D="40 {endpoint} 2"'
    )
    native = CDXMLDocument.from_string(xml)
    native.get(target).geometry.rotate(28, origin=(5, 10))
    rectangle = _reopen(native)
    assert rectangle.size == pytest.approx(
        (50, 2 * (endpoint - center)), rel=1e-14, abs=2 * ulp(40)
    )


@pytest.mark.parametrize(
    "item",
    [
        'graphic GraphicType="Rectangle"',
        'graphic GraphicType="Oval"',
        'arrow Head3D="10 25 0" Tail3D="25 40 0"',
    ],
    ids=["rectangle", "oval", "arrow"],
)
@pytest.mark.parametrize("turn", [False, True], ids=["translate", "rotate"])
def test_normal_decimal_axes_return_exactly_after_save_reopen_and_inverse(item, turn):
    x, y = (220, 120) if turn else (314.89, 132.27)
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 450 300">'
        f'<{item} id="2" Center3D="{x} {y} 1" MajorAxisEnd3D="{x + 12:.2f} {y} 3" '
        f'MinorAxisEnd3D="{x} {y + 25:.2f} 2"/></page></CDXML>'
    )

    def axes(drawing):
        shape = drawing.get(2)
        return shape.center_3d, shape.major_axis_end_3d, shape.minor_axis_end_3d

    def move(drawing, sign):
        page = drawing.pages[0]
        if turn:
            page.geometry.rotate(sign * 30, origin=(0, 0))
        else:
            page.geometry.translate(sign * 17, -sign * 21)

    before = axes(doc)
    move(doc, 1)
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert axes(reopened) != before
    move(reopened, -1)
    assert axes(reopened) == before


def test_short_x_axis_does_not_disable_exact_reversal_of_a_vertical_drag():
    xml = _xml(
        'Center3D="1e-14 1.01 1" MajorAxisEnd3D="2e-14 1.01 2" MinorAxisEnd3D="1e-14 2.01 3"'
    )
    native = CDXMLDocument.from_string(xml)
    original = native.get(2)
    before = original.center_3d, original.major_axis_end_3d, original.minor_axis_end_3d
    native.pages[0].geometry.translate(0, 17)
    restored = CDXMLDocument.from_string(native.to_string())
    restored.pages[0].geometry.translate(0, -17)
    result = restored.get(2)
    assert (result.center_3d, result.major_axis_end_3d, result.minor_axis_end_3d) == before
