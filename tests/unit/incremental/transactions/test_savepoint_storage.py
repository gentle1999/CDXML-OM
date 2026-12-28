"""Savepoint costs follow retained writes. Empty and rejected siblings leave no logs."""

import gc
from contextlib import ExitStack, contextmanager, nullcontext
from weakref import ref

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml

from cdxml_om import CDXMLDocument
from cdxml_om.canvas.adapters import revisions
from cdxml_om.core.handles import UndoLog
from cdxml_om.core.registry import versions


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("case", ["empty", "rollback", "discarded", "read"])
def test_released_empty_or_aborted_siblings_do_not_accumulate_logs(kind, case, monkeypatch):
    editor, moving = scene(kind)
    initial = xml(editor)
    children = []
    initialize = UndoLog.__init__

    def remember(log, *args, **kwargs):
        initialize(log, *args, **kwargs)
        children.append(ref(log))

    def reject_copy(*args, **kwargs):
        pytest.fail("a savepoint cannot branch the XML tree")

    with editor.transaction() as root:
        moving.translate(2, 0)
        root.flush()
        if case == "read":
            # A first native render can populate a reversible page plan.
            # Repeated requests for that same plan must retain nothing.
            editor.to_svg()
        with monkeypatch.context() as patch:
            patch.setattr(UndoLog, "__init__", remember)
            patch.setattr(versions, "deepcopy", reject_copy)
            for _ in range(16):
                with editor.begin_nested() as point:
                    if case == "discarded":
                        moving.translate(5, 1)
                        point.flush()
                    if case == "read":
                        point.flush()
                        editor.to_svg()
                    if case in ("rollback", "discarded"):
                        point.rollback()
            gc.collect()
            assert children and all(key() is None for key in children)
        assert x(moving) == pytest.approx(14)
        root.rollback()
    assert xml(editor) == initial


@pytest.mark.parametrize("kind", ["new", "imported"])
@pytest.mark.parametrize("nested", [False, True])
def test_discarded_readers_leave_at_most_one_loan_per_transaction(kind, nested, monkeypatch):
    editor, moving = scene(kind)
    original = xml(editor)
    loans = []

    class Tracked(revisions._Borrow):
        def __init__(self, document):
            super().__init__(document)
            loans.append(ref(self))

    monkeypatch.setattr(revisions, "_Borrow", Tracked)
    with editor.transaction() as root:
        moving.translate(3, 2)
        for _ in range(12):
            with editor.begin_nested() if nested else nullcontext():
                editor.flush()
                editor.to_cdxml()
                editor.to_svg()
        gc.collect()
        assert loans and sum(key() is not None for key in loans) <= 1
        root.rollback()
    gc.collect()
    assert all(key() is None for key in loans)
    assert xml(editor) == original


@pytest.mark.parametrize("kind", ["new", "imported"])
@pytest.mark.parametrize("outcome", ["commit", "rollback"])
def test_read_only_descendants_leave_the_parents_live_reader_intact(kind, outcome, monkeypatch):
    editor, moving = scene(kind)

    def reject_branch(*args, **kwargs):
        pytest.fail("an unchanged reader was needlessly detached by a child")

    with editor.transaction() as root:
        moving.translate(4, 2)
        held = root.flush()
        before = xml(held), held.to_svg()
        with monkeypatch.context() as patch:
            patch.setattr(CDXMLDocument, "_from_owned_tree", reject_branch)
            with editor.begin_nested() as child:
                with editor.begin_nested() as leaf:
                    assert leaf.flush() is held
                    assert (xml(editor), editor.to_svg()) == before
                getattr(child, outcome)()
            assert root.flush() is held
            assert (xml(held), held.to_svg()) == before
        root.rollback()
    assert (xml(held), held.to_svg()) == before
    assert xml(editor) != before[0]


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
def test_empty_intermediate_level_forwards_its_only_changed_descendant(kind):
    editor, moving = scene(kind)
    initial = xml(editor)
    with editor.transaction() as root:
        with editor.begin_nested(), editor.begin_nested():
            with editor.begin_nested() as leaf:
                moving.translate(5, 3)
                issued = leaf.flush()
                if kind == "native":
                    issued = editor.copy()
        assert x(moving) == pytest.approx(17)
        current = xml(editor)
        root.rollback()
    assert xml(editor) == initial
    assert xml(issued) == current != initial


@pytest.mark.parametrize("parent_type", [UndoLog, ExitStack])
@pytest.mark.parametrize("method", ["empty", "callback", "push", "enter_context", "changed"])
def test_only_a_changed_deferred_log_is_retained_after_transfer(parent_type, method):
    actions = []
    child = UndoLog()
    child.callback(actions.append, "setup")
    child.defer()

    @contextmanager
    def context():
        yield
        actions.append("edit")

    if method == "callback":
        child.callback(actions.append, "edit")
    elif method == "push":
        child.push(lambda *_: actions.append("edit"))
    elif method == "enter_context":
        child.enter_context(context())
    elif method == "changed":
        child.changed()
    with parent_type() as parent:
        child.pop_all().enlist(parent)
        assert actions == []
    if method == "empty":
        assert actions == []
    elif method == "changed":
        assert actions == ["setup"]
    else:
        assert actions == ["edit", "setup"]
