"""Cancel each reached line in the savepoint owners and check the next writer."""

import inspect
import sys

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml
from tests.unit.integrity.transactions.interruption import each_interruption, interrupt

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.session import Session, _Work
from cdxml_om.canvas.changes import Journal
from cdxml_om.canvas.observations import ProjectionInputs
from cdxml_om.core import handles
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.core.registry.objects import ObjectRegistry
from cdxml_om.core.transactions import Transaction, Transactions
from cdxml_om.layout.schedule.queue import Schedule


def _boundaries(kind):
    functions = [
        Transaction.__enter__,
        Transaction.__exit__,
        Transaction._enter,
        Transaction._exit,
        Transaction._start,
        Transaction._finish,
        Transactions.begin_nested,
        Transaction._leave,
        handles.restore_writer,
        handles.UndoLog.__init__,
        handles.UndoLog.defer,
        handles.UndoLog.callback,
        handles.UndoLog.push,
        handles.UndoLog.enter_context,
        handles.UndoLog.changed,
        handles.UndoLog.pop_all,
        handles.UndoLog.enlist,
        handles.UndoLog._include,
    ]
    if kind == "native":
        functions.extend(
            [
                CDXMLDocument.begin_nested,
                CDXMLDocument._edit_scope,
                GeometrySession.recording,
                GeometrySession.savepoint,
                Schedule.isolate,
                ObjectRegistry.__cdxml_set_transaction__,
                ObjectRegistry.__cdxml_nested_transaction__,
            ]
        )
    else:
        functions.extend(
            [
                Canvas.begin_nested,
                Canvas._edit_scope,
                Session.savepoint,
                Session._view,
                _Work.borrow,
                _Work.mark,
                _Work.restore,
                Journal.savepoint,
                ProjectionInputs.savepoint,
            ]
        )
    codes = {inspect.unwrap(function).__code__ for function in functions}
    return codes | {child for code in codes for child in code.co_consts if inspect.iscode(child)}


def _writers(doc):
    if isinstance(doc, Canvas):
        journal = doc._units.__cdxml_changes__
        return journal._checkpoint, journal._preview._guard
    layout = doc._fields.layout
    return (
        layout._undo,
        layout._sources._undo,
        layout.model.state._undo,
        layout.model.drawing._tracking,
        layout.model.schedule._undo,
        layout.model.schedule._cutoff,
        doc.objects.transaction,
        doc.objects.__cdxml_transaction__,
    )


def _exercise(kind, rollback, codes, *, stop):
    visits = 0
    rebind = inspect.unwrap(handles.restore_writer).__code__

    def trace(frame, event, arg):
        nonlocal visits
        if frame.f_code not in codes:
            return None
        if frame.f_code is rebind and kind != "native":
            if not isinstance(frame.f_locals["owner"], (Journal, ProjectionInputs)):
                return None
        if event == "line":
            visits += 1
            if visits == stop:
                raise KeyboardInterrupt("injected cancellation")
        return trace

    editor, moving = scene(kind)
    other = editor.get(2).geometry if kind == "native" else editor.pages[0].children[1]
    original = xml(editor)
    with editor.transaction() as parent:
        moving.translate(2, 0)
        before = xml(editor)
        owners = _writers(editor)
        if rollback:
            child = editor.begin_nested()
            moving.translate(3, 0)
            other.translate(1, 0)
            child.flush()
        previous = sys.gettrace()
        try:
            sys.settrace(trace)
            if rollback:
                child.rollback()
            else:
                with editor.begin_nested() as child:
                    moving.translate(3, 0)
                    other.translate(1, 0)
                    child.flush()
        except KeyboardInterrupt as exc:
            assert str(exc) == "injected cancellation" and visits == stop
        else:
            assert stop is None
        finally:
            sys.settrace(previous)
        if rollback and child.active:
            child.rollback()
        assert parent.active and editor.in_transaction and not editor.in_nested_transaction
        assert _writers(editor) == owners
        # A late cancellation can follow a completed merge. The two
        # observable versions must each be complete and reversible.
        value = x(moving)
        assert value == 14 if rollback else value in (14, 17)
        visible = xml(editor)
        assert (visible == before) == (value == 14)
        with editor.begin_nested() as retry:
            moving.translate(4, 0)
            retry.flush()
            assert x(moving) == value + 4
            retry.rollback()
        assert xml(editor) == visible
        # A checkpoint left on the child can lose the parent's next write
        # to a field that was first touched by that child.
        other.translate(7, 0)
        parent.flush()
        parent.rollback()
    assert x(other) == 52
    assert not editor.in_transaction and xml(editor) == original
    return visits


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("rollback", [True, False])
def test_cancellation_at_savepoint_boundaries_is_atomic_and_retryable(kind, rollback):
    each_interruption(_exercise, kind, rollback, _boundaries(kind))


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("where", ["before", "after"])
def test_cancelled_cleanup_of_a_dangling_child_still_releases_its_parent(kind, where, monkeypatch):
    editor, moving = scene(kind)
    with editor.transaction() as parent:
        moving.translate(2, 0)
        baseline = xml(editor)
        with pytest.raises(KeyboardInterrupt, match="cancel unwind"), editor.begin_nested() as mid:
            moving.translate(4, 0)
            child = editor.begin_nested()
            moving.translate(6, 0)
            child.flush()
            rollback = child.rollback

            def cancel():
                monkeypatch.setattr(child, "rollback", rollback)
                if where == "after":
                    rollback()
                raise KeyboardInterrupt("cancel unwind")

            monkeypatch.setattr(child, "rollback", cancel)
        assert not child.active and not mid.active and parent.active
        assert not editor.in_nested_transaction and xml(editor) == baseline
        moving.translate(8, 0)
    assert x(moving) == pytest.approx(22)


def _cancel_undo(handoff, *, stop):
    records = []
    journal = handles.UndoLog()
    journal.callback(records.append, 0)
    for i in (1, 3):
        child = handles.UndoLog()
        child.enlist(journal)
        child.callback(records.append, i)
        grandchild = handles.UndoLog()
        grandchild.enlist(child)
        grandchild.callback(records.append, i + 1)
    journal.callback(records.append, 5)
    active = journal

    def run():
        nonlocal active
        if handoff:
            active = journal.pop_all()
        else:
            journal.close()

    visits = interrupt(run, handles.__name__, stop)
    active.close()
    journal.close()
    assert records == [5, 4, 3, 2, 1, 0]
    return visits


@pytest.mark.parametrize("handoff", [False, True])
def test_a_cancelled_journal_handoff_or_drain_releases_each_inverse_once(handoff):
    each_interruption(_cancel_undo, handoff)
