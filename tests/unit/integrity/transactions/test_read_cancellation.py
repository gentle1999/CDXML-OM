"""A failed export and an interrupted reader must leave the same editor usable."""

from __future__ import annotations

import pytest
from tests.unit.integrity.transactions.interruption import (
    each_interruption,
    foreign_read,
    interrupt,
)

from cdxml_om.canvas import Canvas, Drawing
from cdxml_om.canvas.adapters.session import Session


def failed_export(target, *, stop):
    board = Canvas(unit="pt")
    page = board.add_page(width=150, height=150)
    text = page.text("a", at=(3, 4))
    saved = board.layout()
    previous = saved.to_cdxml()
    baseline = board.last_layout
    text.translate(5, 2)
    extra = page.text("added", at=(50, 60))

    def export():
        with pytest.raises(FileNotFoundError):
            board.save(target)

    visits = interrupt(export, Session.__module__, stop)
    assert board.last_layout == baseline and board.object_id(extra) is None
    assert foreign_read(saved) == previous
    retry = board.to_document()
    assert len(retry.texts) == 2 and retry.texts[0].position.x == 8
    assert board.get(board.object_id(extra)) is extra
    with board.transaction():
        text.translate(2, 1)
    assert board.to_document().texts[0].position.x == 10
    assert saved.to_cdxml() == previous
    return visits


def test_interrupted_failed_export_never_loses_or_accepts_pending_edits(tmp_path):
    each_interruption(failed_export, tmp_path / "missing" / "drawing.cdxml")


def interrupted_view(kind, *, stop):
    board = Canvas(unit="pt")
    text = board.add_page(width=150, height=150).text("a", at=(3, 4))
    view = board.layout()
    if kind == "preview":
        tx = board.begin()
        text.translate(1, 2)
        view = tx.flush()
    previous = view.to_cdxml()
    if kind in ("historical", "detach"):
        text.translate(1, 2)
        if kind == "historical":
            board.layout()

    def read():
        if kind == "invalid":
            with pytest.raises(ValueError, match="unavailable"):
                view.to_svg(page=3)
        elif kind == "detach":
            board.layout()
        else:
            view.to_svg()

    visits = interrupt(read, Drawing.__module__, stop)
    if kind == "preview":
        tx.rollback()
    assert foreign_read(view) == previous
    with board.transaction():
        text.translate(2, 1)
    assert view.to_cdxml() == previous
    assert board.to_document().texts[0].position.x == text.position[0]
    return visits


@pytest.mark.parametrize("kind", ["live", "invalid", "historical", "preview", "detach"])
def test_interrupted_view_remains_readable_on_another_thread(kind):
    each_interruption(interrupted_view, kind)
