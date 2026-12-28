"""Moving free text into a level keeps one relative scale through every projection."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Point2D
from cdxml_om.canvas import Canvas, Level, Span, Text


def attach_at_scale(before, after, history):
    board = Canvas(unit="pt")
    page = board.add_page(width=128, height=128)
    level = page.energy_profile(width=30).level(at=(45, 55))
    level.scale(1.1)
    level.rotate(27)
    label = page.text("A", at=(40, 45), size=9)
    label.scale(before)
    if history == "preview":
        board.to_svg()
    elif history == "file":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    elif history == "document":
        board = Canvas.from_document(board.to_document(), unit="pt")
    (level,) = board.find(Level)
    (label,) = board.find(Text)
    level.attach(label)
    label.scale(after)
    return board


@pytest.mark.parametrize("history", ["preview", "file", "document"])
@pytest.mark.parametrize(
    ("before", "after", "size"),
    [(1.1, 0.9, 8.91), (30, 1 / 30, 9), (3e12, 1 / 3e12, 9), (1e15, 1e-15, 9)],
)
def test_change_of_parent_keeps_the_scale_ratio(before, after, size, history):
    direct = attach_at_scale(before, after, "direct")
    observed = attach_at_scale(before, after, history)
    for board in (direct, observed):
        text = board.to_document().pages[0].texts[0]
        assert text.position == Point2D(40, 45)
        assert text.runs[0].size == size
    assert svg_without_cdxml_ids(observed.to_svg()) == svg_without_cdxml_ids(direct.to_svg())


@pytest.mark.parametrize("factor", [1.2345, 0.9, 1e-11, 1e-12, 1e-13, 1e-14])
def test_multirun_caption_keeps_positive_sizes_before_and_after_layout(factor):
    images = set()
    for preview in (False, True):
        board = Canvas(unit="pt")
        page = board.add_page(width=128, height=128)
        label = page.text(
            "A", Span("B", size_ratio=1.25), Span("C", size_ratio=0.75), at=(30, 40), size=9
        )
        if preview:
            board.to_svg()
        label.scale(factor)
        text = board.to_document().pages[0].texts[0]
        sizes = tuple(run.size for run in text.runs)
        assert sizes == pytest.approx(
            tuple(base * factor for base in (9, 11.25, 6.75)), abs=0, rel=1e-14
        )
        images.add(svg_without_cdxml_ids(board.to_svg()))
        label.scale(1 / factor)
        restored = board.to_document().pages[0].texts[0]
        assert tuple(run.size for run in restored.runs) == (9, 11.25, 6.75)
    assert len(images) == 1
