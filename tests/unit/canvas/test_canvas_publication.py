"""Faults after binding and page acceptance must not replay already committed edits."""

from __future__ import annotations

import pytest

from cdxml_om import Graphic, Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.context import Projection
from cdxml_om.canvas.changes import Control, Journal
from cdxml_om.core.editing.sources import SourceIndex


def _start(opened):
    board = Canvas(unit="pt")
    for label in ("A", "B"):
        page = board.add_page(width=110, height=105)
        page.text(label, at=(2, 12))
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    return board, board.layout()


def _edit(board):
    first, second = board.pages
    caption = first.children[0]
    caption.retain_frame()
    first.units.__cdxml_changes__.mixed(caption, Control.POSE)
    caption.translate(2, 3)
    second.children[0].translate(7, 2)
    first.line((20, 20), (40, 20), color="#12844e")
    page = board.add_page(width=240, height=115)
    page.text("new", at=(2, 16))


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize(
    ("owner", "name", "when"),
    [
        (Journal, "watch", "before"),
        (Journal, "watch", "after"),
        (Journal, "accept", "before"),
        (Journal, "accept", "after"),
        (Projection, "publish", "after"),
        (SourceIndex, "finish_batch", "after"),
    ],
)
def test_late_interrupt_restores_changed_entries_only_and_retry_applies_once(
    monkeypatch, opened, owner, name, when
):
    control, _ = _start(opened)
    _edit(control)
    expected = control.to_cdxml()
    board, old = _start(opened)
    original = old.to_cdxml()
    stats = board.last_layout
    _edit(board)
    session = board._session
    ctx = session._ctx
    journal = board.pages[0].units.__cdxml_changes__
    pages = {page: dict(journal.pending(page)) for page in board.pages}
    watches = set(journal._watching)
    mixed = set(journal._mixed)
    frames = dict(journal._references)
    ready = dict(session._ready)
    bindings = dict(ctx.logical)
    replacement = getattr(owner, name)

    def interrupt(*args, **kwargs):
        if name == "accept" and args[1] is not board.pages[1]:
            return replacement(*args, **kwargs)
        if when == "after":
            replacement(*args, **kwargs)
        raise KeyboardInterrupt(name)

    with monkeypatch.context() as patch:
        patch.setattr(owner, name, interrupt)
        with pytest.raises(KeyboardInterrupt, match=name):
            board.layout()

    assert session._ready == ready
    assert ctx.logical == bindings
    assert board.last_layout == stats
    assert journal._watching == watches and journal._mixed == mixed
    assert journal._references == frames
    assert pages == {page: dict(journal.pending(page)) for page in board.pages}
    assert ctx.doc.to_string() == original == old.to_cdxml()
    assert board.to_cdxml() == expected
    assert board.last_layout.revision == stats.revision + 1
    doc = board.to_document()
    assert len(doc.find(Graphic)) == 1
    assert doc.pages[0].texts[0].position == Point2D(4, 15)
    assert len(doc.pages) == 3
    assert old.to_cdxml() == original


def test_recursive_layout_cannot_observe_uncommitted_handles(monkeypatch):
    board, old = _start(False)
    before = old.to_cdxml()
    _edit(board)
    with monkeypatch.context() as patch:
        patch.setattr(Journal, "watch", lambda *_: board.layout())
        with pytest.raises(RuntimeError, match="uncommitted"):
            board.layout()
    assert board._session._ctx.doc.to_string() == before
    assert board.to_document().pages[0].texts[0].position == Point2D(4, 15)
    assert old.to_cdxml() == before


@pytest.mark.parametrize("existing_headers", [False, True])
def test_interrupted_page_preview_preserves_preceding_unbuilt_pages(monkeypatch, existing_headers):
    board = Canvas(unit="pt")
    for label in ("A", "B", "C", "D", "E"):
        board.add_page(width=100, height=80).text(label, at=(7, 13))
    if existing_headers:
        board.to_svg(page=5)
    stats = board.last_layout
    pending = set(board._session._deferred)
    original = Projection.publish

    def fail(ctx, **options):
        original(ctx, **options)
        raise RuntimeError("stop before final publication")

    with monkeypatch.context() as patch:
        patch.setattr(Projection, "publish", fail)
        with pytest.raises(RuntimeError, match="final publication"):
            board.to_svg(page=3)
    assert board.last_layout == stats
    assert board._session._deferred == pending
    board.to_svg(page=3)
    assert board.last_layout.pages == (3,)
    board.pages[2].children[0].translate(3, 4)
    result = board.to_document()
    assert board.last_layout.pages == ((1, 2, 3, 4) if existing_headers else (1, 2, 3, 4, 5))
    assert [p.texts[0].plain_text for p in result.pages] == list("ABCDE")
    assert result.pages[2].texts[0].position == Point2D(10, 17)
    assert not board._session._deferred
