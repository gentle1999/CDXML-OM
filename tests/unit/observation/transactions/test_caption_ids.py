"""Caption references must follow primary identities across partial projections."""

import pytest

from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("source", ["new", "ready", "imported"])
@pytest.mark.parametrize("first", ["partial", "full"])
@pytest.mark.parametrize("second", ["first", "second", "both", "full", "exit"])
@pytest.mark.parametrize("insertions", [1, 3])
def test_level_caption_follows_only_its_original_level(source, first, second, insertions):
    board = Canvas(unit="pt")
    a, b = [board.add_page(width=350, height=265) for _ in range(2)]
    if source == "ready":
        board.layout()
    if source == "imported":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        a, b = board.pages
    with board.transaction() as tx:
        graph = b.energy_profile(width=25)
        level = graph.level(at=(50, 70))
        other = graph.level(at=(180, 100))
        graph.path(level, other)
        label = level.text("A", at=(0, -9))
        if first == "partial":
            board.to_svg(page=2)
        else:
            tx.flush()
        keys = [board.object_id(item) for item in (level, label, other)]
        assert None not in keys
        for i in range(insertions):
            a.text(str(i), at=(20 + i * 25, 20))
        level.translate(10, 1)
        if second in ("first", "both"):
            board.to_svg(page=1)
        if second in ("second", "both"):
            board.to_svg(page=2)
        if second != "exit":
            tx.flush()
    assert [board.get(key) for key in keys] == [level, label, other]
    saved = board.to_document()
    assert not saved.validate().errors
    (marker,) = [row for row in saved.get(keys[1]).annotations if row.keyword == "cdxml-om.level"]
    assert int(marker.content) == keys[0]
    reopened = Canvas.from_document(saved, unit="pt")
    left, caption, right = (reopened.get(key) for key in keys)
    assert caption.parent is left
    before = caption.page_position
    right.translate(-7, 1)
    assert caption.page_position == pytest.approx(before)
    left.translate(15, 2)
    assert caption.page_position == pytest.approx((before[0] + 15, before[1] + 2))
    assert not reopened.to_document().validate().errors
