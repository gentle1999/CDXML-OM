"""A retained preview owns the optional annotations visible at its flush."""

from __future__ import annotations

import pytest

from cdxml_om.canvas import Canvas, Stroke
from cdxml_om.canvas.pens import ArrowStyle
from cdxml_om.core.markers import Hint, Role


def _markers(drawing, key):
    host = drawing.to_document().get(key)
    return [(row.keyword, row.content, row.id) for row in host.annotations]


def _canvas(source):
    board = Canvas(unit="pt")
    frame = board.add_page(width=380, height=260).group(at=(32, 47))
    shaft = frame.arrow((22, 56), (85, 56))
    if source == "opened":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (shaft,) = board.find(Stroke)
    elif source == "ready":
        board.layout()
    return board, shaft


@pytest.mark.parametrize("source", ["new", "ready", "opened"])
@pytest.mark.parametrize("gesture", ["scale", "rotate"])
def test_reversing_a_previewed_pose_does_not_leave_the_old_multiplier_or_angle(source, gesture):
    board, shaft = _canvas(source)
    with board.transaction() as tx:
        shaft.translate(4, 3)
        tx.flush()
        if gesture == "scale":
            shaft.scale(2)
        else:
            shaft.rotate(90, origin=(5, 7))
        held = tx.flush()
        key = board.object_id(shaft)
        before = _markers(held, key)
        assert len(before) == 1
        shaft.stroke_width = 1.25
        shaft.translate(8, -2)
        if gesture == "scale":
            shaft.scale(0.5)
        else:
            shaft.rotate(-90, origin=(5, 7))
        tx.flush()
        shaft.translate(4, 3)
    assert _markers(held, key) == before
    assert _markers(board, key) == []
    restored = Canvas.from_document(board.to_document(), unit="pt").get(key)
    assert restored.local.angle == shaft.local.angle == 0
    assert restored.local.zoom == shaft.local.zoom == 1


@pytest.mark.parametrize("source", ["new", "ready", "opened"])
@pytest.mark.parametrize("tag", ["role", "sizing"])
def test_adding_and_retiring_decorations_keeps_draft_pose_order_and_snapshots(source, tag):
    board, shaft = _canvas(source)
    style = shaft.arrow_style
    if tag == "role":
        edit = ArrowStyle(head="half-left", tail="half-right", gap=1.5)
        extra = (Hint.ROLE, Role.FLEXIBLE_SHAFT)
    else:
        edit = ArrowStyle(head="full", tail="full", shape="angle", center=2, half_width=1.2)
        extra = (Hint.HEAD_SIZING, "automatic")
    turn = (Hint.TURN, "30.0", None)
    zoom = (Hint.ZOOM, "2.0", None)
    with board.transaction() as outer:
        shaft.rotate(30)
        first = outer.flush()
        key = board.object_id(shaft)
        assert _markers(first, key) == [turn]
        with board.begin_nested() as nested:
            shaft.scale(2)
            two = nested.flush()
            assert _markers(two, key) == [zoom, turn]
            shaft.arrow_style = edit
            three = nested.flush()
            rows = _markers(three, key)
            assert rows[0][:2] == extra
            assert rows[1:] == [zoom, turn]
            nested.rollback()
        assert _markers(outer.flush(), key) == [turn]
        shaft.arrow_style = edit
        outer.flush()
        shaft.arrow_style = style
    assert _markers(first, key) == _markers(board, key) == [turn]
    assert _markers(two, key) == [zoom, turn]
    assert _markers(three, key) == rows


def test_integral_corner_after_fractional_preview_does_not_save_a_placeholder():
    board = Canvas(unit="pt")
    rectangle = board.add_page(width=300, height=200).rectangle(
        at=(35, 40), size=(42, 17), radius=2
    )
    rectangle.stroke_width = 1.25
    board.layout()
    key = board.object_id(rectangle)
    assert _markers(board, key) == []
    with board.transaction() as tx:
        rectangle.translate(4, 1)
        rectangle.stroke_width = 0.6
        observed = tx.flush()
        assert _markers(observed, key)[0][0] == Hint.CORNER_ROUNDING
        rectangle.stroke_width = 1.25
    assert not _markers(board, key)
    assert _markers(observed, key)[0][0] == Hint.CORNER_ROUNDING


@pytest.mark.parametrize("angle,zoom", [("000", "1.00"), ("035.0", "1.50")])
def test_known_source_annotations_keep_their_ids_order_and_spelling(angle, zoom):
    board = Canvas.from_string(
        '<CDXML><page id="1" Width="320" Height="280">'
        '<graphic id="2" BoundingBox="80 40 22 40" GraphicType="Line">'
        f'<annotation id="3" Keyword="cdxml-om.angle" Content="{angle}"/>'
        '<annotation id="4" Keyword="vendor" Content="opaque"/>'
        f'<annotation id="5" Keyword="cdxml-om.scale" Content="{zoom}"/>'
        "</graphic></page></CDXML>",
        unit="pt",
    )
    shaft = board.get(2)
    original = _markers(board, 2)
    with board.transaction() as tx:
        shaft.rotate(30)
        shaft.scale(2)
        preview = tx.flush()
        shaft.translate(6, 4)
        shaft.stroke_width = 1.5
        shaft.rotate(-30)
        shaft.scale(0.5)
        tx.flush()
    assert _markers(board, 2) == original
    changed = _markers(preview, 2)
    assert [row[2] for row in changed] == [3, 4, 5]
    assert changed[1] == original[1]
    assert float(changed[0][1]) == float(angle) + 30
    assert float(changed[2][1]) == float(zoom) * 2


@pytest.mark.parametrize("gesture", ["translate", "rotate", "scale"])
@pytest.mark.parametrize("source", ["", "1.0000 1.50 000 1.00", "vendor"])
def test_only_surviving_geometry_keeps_inferred_axes_across_a_savepoint(gesture, source):
    row = f'<annotation id="9" Keyword="cdxml-om.local-cm" Content="{source}"/>' if source else ""
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 320 240"><group id="2"><group id="3">'
        '<graphic id="4" GraphicType="Line" BoundingBox="84 43 50 40"/>'
        '<graphic id="5" GraphicType="Line" BoundingBox="82 75 39 60"/>'
        f"{row}</group></group>"
        '<graphic id="7" GraphicType="Rectangle" BoundingBox="171 56 199 79"/></page></CDXML>',
        unit="pt",
    )
    expected = _markers(board, 3)
    outer, inner, child = board.get(2), board.get(3), board.get(4)
    driver = inner if gesture == "translate" else outer
    original = driver.position
    with board.transaction() as tx:
        board.get(7).color = "red"
        if gesture == "translate":
            driver.translate(0.2345, 5.17)
        elif gesture == "rotate":
            driver.rotate(90)
        else:
            driver.scale(2)
        observed = tx.flush()
        before = observed.to_cdxml()
        assert _markers(observed, 2)
        assert _markers(observed, 3)
        with board.begin_nested() as nested:
            child.translate(0, 15)
            nested.flush()
            if gesture == "translate":
                driver.move_to(original)
            elif gesture == "rotate":
                driver.rotate(-90)
            else:
                driver.scale(0.5)
            # A still-active edit to a descendant needs both inferred origins.
            amended = nested.flush()
            assert _markers(amended, 2)
            assert _markers(amended, 3)
            nested.rollback()
        assert tx.flush().to_cdxml() == before
        if gesture == "translate":
            driver.move_to(original)
        elif gesture == "rotate":
            driver.rotate(-90)
        else:
            driver.scale(0.5)
        final = tx.flush()
        assert not _markers(final, 2)
        assert _markers(final, 3) == expected
    assert not _markers(board, 2)
    assert _markers(board, 3) == expected
    assert observed.to_cdxml() == before
