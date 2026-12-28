"""Contracts between local controls, component rules and the typed OM projection."""

from __future__ import annotations

from dataclasses import replace
from itertools import product
from math import atan2, degrees, hypot

import pytest
from tests.paths import FIXTURES

from cdxml_om import Graphic, LineType, RectangleStyle
from cdxml_om.canvas import Canvas, Rectangle, Stroke, Text
from cdxml_om.canvas.adapters.context import Projection
from cdxml_om.canvas.adapters.program import Update, derive
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.solve import Delta
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION, RUN_SIZE


def imported(body, defaults=""):
    return Canvas.from_string(
        f'<CDXML {defaults}><page BoundingBox="0 0 400 290">{body}</page></CDXML>', unit="pt"
    )


def test_declarations_describe_actual_field_and_shared_part_targets():
    from cdxml_om.canvas import Level

    box = definitions[Rectangle].update
    assert Control.SIZE in box.frame_inputs
    assert Control.COLOR not in box.frame_inputs
    assert any(BOX.property_id in rule.outputs.values() for rule in box.rules)
    for kind, key, slot in ((Level, Control.LENGTH, POSITION), (Text, Control.SIZE, RUN_SIZE)):
        parts = [r.part for r in definitions[kind].update.rules if key in r.inputs and r.part]
        assert parts == [slot]


@pytest.mark.parametrize("operation", ["initial", "update"])
@pytest.mark.parametrize("fault", ["undeclared", "conflicting"])
def test_reject_inconsistent_typed_targets_before_touching_the_projection(operation, fault):
    board = Canvas(unit="pt")
    box = board.add_page(width=100, height=120).rectangle(at=(1, 2), size=(40, 30))
    doc = board.to_document()
    ctx = Projection(doc)
    ctx.bind(box, doc.pages[0].graphics[0])
    source = doc.to_string()

    def rule(name, value):
        return derive(
            lambda item, ctx, delta: {name: value}, Control.SIZE, writes=(Graphic.line_width,)
        )

    first = rule("line_width", 1.2)
    if fault == "undeclared":
        second, error = rule("bold_width", 2), TypeError
    else:
        second, error = rule("line_width", 1.5), ValueError
    update = Update.compile({Control.SIZE}, (first, second), ())
    with pytest.raises(error, match=fault):
        if operation == "initial":
            update.initial(box, ctx)
        else:
            update(box, ctx, Delta(Change({Control.SIZE: (0, 0)})))
    assert doc.to_string() == source


@pytest.mark.parametrize("round_edge,fill,dash", tuple(product((False, True), repeat=3)))
def test_each_rectangle_feature_survives_the_others_and_an_import(round_edge, fill, dash):
    selector = RectangleStyle.compose(rounded=round_edge, filled=fill, dashed=dash)
    assert (selector.rounded, selector.filled, selector.dashed) == (round_edge, fill, dash)
    board = Canvas(unit="pt")
    item = board.add_page(width=240, height=160).rectangle(
        at=(11, 16), size=(48, 33), radius=3 if round_edge else 0, filled=fill, dashed=dash
    )
    item.stroke_width = 1.2
    for _ in range(2):
        reopened = Canvas.from_string(board.to_cdxml(), unit="pt")
        (box,) = reopened.find(Rectangle)
        assert box.radius == pytest.approx(item.radius)
        assert (box.filled, box.dashed) == (item.filled, item.dashed)
        assert box.stroke_width == pytest.approx(item.stroke_width)
        assert reopened.to_svg() == board.to_svg()
        box.filled = not box.filled
        board, item = reopened, box


def test_r01_keeps_its_original_fill_across_radius_and_pen_edits():
    source = FIXTURES / "chemdraw/experiments/03/controls/saved/R01.cdxml"
    board = Canvas.from_file(source, unit="pt")
    rect = board.get(2)
    assert rect.filled
    original = board.to_document().get(2)
    rect.radius = 5
    rect.stroke_width = 2.5
    saved = Canvas.from_string(board.to_cdxml(), unit="pt")
    assert saved.get(2).filled
    assert saved.get(2).radius == pytest.approx(5)
    assert saved.to_document().get(2).corner_radius == 200
    saved.get(2).radius = 0
    saved.get(2).stroke_width = rect.stroke_width
    final = saved.to_document().get(2)
    assert final.rectangle_type is RectangleStyle.FILLED
    assert final.color == original.color
    assert final.corner_radius is None


def test_a_numeric_rectangle_selector_is_opaque_and_an_invalid_combination_can_be_retried():
    board = imported(
        '<graphic id="2" GraphicType="Rectangle" BoundingBox="15 20 100 70" '
        'RectangleType="8" Vendor="keep"/>'
    )
    before = board.layout()
    rect = board.get(2)
    rect.radius = 3
    rect.stroke_width = 1.5
    with pytest.raises(ValueError, match="numeric"):
        board.to_svg()
    assert 'RectangleType="8"' in before.to_cdxml()
    rect.radius = 0
    rect.dashed = True
    result = board.to_document().get(2)
    assert result.rectangle_type == 8
    assert result.line_type is LineType.DASHED
    assert result.line_width == 1.5
    assert 'Vendor="keep"' in board.to_cdxml()


@pytest.mark.parametrize("mode", ["first", "different", "text", "combined"])
def test_imported_mixed_sizes_are_preserved_until_an_explicit_assignment(mode):
    board = imported(
        '<t id="3" p="30 60" CaptionSize="12"><s>A</s><s face="64" size="8" Vendor="x">2</s>'
        '<s size="18" Vendor="y">O</s><s size="33" Empty="keep"/></t>'
    )
    label = board.get(3)
    assert label.size == pytest.approx(12)
    if mode in ("text", "combined"):
        label.value = "N2O"
    if mode == "first":
        label.size = label.size
    if mode == "different":
        label.size = 20
    if mode == "combined":
        label.lettering = replace(label.lettering, size_cm=label.units.length(17), bold=True)
    expected = {
        "first": [12] * 3,
        "different": [20] * 3,
        "text": [None, 8, 18],
        "combined": [17] * 3,
    }
    doc = board.to_document()
    assert [row.size for row in doc.get(3).runs] == [*expected[mode], 33]
    assert all(
        fragment in doc.to_string() for fragment in ('Vendor="x"', 'Vendor="y"', 'Empty="keep"')
    )
    saved = Canvas.from_document(doc, unit="pt")
    assert saved.get(3).size == pytest.approx(expected[mode][0] or 12)
    assert saved.to_svg() == board.to_svg()


def test_an_imported_ellipse_uses_its_local_axes_after_turns_and_endpoint_edits():
    source = (
        '<arrow id="4" Tail3D="60 20 3" Head3D="40 30 5" AngularSize="-90" '
        'Center3D="40 20 7" MajorAxisEnd3D="60 20 11" MinorAxisEnd3D="40 30 13"/>'
    )
    board = imported(source)
    stroke = board.get(4)
    assert isinstance(stroke, Stroke)
    assert stroke.ellipse.major == pytest.approx((1, 0))
    assert stroke.ellipse.minor == pytest.approx((0, 0.5))
    stroke.rotate(28)
    stroke.scale(1.7)
    stroke.end = (100, 60)
    stroke.sweep = 58
    doc = board.to_document()
    a = doc.get(4)
    c, m, n = a.center_3d, a.major_axis_end_3d, a.minor_axis_end_3d
    assert (c.z, m.z, n.z, a.head_3d.z, a.tail_3d.z) == (7, 11, 13, 5, 3)
    assert degrees(atan2(m.y - c.y, m.x - c.x)) == pytest.approx(28)
    assert hypot(n.y - c.y, n.x - c.x) == pytest.approx(hypot(m.y - c.y, m.x - c.x) / 2)
    recovered = Canvas.from_string(doc.to_string(), unit="pt")
    assert recovered.get(4).ellipse.minor == pytest.approx((0, 0.5))
    for b in (board, recovered):
        b.get(4).sweep = -37
    assert recovered.to_svg() == board.to_svg()


def test_going_through_a_straight_shaft_discards_the_previous_ellipse():
    original = (
        '<arrow id="4" Tail3D="60 20 0" Head3D="40 30 0" ArrowheadHead="Full" '
        'AngularSize="-90" Center3D="40 20 0" MajorAxisEnd3D="60 20 0" MinorAxisEnd3D="40 30 0"/>'
    )
    board = imported(original)
    board.get(4).sweep = 0
    twin = imported(original)
    twin.get(4).sweep = 0
    twin = Canvas.from_string(twin.to_cdxml(), unit="pt")
    for b in (board, twin):
        b.get(4).sweep = 90
        assert b.get(4).ellipse is None
    assert board.to_svg() == twin.to_svg()
