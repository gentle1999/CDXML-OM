"""The registry, undo stack and native values must cross the same commit point."""

from __future__ import annotations

import inspect
import sys
from contextlib import ExitStack

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.core.ids.index import ElementIndex
from cdxml_om.core.registry.links import LinkIndex
from cdxml_om.layout.scene import savepoint


def _source():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="30 20"/><n id="2" p="60 20"/>'
        '<b id="3" B="1" E="2"/></fragment></page></CDXML>'
    )
    doc.get(1).geometry.translate(1, 2)
    return doc


def _edit(doc):
    with doc.transaction() as tx:
        doc.get(1).geometry.translate(5, 4)
        tx.flush()
        doc.rename_id(doc.get(2), 22)
        doc.get(22).position = (62, 29)
        doc.flush()
        doc.get(1).geometry.translate(3, 7)


def _instrument(doc, function, stop=None):
    """Locate cancellation sites by executing this Python version's normal path."""
    code = inspect.unwrap(function).__code__
    visits = []

    def interrupt(frame, event, arg):
        if frame.f_code is not code:
            return None
        if event == "line":
            visits.append(frame.f_lineno)
            if len(visits) == stop:
                raise KeyboardInterrupt
        return interrupt

    previous = sys.gettrace()
    try:
        sys.settrace(interrupt)
        _edit(doc)
    finally:
        sys.settrace(previous)
    return visits


@pytest.mark.parametrize(
    "function",
    [
        savepoint,
        GeometrySession.batch,
        ElementIndex.bind,
        ElementIndex.remove,
        LinkIndex.add_targets,
        LinkIndex._unlink,
    ],
)
def test_cancel_on_each_handoff_step_restores_or_finishes_the_whole_transaction(function):
    baseline = _source()
    before = baseline.to_string()
    completed = _source()
    steps = _instrument(completed, function)
    assert steps
    after = completed.to_string()
    assert before != after
    for step, line in enumerate(steps, 1):
        doc = _source()
        original = doc.get(2)
        with pytest.raises(KeyboardInterrupt):
            _instrument(doc, function, step)
        assert not doc.in_transaction, line
        accepted = doc.get(22) is original
        assert doc.layout_pending is not accepted, line
        assert doc.to_string() == (after if accepted else before), line
        assert doc.get(3).end is original, line
        assert [r.source for r in doc.references_to(original)] == [doc.get(3)], line
        with doc.transaction():
            doc.rename_id(original, 77)
        assert doc.get(77) is original and doc.get(3).end is original, line


def test_failed_registration_returns_ownership_to_the_child_even_after_handoff():
    class Reject(ExitStack):
        def callback(self, fn, *args, **kwargs):
            super().callback(fn, *args, **kwargs)
            raise KeyboardInterrupt

    seen = []
    with Reject() as parent:
        with pytest.raises(KeyboardInterrupt), savepoint(parent) as scope:
            scope.callback(seen.append, "undone")
        assert seen == ["undone"]
    assert seen == ["undone"]
