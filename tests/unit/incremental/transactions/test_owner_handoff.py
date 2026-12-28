"""A completed writer never donates a draft or its credentials to the next owner."""

import asyncio
import gc
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Event, Thread, current_thread
from weakref import ref

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml
from tests.unit.integrity.transactions.interruption import each_interruption, interrupt

from cdxml_om.core.transactions import Transaction


def _finish(visitor, perform):
    """Run on the same physical thread in a task, or on a short-lived worker."""
    result = []

    if visitor == "thread":

        def worker():
            result.append((ref(current_thread()), perform()))

        thread = Thread(target=worker)
        thread.start()
        thread.join(timeout=5)
        assert not thread.is_alive()
    else:

        async def task():
            result.append((ref(asyncio.current_task()), perform()))
            if visitor == "cancelled":
                asyncio.current_task().cancel()
                await asyncio.sleep(0)

        if visitor == "cancelled":
            with pytest.raises(asyncio.CancelledError):
                asyncio.run(task())
        else:
            asyncio.run(task())
    return result[0]


def _draft(editor, moving):
    handles = [editor.begin()]
    moving.translate(1, 2)
    for _ in range(2):
        handles.append(editor.begin_nested())
        moving.translate(2, 1)
    return handles


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("visitor", ["task", "cancelled", "thread"])
def test_explicit_rollback_is_the_only_takeover_after_the_writer_finishes(kind, visitor):
    editor, moving = scene(kind)
    original = xml(editor)

    def leave_open():
        levels = _draft(editor, moving)
        view = editor.flush()
        if kind == "native":
            view = editor.copy()
        return levels, view

    key, (levels, view) = _finish(visitor, leave_open)
    gc.collect()
    assert key() is None
    assert editor.in_nested_transaction
    for level in levels:
        assert level.active and level.owner_finished and not level.local
        for attempt in (level.rollback, level.commit, level.flush):
            with pytest.raises(RuntimeError, match="thread or task"):
                attempt()
    for attempt in (
        editor.begin,
        editor.begin_nested,
        editor.flush,
        editor.commit,
        lambda: x(moving),
        lambda: moving.translate(-100, 0),
        lambda: xml(editor),
    ):
        with pytest.raises(RuntimeError, match="thread or task"):
            attempt()

    editor.rollback()
    assert not editor.in_transaction
    assert all(not level.active for level in levels)
    assert xml(editor) == original

    # Read the old preview only after recovery. A closed handle cannot close
    # the next writer, even when that writer has edited the same controls.
    with editor.transaction() as replacement:
        moving.translate(2, 0)
        for level in levels:
            level.commit()
            level.rollback()
        assert replacement.active
        issued = xml(view)
    assert x(moving) == pytest.approx(14)
    assert xml(view) == issued
    assert issued not in (original, xml(editor))


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("visitor", ["task", "thread"])
@pytest.mark.parametrize("close", ["commit", "rollback"])
def test_prepared_and_closed_handles_do_not_retain_their_creator(kind, visitor, close):
    editor, moving = scene(kind)

    def prepare():
        prepared = editor.transaction()
        levels = _draft(editor, moving)
        for level in reversed(levels):
            getattr(level, close)()
        return prepared, levels

    key, (prepared, levels) = _finish(visitor, prepare)
    gc.collect()
    assert key() is None
    assert all(level.owner_finished for level in levels)
    with prepared as active:
        assert active.local and not active.owner_finished
        moving.translate(-1, 0)
    assert x(moving) == pytest.approx(16 if close == "commit" else 11)


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("scope", ["root", "child"])
def test_explicit_rollback_recovers_a_finished_writer_inside_a_closed_block(kind, scope):
    editor, moving = scene(kind)
    original = xml(editor)

    def abandon():
        level = editor.begin()
        moving.translate(1, 2)
        if scope == "child":
            level = editor.begin_nested()
        level.__enter__()
        level.rollback()
        return level

    _, closed = _finish("task", abandon)
    assert not closed.active and closed.owner_finished
    editor.rollback()
    assert not editor.in_transaction
    assert xml(editor) == original
    with editor.transaction():
        moving.translate(3, 0)
    assert x(moving) == pytest.approx(15)


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("depth", [0, 2])
def test_only_one_caller_can_unwind_an_abandoned_stack(kind, depth, monkeypatch):
    editor, moving = scene(kind)
    original = xml(editor)

    def leave_open():
        levels = _draft(editor, moving)
        view = editor.flush()
        return levels, view if view is not None else editor.copy()

    _, (levels, view) = _finish("task", leave_open)
    reached, resume = Event(), Event()
    rollback = levels[depth].rollback

    def pause():
        reached.set()
        assert resume.wait(timeout=5)
        rollback()

    monkeypatch.setattr(levels[depth], "rollback", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        recovery = pool.submit(editor.rollback)
        try:
            assert reached.wait(timeout=5)
            assert editor.in_transaction and levels[depth].active
            for attempt in (
                editor.begin,
                editor.begin_nested,
                editor.commit,
                editor.rollback,
                editor.flush,
                lambda: x(moving),
                lambda: moving.translate(-100, 0),
            ):
                with pytest.raises(RuntimeError, match="thread or task"):
                    attempt()
            held = xml(view)
        finally:
            resume.set()
        recovery.result(timeout=5)
    assert xml(editor) == original
    assert xml(view) == held != original
    assert all(not level.active for level in levels)


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
def test_resuming_a_task_on_another_thread_cannot_inherit_a_finished_writer(kind):
    editor, moving = scene(kind)
    original = xml(editor)
    loop = asyncio.new_event_loop()
    started, resume = loop.create_future(), loop.create_future()

    async def work():
        levels = _draft(editor, moving)
        editor.flush()
        started.set_result(None)
        await resume
        assert all(level.owner_finished and not level.local for level in levels)
        for attempt in (editor.commit, editor.flush, lambda: x(moving)):
            with pytest.raises(RuntimeError, match="thread or task"):
                attempt()
        editor.rollback()

    task = loop.create_task(work())
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = asyncio.wait((task, started), return_when=asyncio.FIRST_COMPLETED)
            pool.submit(loop.run_until_complete, pending).result(timeout=5)
        resume.set_result(None)
        loop.run_until_complete(task)
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                loop.run_until_complete(task)
        loop.close()
    assert not editor.in_transaction
    assert xml(editor) == original


def _interrupted(kind, stop):
    editor, moving = scene(kind)
    original = xml(editor)
    _, levels = _finish("task", lambda: _draft(editor, moving))
    enabled = gc.isenabled()
    try:
        # Restrict tracing to this rollback. Collecting an unrelated editor
        # can otherwise deliver this cancellation to its finalizer.
        gc.disable()
        visits = interrupt(editor.rollback, Transaction.__module__, stop)
    finally:
        if enabled:
            gc.enable()
    access = editor._transactions.access
    assert not access.claim.locked()
    assert access.recovery is None
    editor.rollback()
    assert all(not level.active for level in levels)
    assert not editor.in_transaction
    assert xml(editor) == original
    with editor.transaction():
        moving.translate(1, 0)
    assert x(moving) == pytest.approx(13)
    return visits


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
def test_interrupted_owner_recovery_is_retryable(kind):
    each_interruption(_interrupted, kind)
