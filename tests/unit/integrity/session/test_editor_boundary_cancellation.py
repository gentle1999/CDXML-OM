"""Interrupt a live handoff once, then reuse the very same owner and handles."""

from __future__ import annotations

import inspect
import sys
from contextlib import nullcontext

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


def exercise(mode, phase, stop=None, *, manual=False):
    if mode == "native":
        board = CDXMLDocument.from_string('<CDXML><page><t p="3 4"><s>a</s></t></page></CDXML>')
        text = board.pages[0].texts[0]
        position = text.geometry
    else:
        board = Canvas(unit="pt")
        text = board.add_page(width=90, height=70).text("a", at=(3, 4))
        position = text
        board.layout()

    scope = (
        nullcontext() if mode == "implicit" else board.begin() if manual else board.transaction()
    )
    if phase == "publication":
        codes = {inspect.unwrap(type(board._session.publication).writing).__code__}
    else:
        methods = [f"__{phase}__", f"_{phase}"]
        codes = {
            getattr(type(scope), name).__code__ for name in methods if hasattr(type(scope), name)
        }
    seen = 0

    def interrupt(frame, event, arg):
        nonlocal seen
        if frame.f_code not in codes:
            return None
        if event == "line":
            seen += 1
            if seen == stop:
                raise KeyboardInterrupt("injected cancellation")
        return interrupt

    trace = sys.gettrace()
    caught = False
    try:
        sys.settrace(interrupt)
        with scope:
            position.translate(4, 2)
            board.flush()
            if mode != "implicit":
                position.translate(5, 1)
    except KeyboardInterrupt as exc:
        assert str(exc) == "injected cancellation"
        caught = True
    finally:
        sys.settrace(trace)
    assert caught is (stop is not None)
    assert not board.in_transaction
    if mode == "native":
        assert text.position.x in (3, 12)
        before = text.position.x
    else:
        before = text.position[0]
        assert before in ((7,) if mode == "implicit" else (3, 12))
        assert board.to_document().pages[0].texts[0].position.x == before
    with board.transaction():
        position.translate(1, 0)
    native = board if mode == "native" else board.to_document()
    assert native.pages[0].texts[0].position.x == before + 1
    return seen


@pytest.mark.parametrize(
    ("mode", "phase", "manual"),
    [
        (mode, phase, manual)
        for mode in ("native", "canvas")
        for phase in ("enter", "exit")
        for manual in (False, True)
    ]
    + [("canvas", "publication", False), ("implicit", "publication", False)],
)
def test_cancellation_at_every_reached_line_releases_the_writer(mode, phase, manual):
    visits = exercise(mode, phase, manual=manual)
    assert visits
    for step in range(1, visits + 1):
        exercise(mode, phase, step, manual=manual)


@pytest.mark.parametrize("factory", ["begin", "transaction"])
@pytest.mark.parametrize("native", [False, True])
def test_rejected_reentry_keeps_the_original_work_active(factory, native):
    board = CDXMLDocument.new() if native else Canvas()
    with getattr(board, factory)() as tx:
        with pytest.raises(RuntimeError, match="re-enter"), tx:
            pytest.fail("reentry must be rejected")
        assert tx.active
        if native:
            board.pages.create(width=100, height=60)
        else:
            board.add_page(width=100, height=60)
    assert len(board.pages) == 1
    assert not tx.active and not board.in_transaction
