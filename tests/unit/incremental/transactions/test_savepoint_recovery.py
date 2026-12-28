"""Failure recovery includes private previews, lexical scopes and abandoned editors."""

import gc
import sys
from concurrent.futures import ThreadPoolExecutor
from weakref import ref

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml


@pytest.mark.parametrize("kind", ["new", "imported"])
@pytest.mark.parametrize("mode", ["flush", "export", "handle", "layout"])
@pytest.mark.parametrize("depth", [1, 2])
def test_invalid_flush_aborts_only_the_active_level_until_context_exit(kind, mode, depth):
    board, moving = scene(kind)
    base = board.last_layout
    with board.transaction() as root:
        moving.translate(1, 0)
        parent = board.begin_nested() if depth == 2 else root
        moving.translate(2, 0)
        expected = xml(board)
        with board.begin_nested() as child:
            moving.translate(3, 0)
            snapshot = child.flush()
            held = xml(snapshot)
            assert held != expected
            board.add_page(width=160, height=120).molecule().condensed("R", at=(24, 30))
            board.to_svg(page=1)
            fail = {
                "flush": board.flush,
                "export": board.to_cdxml,
                "handle": child.flush,
                "layout": board.layout,
            }[mode]
            with pytest.raises(ValueError, match="inner graph"):
                fail()
            assert root.active and parent.active and not child.active
            with pytest.raises(RuntimeError, match="closed inside this context"):
                moving.translate(3, 0)
        assert board.last_layout == base
        assert board.in_nested_transaction is (depth == 2)
        assert len(board.pages) == 1 and x(moving) == pytest.approx(15)
        assert xml(board) == expected
        with board.begin_nested():
            moving.translate(4, 0)
        if parent is not root:
            parent.commit()
    assert not board.in_transaction and x(moving) == pytest.approx(19)
    assert xml(snapshot) == held


@pytest.mark.parametrize("kind", ["new", "imported"])
def test_child_release_defers_validation_to_the_outer_commit(kind):
    board, moving = scene(kind)
    initial = xml(board)
    with pytest.raises(ValueError, match="inner graph"), board.transaction() as root:
        moving.translate(3, 0)
        with board.begin_nested() as child:
            board.add_page(width=175, height=120).molecule().condensed("R", at=(20, 30))
        assert root.active and not child.active and len(board.pages) == 2
    assert not board.in_transaction and not root.active
    assert len(board.pages) == 1 and xml(board) == initial


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("foreign_collector", [False, True])
def test_abandoned_manual_levels_are_reclaimed_inside_out(kind, foreign_collector, monkeypatch):
    def abandon():
        editor, moving = scene(kind)
        handles = [editor.begin()]
        for i in range(4):
            handles.append(editor.begin_nested())
            moving.translate(1, 2)
            if kind == "native":
                editor.get(1).runs[0].content = f"rename {i}"
            else:
                editor.pages[0].text(f"added {i}", at=(i, i))
            handles[-1].flush()
        return [ref(handle) for handle in handles]

    errors = []
    gc.collect()
    monkeypatch.setattr(sys, "unraisablehook", errors.append)
    if foreign_collector:
        with ThreadPoolExecutor(1) as pool:
            weak = pool.submit(abandon).result(timeout=5)
    else:
        weak = abandon()
    gc.collect()
    assert all(handle() is None for handle in weak)
    assert not errors
