"""An interrupt at the end of a savepoint cannot poison the next transaction."""

from __future__ import annotations

import inspect
import sys

import pytest

from cdxml_om import CDXMLDocument, ObjectRegistry
from cdxml_om.core.ids import IdManager

SOURCE = '<CDXML><page id="1"><fragment id="2"/></page></CDXML>'


def apply(doc, fn, interrupt=None):
    code = inspect.unwrap(fn).__code__
    visited = []
    original = sys.gettrace()

    def trace(frame, event, arg):
        if frame.f_code is not code:
            return None
        if event == "line":
            visited.append(frame.f_lineno)
            if len(visited) == interrupt:
                raise KeyboardInterrupt
        return trace

    with doc.transaction():
        try:
            sys.settrace(trace)
            doc.get(2).nodes.create_many([{}, {}])
        finally:
            sys.settrace(original)
    return visited


@pytest.mark.parametrize("fn", [ObjectRegistry.recording, IdManager.commit])
def test_cancel_at_each_step_of_a_batch_then_rollback_a_direct_reservation(fn):
    lines = apply(CDXMLDocument.from_string(SOURCE), fn)
    assert lines
    for index, line in enumerate(lines, 1):
        doc = CDXMLDocument.from_string(SOURCE)
        initial = doc.to_string()
        with pytest.raises(KeyboardInterrupt):
            apply(doc, fn, index)
        assert not doc.in_transaction and doc.to_string() == initial, line
        ids = doc.objects.ids.document
        assert ids.next_available() == 3, line
        with doc.transaction() as tx:
            ids.reserve(3)
            assert ids.allocate() == 4
            tx.rollback()
        assert ids.next_available() == 3, line
        assert [node.id for node in doc.get(2).nodes.create_many([{}, {}])] == [3, 4], line
