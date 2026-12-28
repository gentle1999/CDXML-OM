"""Interleave an old snapshot read with a real commit, rewrite or rollback."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Stroke


def scene(kind):
    board = Canvas(unit="pt")
    board.add_page(width=200, height=120).line((10, 7), (60, 7))
    if kind == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    return board


@pytest.mark.parametrize("kind", ["ready", "import"])
@pytest.mark.parametrize("method", ["to_string", "to_svg", "copy"])
@pytest.mark.parametrize("action", ["commit", "rewrite", "rollback"])
def test_foreign_snapshot_read_already_in_progress_uses_one_version(
    kind, method, action, monkeypatch
):
    board = scene(kind)
    (line,) = board.find(Stroke)
    baseline = board.layout()
    native = getattr(CDXMLDocument, method)
    started = Event()
    proceed = Event()

    def suspended(doc, *args, **kwargs):
        # Pause after the reader has fetched the OM but before it visits the tree.
        if not started.is_set():
            started.set()
            assert proceed.wait(10)
        return native(doc, *args, **kwargs)

    def read(view):
        if method == "copy":
            return view.to_document().to_string()
        if method == "to_string":
            return view.to_cdxml()
        return view.to_svg()

    with ThreadPoolExecutor(1) as pool:
        with board.transaction() as tx:
            if action == "commit":
                view = baseline
            else:
                line.end = (70, 7)
                view = tx.flush()
            expected = read(view)
            monkeypatch.setattr(CDXMLDocument, method, suspended)
            future = pool.submit(read, view)
            try:
                assert started.wait(10)
                line.end = (90, 7)
                if action == "rollback":
                    tx.rollback()
                elif action == "commit":
                    tx.commit()
                else:
                    tx.flush()
            finally:
                proceed.set()
            assert future.result(timeout=10) == expected
        assert read(view) == expected
        assert read(board.layout()) != expected


@pytest.mark.parametrize("kind", ["ready", "import", "native"])
@pytest.mark.parametrize("visitor", ["task", "thread"])
@pytest.mark.parametrize("action", ["commit", "rollback", "exception"])
def test_foreign_exit_does_not_exhaust_the_owners_context(kind, visitor, action):
    owner = scene(kind) if kind != "native" else CDXMLDocument.new()

    def count():
        return len(owner.pages)

    def add():
        if kind == "native":
            owner.pages.create(width=60, height=70)
        else:
            owner.add_page(width=60, height=70)

    async def exercise():
        before = count()
        scope = owner.transaction()

        async def attempt():
            with pytest.raises(RuntimeError, match="thread or task"):
                scope.__exit__(None, None, None)

        try:
            with scope as tx:
                add()
                tx.flush()
                if visitor == "task":
                    await asyncio.create_task(attempt())
                else:
                    with ThreadPoolExecutor(1) as pool:
                        pool.submit(lambda: asyncio.run(attempt())).result(timeout=10)
                assert tx.active and count() == before + 1
                if action == "rollback":
                    tx.rollback()
                if action == "exception":
                    raise LookupError("abort")
        except LookupError as exc:
            assert str(exc) == "abort"
        assert not owner.in_transaction
        assert count() == before + (action == "commit")
        with owner.transaction():
            add()
        assert count() == before + (action == "commit") + 1

    asyncio.run(exercise())
