"""An intermediate observation cannot change the accepted edits on either side of it."""

from contextlib import nullcontext

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, EnergyProfile, EquilibriumArrow, Level, Rectangle, Stroke, Text


def _board(imported):
    board = Canvas(unit="pt")
    page = board.add_page(width=210, height=150)
    page.line((15, 24), (64, 27))
    page.text("label", at=(20, 70))
    page.energy_profile(width=30).level(at=(20, 50))
    if imported:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    return board


def _observe(board, mode):
    if mode == "flush":
        board.flush()
    elif mode == "svg":
        board.to_svg()
    elif mode == "xml":
        board.to_cdxml()


def _paint(imported, mode, nested):
    board = _board(imported)
    (line,) = board.find(Stroke)
    key = board.object_id(line)
    with board.transaction():
        line.color = "red"
        if mode:
            draft = board.flush()
            assert "#ff0000" in draft.to_svg()
        with board.begin_nested() if nested else nullcontext():
            line.translate(1, 2)
            _observe(board, mode)
            line.color = "black"
            line.rotate(30)
    if mode:
        assert "#ff0000" in draft.to_svg()
    assert board.get(key) is line and line.color == (0, 0, 0)
    return svg_without_cdxml_ids(board.to_svg())


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("mode", ["flush", "svg", "xml"])
@pytest.mark.parametrize("nested", [False, True])
def test_color_reset_survives_pose_replacement_after_a_preview(imported, mode, nested):
    expected = _paint(imported, None, False)
    actual = _paint(imported, mode, nested)
    assert "#ff0000" not in actual
    assert actual == expected


def _append_and_attach(imported, mode, nested):
    board = _board(imported)
    (page,) = board.pages
    (label,) = board.find(Text)
    (level,) = board.find(EnergyProfile)[0].levels
    with board.transaction():
        first = page.text("first", at=(40, 70))
        _observe(board, mode)
        if mode:
            key = board.object_id(first)
            assert key is not None
        with board.begin_nested() if nested else nullcontext():
            second = page.text("second", at=(45, 100))
            level.attach(label)
    if mode:
        assert board.get(key) is first
    assert label.parent is level and label not in page.children
    assert first in page.children and second in page.children
    keys = [board.object_id(item) for item in (label, first, second)]
    assert None not in keys and len(set(keys)) == 3
    assert [board.get(key) for key in keys] == [label, first, second]
    doc = board.to_document()
    assert [doc.get(key).plain_text for key in keys] == ["label", "first", "second"]
    assert not doc.validate().errors
    return svg_without_cdxml_ids(board.to_svg())


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("mode", ["flush", "svg", "xml"])
@pytest.mark.parametrize("nested", [False, True])
def test_append_then_attach_preserves_the_new_child_at_equal_surface_length(imported, mode, nested):
    expected = _append_and_attach(imported, None, False)
    actual = _append_and_attach(imported, mode, nested)
    assert actual == expected


def _restore_field(imported, component, operation, preview):
    board = Canvas(unit="pt")
    page = board.add_page(width=310, height=220)
    page.group(at=(12, 17)).text("initial", at=(35, 40))
    page.rectangle(at=(45, 60), size=(42, 20))
    page.equilibrium_arrow(at=(160, 110), length=55).label("A")
    page.energy_profile(width=22).level(at=(65, 145))
    if imported:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    item = board.find(component)[0]
    field, value = ("value", "updated") if component is Text else ("color", "red")
    initial = getattr(item, field)
    key = board.object_id(item)
    with board.transaction():
        setattr(item, field, value)
        if preview:
            board.flush()
        with board.begin_nested():
            item.translate(1, 2)
            if preview:
                board.flush()
            setattr(item, field, initial)
            if operation == "rotate":
                item.rotate(30)
            elif operation == "scale":
                item.scale(1.25)
            else:
                item.translate(3, -2)
    assert getattr(item, field) == initial and board.get(key) is item
    return svg_without_cdxml_ids(board.to_svg())


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize(
    "component,operation",
    [
        (Rectangle, "rotate"),
        (EquilibriumArrow, "scale"),
        (Text, "rotate"),
        (Text, "scale"),
        (Level, "move"),
        (Level, "scale"),
    ],
)
def test_field_reset_keeps_its_own_baseline_when_the_same_component_moves(
    imported, component, operation
):
    expected = _restore_field(imported, component, operation, False)
    assert _restore_field(imported, component, operation, True) == expected
