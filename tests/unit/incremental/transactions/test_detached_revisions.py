"""Previously issued revisions have their own read lifetime after caller handoff."""

import asyncio
import gc
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, current_thread

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml

from cdxml_om import CDXMLDocument
from cdxml_om.canvas.adapters.session import _Work
from cdxml_om.core.registry import versions


def _fresh_caller(visitor, action):
    if visitor == "thread":
        with ThreadPoolExecutor(max_workers=1) as worker:
            return worker.submit(action).result(timeout=5)

    async def task():
        return action()

    return asyncio.run(task())


@pytest.mark.parametrize("kind", ["new", "imported"])
@pytest.mark.parametrize("visitor", ["task", "thread"])
def test_a_previous_callers_frame_uses_a_private_read_branch(kind, visitor):
    def produce():
        editor, moving = scene(kind)
        view = editor.layout()
        return editor, moving, view, view.to_svg()

    # A new worker can reuse a finished worker's numeric thread identifier.
    # Two successive tasks also run on exactly the same physical thread.
    editor, moving, view, expected = _fresh_caller(visitor, produce)

    class Frame(str):
        def __eq__(self, other):
            with editor.transaction():
                moving.translate(1, 0)
            return super().__eq__(other)

    assert _fresh_caller(visitor, lambda: view.to_svg(frame=Frame("page"))) == expected
    assert x(moving) == pytest.approx(13)
    assert view.to_svg() == expected != editor.to_svg()


@pytest.mark.parametrize("kind", ["new", "imported"])
@pytest.mark.parametrize("outcome", ["commit", "rollback"])
def test_simultaneous_cold_readers_build_one_historical_branch(kind, outcome, monkeypatch):
    editor, moving = scene(kind)
    with editor.transaction():
        moving.translate(2, 1)
        with editor.begin_nested() as child:
            moving.translate(7, 3)
            prior = child.flush()
            getattr(child, outcome)()
        moving.translate(5, 1)
    current = xml(editor)

    builds = []
    release = Barrier(4)
    adopt = CDXMLDocument._from_owned_tree.__func__

    def record(cls, tree):
        builds.append(None)
        return adopt(cls, tree)

    def read():
        release.wait(timeout=5)
        return prior.to_cdxml(), prior.to_svg()

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=4) as pool:
        patch.setattr(CDXMLDocument, "_from_owned_tree", classmethod(record))
        readers = [pool.submit(read) for _ in range(4)]
        snapshots = [reader.result(timeout=5) for reader in readers]
    assert len(builds) == 1
    assert all(view == snapshots[0] for view in snapshots)
    assert snapshots[0][0] != current
    assert xml(editor) == current


@pytest.mark.parametrize("kind", ["new", "imported"])
@pytest.mark.parametrize("field", ["position", "value"])
def test_savepoint_entry_waits_for_a_cold_branch_before_rewinding_the_parent(
    kind, field, monkeypatch
):
    editor, moving = scene(kind)
    initial = getattr(moving, field)
    values = ((13, 30), (14, 30)) if field == "position" else ("one", "two")
    writer = current_thread()
    branching, resume = Event(), Event()
    history = editor._session._history
    restore = _Work.restore
    branch = versions._Source.branch
    overlaps = []

    class History:
        def __enter__(self):
            if current_thread() is writer and branching.is_set():
                resume.set()
            return history.__enter__()

        def __exit__(self, *args):
            return history.__exit__(*args)

    def pause(source):
        branching.set()
        try:
            assert resume.wait(timeout=5)
            return branch(source)
        finally:
            branching.clear()

    def rewind(work, mark):
        overlaps.append(branching.is_set())
        resume.set()
        return restore(work, mark)

    monkeypatch.setattr(editor._session, "_history", History())
    with editor.transaction():
        setattr(moving, field, values[0])
        held = editor.flush()
        expected = xml(held)
        setattr(moving, field, values[1])
        editor.flush()
        gc.collect()
        setattr(moving, field, initial)
        with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1) as pool:
            patch.setattr(versions._Source, "branch", pause)
            patch.setattr(_Work, "restore", rewind)
            reader = pool.submit(held.to_cdxml)
            try:
                assert branching.wait(timeout=5)
                with editor.begin_nested():
                    pass
            finally:
                resume.set()
            assert reader.result(timeout=5) == expected
    assert overlaps and not any(overlaps)
    assert getattr(moving, field) == initial


def _read(view, first):
    def branch():
        doc = view.copy() if isinstance(view, CDXMLDocument) else view.to_document()
        original = xml(doc)
        with doc.transaction():
            doc.pages[0].geometry.translate(4, 2)
        assert xml(doc) != original
        return original

    readers = {"xml": lambda: xml(view), "svg": view.to_svg, "copy": branch}
    result = {first: readers.pop(first)()}
    result.update({name: read() for name, read in readers.items()})
    return result


def _edit(kind, capture):
    editor, moving = scene(kind)
    views = []

    def hold():
        drawing = editor.flush()
        views.append(capture(drawing if drawing is not None else editor.copy()))

    hold()
    with editor.transaction() as root:
        moving.translate(1, 2)
        hold()
        aborted = editor.begin_nested()
        moving.translate(2, 3)
        if kind != "native":
            abandoned = editor.pages[0].text("discard", at=(42, 25))
        hold()
        with editor.begin_nested():
            moving.translate(4, 7)
            hold()
        if kind == "native":
            aborted.rollback()
        else:
            editor.add_page(width=170, height=200).molecule().condensed("R", at=(37, 29))
            with pytest.raises(ValueError, match="inner graph"):
                aborted.flush()
        hold()
        with editor.begin_nested() as fixed:
            moving.translate(8, 5)
            if kind != "native":
                editor.pages[0].text("valid", at=(34, 29))
                with pytest.raises(RuntimeError, match="rolled-back"):
                    abandoned.translate(5, 1)
            hold()
        root.commit()
        root.commit()
    editor.commit()
    hold()

    with editor.transaction():
        root.rollback()
        aborted.commit()
        fixed.commit()
        moving.translate(16, 9)
        hold()
    hold()
    assert x(moving) == pytest.approx(37)
    return editor, moving, views


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("visitor", ["task", "thread"])
@pytest.mark.parametrize("first", ["svg", "copy"])
def test_cold_reads_of_old_drafts_match_eager_exports_during_a_new_transaction(
    kind, visitor, first
):
    _, _, expected = _edit(kind, lambda view: _read(view, "xml"))
    editor, moving, views = _edit(kind, lambda view: view)

    def reverse_read():
        for view, snapshot in reversed(list(zip(views, expected, strict=True))):
            assert _read(view, first) == snapshot

    async def exercise():
        with editor.transaction():
            moving.translate(32, 13)
            if visitor == "task":

                async def reader():
                    reverse_read()

                await asyncio.create_task(reader())
            else:
                _fresh_caller(visitor, reverse_read)

    asyncio.run(exercise())
    assert x(moving) == pytest.approx(69)
    assert [_read(view, "xml") for view in views] == expected
