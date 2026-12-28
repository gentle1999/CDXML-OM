"""Sparse inverses must work on both sides of the mutation they guard."""

from __future__ import annotations

import inspect
import sys
from contextlib import contextmanager

import pytest

from cdxml_om.canvas import Canvas, EnergyProfile, Text
from cdxml_om.canvas.changes import Journal
from cdxml_om.canvas.drawing import Level


def book(opened):
    board = Canvas(unit="pt")
    p = board.add_page(width=200, height=150)
    p.text("caption", at=(12, 32))
    p.text("free", at=(45, 85))
    p.energy_profile(width=18).level(at=(50, 66))
    return Canvas.from_string(board.to_cdxml(), unit="pt") if opened else board


@contextmanager
def interruption(function, statement):
    function = inspect.unwrap(function)
    code = function.__code__
    source, start = inspect.getsourcelines(function)
    (line,) = (start + i for i, text in enumerate(source) if text.strip().startswith(statement))
    previous = sys.gettrace()

    def interrupt(frame, event, arg):
        if frame.f_code is not code:
            return None
        if event == "line" and frame.f_lineno == line:
            raise KeyboardInterrupt(statement)
        return interrupt

    try:
        sys.settrace(interrupt)
        yield
    finally:
        sys.settrace(previous)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("flushed", [False, True])
@pytest.mark.parametrize(
    ("function", "statement"),
    [(Journal.remove_at, "items.pop("), (Level.attach, "self.units.__cdxml_changes__.withdraw(")],
)
def test_cancellation_on_either_side_of_move_keeps_membership_and_order(
    opened, flushed, function, statement
):
    board = book(opened)
    old = board.layout()
    before = old.to_cdxml(), board.rebuild().to_cdxml()
    page = board.pages[0]
    members = page.children
    texts = board.find(Text)
    level = board.find(EnergyProfile)[0].levels[0]
    with pytest.raises(KeyboardInterrupt), board.transaction() as tx:
        if flushed:
            level.translate(3, 4)
            preview = tx.flush()
            staged = preview.to_cdxml()
        with interruption(function, statement):
            level.attach(texts[0])
    assert page.children == members
    assert board.find(Text) == texts
    assert texts[0].parent is page and level.children == ()
    assert (board.to_cdxml(), board.rebuild().to_cdxml()) == before
    if flushed:
        assert preview.to_cdxml() == staged


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("previews", [0, 1, 3])
def test_discarded_arrow_cannot_consume_another_commands_drawing_order(opened, previews):
    def scenario(use_discarded):
        board = book(opened)
        p = board.pages[0]
        with board.transaction() as tx:
            stale = p.equilibrium_arrow(at=(60, 60), length=27)
            for _ in range(previews):
                stale.label("provisional")
                tx.flush()
            tx.rollback()
        if use_discarded:
            with pytest.raises(RuntimeError, match="rolled-back"):
                stale.label("too late")
        with board.transaction():
            text = p.text("accepted", at=(12, 90))
        return text.layer, board.to_cdxml(), board.to_svg()

    assert scenario(True) == scenario(False)
