"""Partial previews retain live IDs. Cancelling rollback must still free their range."""

from contextlib import ExitStack
from itertools import islice

import pytest
from tests.unit.observation.transactions.test_logical_integrity import interruption

from cdxml_om.canvas import Canvas
from cdxml_om.core.ids import IdManager

INTERRUPT = ["self._next = previous", "self._used.difference_update("]


@pytest.mark.parametrize("line", INTERRUPT)
@pytest.mark.parametrize("how", ["reserve", "allocate", "batch"])
def test_returning_a_number_can_itself_be_interrupted(line, how):
    undo = ExitStack()
    ids = IdManager([2, 4], active=lambda: undo)
    if how == "batch":
        ids.commit((1, 2, 3, 5), undo)
    elif how == "allocate":
        assert ids.allocate() == 1
    else:
        ids.reserve(1)
    with pytest.raises(KeyboardInterrupt), interruption(IdManager._release, line):
        undo.close()
    assert ids._next == 1
    assert list(islice(ids.candidates(set()), 4)) == [1, 3, 5, 6]


@pytest.mark.parametrize("line", INTERRUPT)
@pytest.mark.parametrize("opened", [False, True])
def test_interrupted_rollback_preserves_an_old_drawing_and_the_next_batch(line, opened):
    board = Canvas(unit="pt")
    for _ in range(2):
        board.add_page(width=400, height=250)
    board.pages[0].text("ready", at=(15, 40))
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    first, second = board.pages
    saved = board.layout()
    original = saved.to_cdxml()
    with pytest.raises(KeyboardInterrupt), board.transaction() as tx:
        profile = second.energy_profile(width=32)
        left = profile.level(at=(30, 50))
        right = profile.level(at=(180, 93))
        profile.path(left, right)
        caption = left.text("TS", at=(0, -14))
        draft = tx.flush()
        preview = draft.to_cdxml()
        key = board.object_id(caption)
        assert key is not None
        first.text("new", at=(32, 40))
        left.translate(8, 5)
        board.to_svg(page=1)
        assert board.get(key) is caption
        assert board.object_id(caption) == key
        tx.flush()
        with interruption(IdManager._release, line):
            tx.rollback()
    assert not board.in_transaction
    assert saved.to_cdxml() == board.to_cdxml() == original
    assert draft.to_cdxml() == preview
    assert board.get(key) is None

    # Check the entire abandoned range, including invisible annotations.
    control = Canvas.from_string(original, unit="pt")
    for sheet in (board, control):
        with sheet.transaction():
            for i in range(24):
                sheet.pages[0].text(str(i), at=(20 + 5 * i, 22))
    assert board.to_cdxml() == control.to_cdxml()
