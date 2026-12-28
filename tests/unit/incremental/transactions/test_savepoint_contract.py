"""Both editors obey the same transaction stack and release rules."""

import asyncio
import gc
from weakref import ref

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml

KINDS = ["native", "imported", "new"]


@pytest.mark.parametrize("kind", KINDS)
def test_only_explicit_savepoints_can_nest(kind):
    editor, moving = scene(kind)
    with pytest.raises(RuntimeError, match="active transaction"):
        editor.begin_nested()
    assert not editor.in_transaction and not editor.in_nested_transaction
    with editor.transaction() as root:
        assert root.active and not root.nested and not editor.in_nested_transaction
        moving.translate(1, 0)
        with editor.begin_nested() as child:
            assert editor.in_transaction and editor.in_nested_transaction
            assert root.active and child.active and child.nested
            with pytest.raises(RuntimeError, match="already active"):
                editor.begin()
            with pytest.raises(RuntimeError, match="already active"), editor.transaction():
                pytest.fail("implicit nesting")
            with pytest.raises(RuntimeError, match="re-enter"), child:
                pytest.fail("reused context")
            moving.translate(2, 0)
            assert x(moving) == pytest.approx(15)
        assert child.nested and not child.active
        assert root.active and not editor.in_nested_transaction
        assert x(moving) == pytest.approx(15)
    assert not editor.in_transaction and not root.active
    assert x(moving) == pytest.approx(15)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("final", ["rollback", "commit"])
@pytest.mark.parametrize("close", ["handle", "editor"])
def test_manual_level_closes_only_its_own_work_and_old_handles_stay_closed(kind, final, close):
    editor, moving = scene(kind)
    initial = xml(editor)
    root = editor.begin()
    moving.translate(1, 0)
    first = editor.begin_nested()
    moving.translate(2, 0)
    second = editor.begin_nested()
    moving.translate(4, 0)
    second.flush()
    assert x(moving) == pytest.approx(19)
    (editor if close == "editor" else second).rollback()
    assert first.active and editor.in_nested_transaction and not second.active
    assert x(moving) == pytest.approx(15)
    third = editor.begin_nested()
    moving.translate(8, 0)
    second.commit()
    second.rollback()
    with pytest.raises(RuntimeError, match="not active"):
        second.flush()
    assert third.active
    (editor if close == "editor" else third).commit()
    assert x(moving) == pytest.approx(23)
    assert editor.in_nested_transaction and not third.active
    getattr(editor if close == "editor" else first, final)()
    assert not editor.in_nested_transaction and root.active
    assert x(moving) == pytest.approx(23 if final == "commit" else 13)
    editor.rollback()
    assert xml(editor) == initial and not root.active


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("method", ["flush", "commit", "rollback"])
def test_suspended_handle_cannot_skip_its_open_child(kind, method):
    editor, moving = scene(kind)
    root = editor.begin()
    first = editor.begin_nested()
    with editor.begin_nested() as last:
        moving.translate(3, 0)
        for parent in (root, first):
            with pytest.raises(RuntimeError, match="savepoint"):
                getattr(parent, method)()
            assert last.active and parent.active
        last.flush()
    assert x(moving) == pytest.approx(15)
    first.rollback()
    assert x(moving) == pytest.approx(12)
    root.commit()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("close", ["commit", "rollback"])
def test_early_close_blocks_the_rest_of_only_the_current_with_block(kind, close):
    editor, moving = scene(kind)
    with editor.transaction() as root:
        moving.translate(1, 0)
        with editor.begin_nested() as child:
            moving.translate(3, 0)
            getattr(child, close)()
            assert not child.active and root.active
            assert editor.in_transaction and not editor.in_nested_transaction
            for operation in (
                lambda: x(moving),
                lambda: moving.translate(5, 0),
                editor.begin_nested,
                editor.commit,
                editor.rollback,
                editor.flush,
            ):
                with pytest.raises(RuntimeError, match="closed inside this context"):
                    operation()
        moving.translate(2, 0)
    assert x(moving) == pytest.approx(18 if close == "commit" else 15)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("failure", [ValueError, KeyboardInterrupt, asyncio.CancelledError])
def test_user_failure_aborts_only_the_inner_work_including_prior_previews(kind, failure):
    editor, moving = scene(kind)
    with editor.begin() as root:
        moving.translate(3, 0)
        before = xml(editor)
        with pytest.raises(failure), editor.begin_nested() as child:
            moving.translate(4, 0)
            with editor.begin_nested():
                moving.translate(5, 0)
                editor.flush()
            assert x(moving) == pytest.approx(24)
            raise failure("cancel")
        assert root.active and not child.active and not editor.in_nested_transaction
        assert xml(editor) == before and x(moving) == pytest.approx(15)
        moving.translate(1, 0)
    assert x(moving) == pytest.approx(16)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("failure", [False, True])
def test_lexical_exit_aborts_dangling_manual_descendants(kind, failure):
    editor, moving = scene(kind)
    initial = xml(editor)
    error, match = (ValueError, "user error") if failure else (RuntimeError, "active savepoint")
    with pytest.raises(error, match=match), editor.transaction() as root:
        moving.translate(2, 0)
        one = editor.begin_nested()
        moving.translate(3, 0)
        two = editor.begin_nested()
        moving.translate(7, 0)
        two.flush()
        if failure:
            raise ValueError("user error")
    assert not any(tx.active for tx in (root, one, two))
    assert not editor.in_transaction and not editor.in_nested_transaction
    assert xml(editor) == initial
    with editor.transaction():
        moving.translate(2, 0)
    assert x(moving) == pytest.approx(14)


@pytest.mark.parametrize("kind", KINDS)
def test_manual_savepoints_stay_owned_without_local_handles(kind):
    editor, moving = scene(kind)
    editor.begin()
    moving.translate(1, 0)
    editor.begin_nested()
    moving.translate(2, 0)
    editor.flush()
    gc.collect()
    assert editor.in_nested_transaction
    editor.rollback()
    assert x(moving) == pytest.approx(13) and not editor.in_nested_transaction
    editor.commit()
    assert not editor.in_transaction


@pytest.mark.parametrize("kind", KINDS)
def test_releasing_a_child_does_not_pin_its_handle_to_the_parent(kind):
    editor, moving = scene(kind)
    with editor.transaction():
        child = editor.begin_nested()
        moving.translate(1, 0)
        child.flush()
        closed = ref(child)
        child.commit()
        del child
        gc.collect()
        assert closed() is None
    assert x(moving) == pytest.approx(13)


@pytest.mark.parametrize("kind", KINDS)
def test_deep_manual_savepoints_release_and_rollback_without_recursing(kind):
    editor, moving = scene(kind)
    initial = xml(editor)
    with editor.transaction() as root:
        for _ in range(1024):
            editor.begin_nested()
            moving.translate(1, 0)
        while editor.in_nested_transaction:
            editor.commit()
        assert root.active and x(moving) == pytest.approx(1036)
        root.rollback()
    assert xml(editor) == initial and x(moving) == pytest.approx(12)
