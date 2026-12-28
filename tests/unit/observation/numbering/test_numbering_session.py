"""The document registry keeps projected members bound through partial flushes."""

from itertools import permutations

import pytest

from cdxml_om import Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.core.ids import IdManager, IdRegistry


def _canvas(count, source):
    board = Canvas(unit="pt")
    for _ in range(count):
        board.add_page(width=320, height=210)
    if source == "ready":
        board.layout()
    elif source == "opened":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    return board


def _connect(page):
    graph = page.molecule()
    left = graph.atom("C", at=(30, 40))
    right = graph.atom("O", at=(80, 40))
    return graph, left, right, graph.bond(left, right)


def _ids(board, items):
    keys = tuple(board.object_id(item) for item in items)
    assert None not in keys and len(set(keys)) == len(items)
    assert all(board.get(key) is item for key, item in zip(keys, items, strict=True))
    return keys


def _assert_edge(document, ids):
    left, right, bond = map(document.get, ids[-3:])
    assert bond.begin is left and bond.end is right
    assert not document.validate().errors


@pytest.mark.parametrize("source", ["new", "ready", "opened"])
@pytest.mark.parametrize("order", tuple(permutations(range(3))))
def test_out_of_order_partial_previews_never_release_another_pages_ids(monkeypatch, source, order):
    board = _canvas(3, source)
    with board.transaction() as tx:
        graphs = [_connect(page) for page in board.pages]
        snapshots = {}
        with monkeypatch.context() as hooks:
            # A later allocation could coincidentally reclaim the same integer.
            # Catch the release itself, even if such a cycle would be invisible.
            dropped = []
            release = IdManager._release

            def observe(manager, previous, added):
                dropped.extend(added)
                release(manager, previous, added)

            hooks.setattr(IdManager, "_release", observe)
            for index in order:
                board.to_svg(page=index + 1)
                snapshots[index] = _ids(board, graphs[index])
                for prior, keys in snapshots.items():
                    assert _ids(board, graphs[prior]) == keys
            held = tx.flush()
            assert len({key for row in snapshots.values() for key in row}) == 12
            for index in reversed(order):
                board.pages[index].text(str(index), at=(50, 160))
                graphs[index][1].translate(7, 5)
                board.to_svg(page=index + 1)
                assert _ids(board, graphs[index]) == snapshots[index]
            tx.flush()
            assert not dropped
    final = board.to_document()
    original = held.to_document()
    for index, keys in snapshots.items():
        assert _ids(board, graphs[index]) == keys
        _assert_edge(original, keys)
        _assert_edge(final, keys)
        assert original.get(keys[1]).position == Point2D(30, 40)
        assert final.get(keys[1]).position == Point2D(37, 45)


@pytest.mark.parametrize("source", ["new", "ready", "opened"])
@pytest.mark.parametrize("cancel", [True, False])
def test_reusing_a_rolled_back_savepoints_ids_does_not_retarget_retained_bonds(source, cancel):
    board = _canvas(2, source)
    original = _canvas(2, source).to_cdxml()
    first, second = board.pages
    with board.transaction() as outer:
        graph, left, right, edge = _connect(second)
        parent = outer.flush()
        outer_ids = _ids(board, (graph, left, right, edge))
        with board.begin_nested() as nested:
            branch = graph.atom("N", at=(85, 70))
            extra = graph.bond(right, branch)
            right.translate(0, 9)
            board.to_svg(page=2)
            prior = _ids(board, (branch, extra))
            first.text("nested", at=(10, 22))
            held = nested.flush()
            nested.rollback()
        assert _ids(board, (graph, left, right, edge)) == outer_ids
        assert all(board.get(key) is None for key in prior)
        assert board.object_id(branch) is board.object_id(extra) is None
        assert outer.flush().to_cdxml() == parent.to_cdxml()
        # Both branches allocate a labelled atom, its implicit label and a bond.
        replacement = graph.atom("O", at=(35, 76))
        new_edge = graph.bond(left, replacement)
        current = outer.flush()
        assert _ids(board, (replacement, new_edge)) == prior
        if cancel:
            outer.rollback()
    assert board.to_cdxml() == (original if cancel else current.to_cdxml())
    if cancel:
        assert all(board.get(key) is None for key in (*outer_ids, *prior))
    else:
        assert _ids(board, (replacement, new_edge)) == prior
    for drawing, start, at in (
        (held, outer_ids[2], Point2D(85, 70)),
        (current, outer_ids[1], Point2D(35, 76)),
    ):
        document = drawing.to_document()
        _assert_edge(document, outer_ids)
        _assert_edge(document, (start, *prior))
        assert document.get(prior[0]).position == at


@pytest.mark.parametrize("attempt", ["flush", "commit", "rollback"])
def test_ancestor_cannot_disturb_a_nested_reservation(attempt):
    board = _canvas(1, "ready")
    with board.transaction() as outer:
        with board.begin_nested() as inner:
            parts = _connect(board.pages[0])
            held = inner.flush()
            keys = _ids(board, parts)
            with pytest.raises(RuntimeError, match="savepoint"):
                getattr(outer, attempt)()
            assert _ids(board, parts) == keys
            assert inner.flush() is held
        outer.rollback()
    assert all(board.get(key) is None for key in keys)
    _assert_edge(held.to_document(), keys)


def test_partial_flushes_do_not_revisit_ids_on_an_untouched_page(monkeypatch):
    board = _canvas(2, "opened")
    first, second = board.pages
    with board.transaction() as tx:
        labels = tuple(
            second.text(str(i), at=(10 + 16 * (i % 16), 20 + 22 * (i // 16))) for i in range(128)
        )
        held = tx.flush()
        keys = _ids(board, labels)
        queried = set()
        matches = IdRegistry.__cdxml_matches__

        def log(registry, number):
            queried.add(number)
            return matches(registry, number)

        with monkeypatch.context() as hooks:
            hooks.setattr(IdRegistry, "__cdxml_matches__", log)
            for i in range(48):
                first.text(str(i), at=(10 + 16 * (i % 16), 20 + 22 * (i // 16)))
                board.to_svg(page=1)
        assert queried.isdisjoint(keys)
        assert _ids(board, labels) == keys
        with board.begin_nested() as nested:
            labels[72].value = "temporary"
            branch = nested.flush()
            nested.rollback()
        assert _ids(board, labels) == keys
    assert held.to_document().get(keys[72]).plain_text == "72"
    assert branch.to_document().get(keys[72]).plain_text == "temporary"
    assert board.to_document().get(keys[72]).plain_text == "72"


@pytest.mark.parametrize("interrupt", [1, 2, 3, 4])
def test_interrupt_after_a_real_reservation_restores_both_tables_and_bindings(
    monkeypatch, interrupt
):
    board = _canvas(2, "ready")
    baseline = board.to_cdxml()
    commit = IdManager.commit
    seen = 0

    def cancel(manager, values, undo):
        nonlocal seen
        commit(manager, values, undo)
        if values:
            seen += 1
            if seen == interrupt:
                raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt), board.transaction() as tx:
        original = _connect(board.pages[1])
        draft = tx.flush()
        keys = _ids(board, original)
        with monkeypatch.context() as hooks:
            hooks.setattr(IdManager, "commit", cancel)
            _connect(board.pages[0])
            tx.flush()
    assert not board.in_transaction
    assert board.to_cdxml() == baseline
    assert all(board.get(key) is None for key in keys)
    _assert_edge(draft.to_document(), keys)
    control = Canvas.from_string(baseline, unit="pt")
    for target in (board, control):
        with target.transaction():
            for page in target.pages:
                _connect(page)
    assert board.to_cdxml() == control.to_cdxml()
