"""An abort must preserve handed-out drafts and all independent inverses."""

from __future__ import annotations

import pytest
from tests.unit.integrity.transactions.interruption import (
    each_interruption,
    foreign_read,
    interrupt,
)

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Text
from cdxml_om.canvas.adapters.session import Session


def scene(imported):
    board = Canvas(unit="pt")
    board.add_page(width=125, height=80).text("a", at=(3, 4))
    if imported:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    return board, board.find(Text)[0]


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("clean", [False, True])
def test_rollback_does_not_require_a_successful_snapshot(monkeypatch, imported, clean):
    board, text = scene(imported)
    with board.transaction() as tx:
        if not clean:
            text.translate(4, 2)
            text.value = "draft"
        preview = tx.flush()
        before = preview.to_cdxml(), preview.to_svg()

        def unexpected(*args, **kwargs):
            pytest.fail("rollback called the snapshot builder after issuing the preview")

        with monkeypatch.context() as hooks:
            hooks.setattr(CDXMLDocument, "__cdxml_snapshot__", unexpected)
            tx.rollback()

    assert text.position == (3, 4) and text.value == "a"
    with board.transaction():
        text.value = "another"
        text.translate(1, 1)
    assert board.to_cdxml() != before[0]
    assert (preview.to_cdxml(), preview.to_svg()) == before
    assert preview.to_document().to_string() == before[0]


def interrupt_abort(imported, stop=None):
    board, text = scene(imported)
    original = board.layout()
    xml = original.to_cdxml()
    baseline = board.last_layout
    tx = board.begin()
    drafts = []
    for dx in (4, 5):
        text.translate(dx, 2)
        preview = tx.flush()
        drafts.append((preview, preview.to_cdxml()))
    count = interrupt(tx.rollback, Session.__module__, stop)

    assert not board.in_transaction and not tx.active
    assert text.position == (3, 4) and board.last_layout == baseline
    assert board.to_cdxml() == xml
    with board.transaction():
        text.translate(1, 0)
    assert board.to_document().texts[0].position.x == 4
    assert foreign_read(original) == xml
    for preview, expected in drafts:
        assert preview.to_cdxml() == expected
    return count


@pytest.mark.parametrize("imported", [False, True])
def test_recovery_at_each_session_abort_line(imported):
    each_interruption(interrupt_abort, imported)


@pytest.mark.parametrize("imported", [False, True])
def test_failed_inverse_does_not_skip_earlier_independent_steps(monkeypatch, imported):
    board, text = scene(imported)
    other = board.add_page(width=130, height=90).text("b", at=(10, 20))
    saved = board.layout()
    raw = saved.to_cdxml()
    tx = board.begin()
    text.translate(4, 2)
    first = tx.flush()
    previous = first.to_cdxml()
    commit = Session._commit

    def cancelled():
        raise KeyboardInterrupt("one inverse failed")

    def with_interruption(session, ctx, pages, requests, transaction, requested):
        result = commit(session, ctx, pages, requests, transaction, requested)
        transaction.callback(cancelled)
        return result

    with monkeypatch.context() as hooks:
        hooks.setattr(Session, "_commit", with_interruption)
        other.value = "draft"
        second = tx.flush()
        later = second.to_cdxml()
        with pytest.raises(KeyboardInterrupt, match="one inverse failed"):
            tx.rollback()

    assert not board.in_transaction and not tx.active
    assert text.position == (3, 4) and text.value == "a" and other.value == "b"
    assert board.to_cdxml() == raw
    with board.transaction():
        text.translate(1, 0)
    assert board.to_document().texts[0].position.x == 4
    assert (saved.to_cdxml(), first.to_cdxml(), second.to_cdxml()) == (raw, previous, later)
