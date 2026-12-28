"""A level caption starts following its new parent exactly once per displacement."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Group, Level, Text


def _profile(state):
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=400, height=270).group(at=(45, 45))
    graph = group.energy_profile(width=35, at=(5, 6))
    level = graph.level(at=(60, 70))
    caption = group.text("3.2", at=(42, 23), size=10, bold=True)
    if state == "warm":
        canvas.layout()
    if state == "open":
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
        (level,) = canvas.find(Level)
        (caption,) = canvas.find(Text)
    return canvas, level, caption


def _check(board, caption):
    drawing = board.layout()
    document = drawing.to_document()
    assert not document.validate().errors
    handle = document.get(board.object_id(caption))
    assert (handle.position.x, handle.position.y) == pytest.approx(caption.page_position)
    actual = svg_without_cdxml_ids(drawing.to_svg())
    assert actual == svg_without_cdxml_ids(board.rebuild().to_svg())
    assert actual == svg_without_cdxml_ids(Canvas.from_document(document).to_svg())
    return actual


@pytest.mark.parametrize("state", ["new", "warm", "open"])
@pytest.mark.parametrize("preview", ["flush", "svg", "xml"])
@pytest.mark.parametrize("parent", ["profile", "level"])
def test_published_attachment_follows_later_motion_inside_the_same_transaction(
    state, preview, parent
):
    board, level, caption = _profile(state)
    x, y = caption.page_position
    with board.transaction() as tx:
        level.attach(caption)
        if preview == "flush":
            tx.flush()
        if preview == "svg":
            board.to_svg()
        if preview == "xml":
            board.to_cdxml()
        mover = level.profile if parent == "profile" else level
        mover.translate(42, -24)
        assert caption.page_position == pytest.approx((x + 42, y - 24))
        held = tx.flush()
        old = held.to_cdxml()
        mover.translate(-7, 3)
    assert caption.page_position == pytest.approx((x + 35, y - 21))
    _check(board, caption)
    assert held.to_cdxml() == old
    assert Canvas.from_string(old, unit="pt").find(Text)[0].page_position == pytest.approx(
        (x + 42, y - 24)
    )


@pytest.mark.parametrize("state", ["warm", "open"])
def test_cancel_and_repeat_attachment_after_a_profile_and_label_have_both_moved(state):
    board, level, label = _profile(state)
    original = board.layout()
    raw = original.to_cdxml()
    with board.transaction() as tx:
        level.attach(label)
        tx.flush()
        level.profile.translate(15, 8)
        label.translate(4, -2)
        frozen = tx.flush()
        preview = frozen.to_svg()
        tx.rollback()
    assert isinstance(label.parent, Group)
    assert board.to_cdxml() == original.to_cdxml() == raw
    with board.transaction():
        level.attach(label)
        level.profile.translate(15, 8)
        label.translate(4, -2)
    assert _check(board, label) == svg_without_cdxml_ids(preview)
    assert frozen.to_svg() == preview


@pytest.mark.parametrize("state", ["warm", "open"])
def test_two_captions_move_independently_across_attachment_boundaries(state):
    board, level, first = _profile(state)
    (group,) = board.find(Group)
    second = group.text("free", at=(45, 30), size=11)
    board.layout()
    start = first.page_position, second.page_position
    with board.transaction() as tx:
        level.attach(first)
        tx.flush()
        level.profile.translate(12, 4)
        level.attach(second)
        tx.flush()
        level.profile.translate(7, -8)
    assert first.page_position == pytest.approx((start[0][0] + 19, start[0][1] - 4))
    assert second.page_position == pytest.approx((start[1][0] + 7, start[1][1] - 8))
    _check(board, first)
    _check(board, second)


@pytest.mark.parametrize("state", ["warm", "open"])
@pytest.mark.parametrize("feature", ["middle", "baseline", "join"])
def test_composed_and_rebuilt_coordinates_agree_at_an_svg_rounding_boundary(state, feature):
    board, level, caption = _profile(state)
    (group,) = board.find(Group)
    graph = level.profile
    with board.transaction():
        if feature == "middle":
            level.translate(2, 3)
            level.scale(1.3)
            group.scale(0.85)
            graph.scale(0.85)
        if feature == "baseline":
            level.attach(caption)
            graph.scale(0.85)
            level.scale(1.3)
            group.scale(1.3)
            graph.scale(0.75)
        if feature == "join":
            group.scale(1.25)
            group.rotate(-90, origin=(80, 50))
            graph.scale(1.25)
            level.rotate(60)
    _check(board, caption)
