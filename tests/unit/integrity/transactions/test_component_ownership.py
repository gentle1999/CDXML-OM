"""Interrupt a compound logical edit between recording and applying its controls."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import pytest
from tests.unit.integrity.transactions.interruption import foreign
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.session import Session
from cdxml_om.canvas.changes import Journal
from cdxml_om.canvas.coordinates import Space


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize(
    "action", ["move", "attach", "text", "ink", "level", "size", "end", "bond"]
)
def test_implicit_edit_cannot_be_consumed_by_another_writer(monkeypatch, visitor, action):
    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=160)
    level = page.energy_profile(width=25).level(at=(60, 90))
    text = page.text("a", at=(3, 4))
    box = page.rectangle(at=(50, 30), size=(12, 9))
    line = page.line((35, 40), (90, 40))
    molecule = page.molecule()
    a = molecule.atom("C", at=(28, 117))
    b = molecule.atom("O", at=(50, 117))
    before = board.layout()
    raw = before.to_cdxml()

    def attempt():
        assert before.to_cdxml() == raw
        with pytest.raises(RuntimeError, match="thread or task"), board.transaction():
            pytest.fail("a partial component edit was claimed by another transaction")
        for call in (board.flush, board.to_cdxml, lambda: text.parent, lambda: page.children):
            with pytest.raises(RuntimeError, match="thread or task"):
                call()

    cls, name = (Space, "_adopt") if action == "attach" else (Journal, "record")
    original = getattr(cls, name)
    observed = False

    def after_record(*args, **kwargs):
        nonlocal observed
        original(*args, **kwargs)
        if not observed:
            observed = True
            foreign(visitor, attempt)

    operations = {
        "move": lambda: text.translate(5, 2),
        "attach": lambda: level.attach(text),
        "text": lambda: text.set_text("revised"),
        "ink": lambda: setattr(line, "color", "red"),
        "level": lambda: setattr(level, "width", 40),
        "size": lambda: setattr(box, "size", (14, 11)),
        "end": lambda: setattr(line, "end", (98, 42)),
        "bond": lambda: molecule.bond(a, b),
    }
    with monkeypatch.context() as patch:
        patch.setattr(cls, name, after_record)
        operations[action]()
    assert observed and not board.in_transaction
    if action == "move":
        assert text.position == (8, 6) and board.to_document().texts[0].position == Point2D(8, 6)
    if action == "attach":
        assert text.parent is level and text not in page.children and level.children == (text,)
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())
    assert before.to_cdxml() == raw


@pytest.mark.parametrize("explicit", [False, True])
def test_local_callbacks_cannot_publish_an_incomplete_edit(monkeypatch, explicit):
    board = Canvas(unit="pt")
    text = board.add_page(width=150, height=150).text("a", at=(3, 4))
    board.layout()
    record = Journal.record

    def attempted_publish(*args, **kwargs):
        record(*args, **kwargs)
        for call in (board.layout, board.rebuild, board.to_cdxml):
            with pytest.raises(RuntimeError, match="uncommitted operation"):
                call()
        if explicit:
            for call in (board.commit, board.rollback):
                with pytest.raises(RuntimeError, match="uncommitted operation"):
                    call()

    with board.transaction() if explicit else nullcontext():
        with monkeypatch.context() as patch:
            patch.setattr(Journal, "record", attempted_publish)
            text.translate(5, 2)
        assert board.in_transaction is explicit
    assert board.to_document().texts[0].position == Point2D(8, 6)


@pytest.mark.parametrize("draft", [False, True])
def test_renderer_callbacks_cannot_swap_the_borrowed_live_revision(draft):
    board = Canvas(unit="pt")
    text = board.add_page(width=150, height=150).text("a", at=(3, 4))
    board.layout()
    with board.transaction() if draft else nullcontext():
        if draft:
            text.value = "draft"
        view = board.layout()
        xml, image = view.to_cdxml(), view.to_svg()
        text.value = "pending"
        attempted = False

        class Page(int):
            def __ge__(self, other):
                nonlocal attempted
                if not attempted:
                    attempted = True
                    assert view.to_cdxml() == xml
                    for call in (board.layout, board.to_cdxml, board.begin):
                        with pytest.raises(RuntimeError, match="during a read"):
                            call()
                    if draft:
                        for call in (board.commit, board.rollback):
                            with pytest.raises(RuntimeError, match="during a read"):
                                call()
                return super().__ge__(other)

        assert view.to_svg(page=Page(1)) == image and attempted
        assert board.in_transaction is draft
    assert "pending" in board.to_cdxml()
    assert view.to_cdxml() == xml and view.to_svg() == image


def test_a_materialized_snapshot_can_render_during_a_later_publication(monkeypatch):
    board = Canvas(unit="pt")
    text = board.add_page(width=150, height=150).text("a", at=(3, 4))
    first = board.layout()
    text.translate(1, 1)
    board.layout()
    raw = first.to_cdxml()
    commit = Session._commit

    def during(*args, **kwargs):
        assert pool.submit(first.to_cdxml).result(timeout=3) == raw
        return commit(*args, **kwargs)

    with ThreadPoolExecutor(1) as pool:
        monkeypatch.setattr(Session, "_commit", during)
        text.translate(2, 1)
        board.layout()
    assert board.to_document().texts[0].position == Point2D(6, 6)
