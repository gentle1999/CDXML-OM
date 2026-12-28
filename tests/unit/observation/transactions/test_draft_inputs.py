"""Logical controls stay independent of the native preview during a transaction."""

import pytest
from tests.roundtrip.test_canvas_import import _assert_logical_pages

from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("stage", ["open", "edit", "flush"])
def test_logical_pages_stay_separate_while_a_private_draft_is_live(stage):
    board = Canvas(unit="pt")
    label = board.add_page(width=150, height=100).text("x", at=(10, 12))
    baseline = board.layout()
    _assert_logical_pages(board)
    with board.transaction() as tx:
        if stage != "open":
            label.value = "y"
        if stage == "flush":
            preview = tx.flush()
            assert "y" in preview.to_svg()
            assert preview.to_cdxml() != baseline.to_cdxml()
        _assert_logical_pages(board)
    _assert_logical_pages(board)
