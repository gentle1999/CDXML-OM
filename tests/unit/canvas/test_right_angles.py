"""Canvas creation and native replay rotate exact right angles the same way."""

from __future__ import annotations

import math

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Point2D
from cdxml_om.canvas import Canvas, Group, Text


def rotated_text(distance, degrees, grouped, history):
    board = Canvas(unit="pt")
    page = board.add_page(width=128, height=128)
    surface = page.group(at=(0, 0)) if grouped else page
    surface.text("A", at=(distance, 0), size=12)
    if history == "preview":
        board.to_svg()
    elif history == "file":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    elif history == "document":
        board = Canvas.from_document(board.to_document(), unit="pt")
    (subject,) = board.find(Group if grouped else Text)
    subject.rotate(degrees, origin=(0, 0))
    return board


def position(board, grouped):
    page = board.to_document().pages[0]
    owner = page.groups[0] if grouped else page
    return owner.texts[0].position


@pytest.mark.parametrize("grouped", [False, True])
@pytest.mark.parametrize(
    ("degrees", "x", "y"),
    [(90, 0, 1), (-90, 0, -1), (180, -1, 0), (810, 0, 1), (-810, 0, -1), (720, 1, 0)],
)
def test_right_angle_preserves_zero_axes_across_projection(grouped, degrees, x, y):
    distance = 10_000
    for history in ("direct", "preview", "file", "document"):
        board = rotated_text(distance, degrees, grouped, history)
        (text,) = board.find(Text)
        assert text.page_position == (x * distance, y * distance)
        assert position(board, grouped) == Point2D(x * distance, y * distance)


@pytest.mark.parametrize("grouped", [False, True])
def test_right_angle_does_not_turn_a_rounding_error_into_a_visible_shift(grouped):
    # An extreme lever arm exposes the cos(pi/2) residual even at SVG precision.
    direct = rotated_text(1e16, 90, grouped, "direct")
    preview = rotated_text(1e16, 90, grouped, "preview")
    assert position(direct, grouped) == position(preview, grouped) == Point2D(0, 1e16)
    assert svg_without_cdxml_ids(direct.to_svg()) == svg_without_cdxml_ids(preview.to_svg())


@pytest.mark.parametrize("degrees", [90 - 1e-9, 90 + 1e-9, -90 + 1e-9])
def test_almost_right_angle_retains_its_nonzero_component(degrees):
    distance = 10_000
    expected = distance * math.cos(math.radians(degrees % 360))
    for history in ("direct", "preview"):
        board = rotated_text(distance, degrees, True, history)
        (text,) = board.find(Text)
        assert text.page_position[0] == pytest.approx(expected, abs=1e-12)
        assert position(board, True).x == pytest.approx(expected, abs=1e-12)
