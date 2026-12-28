"""Exercise interruption on both sides of the registry's journal handoff."""

import inspect
import sys

import pytest

from cdxml_om import CDXMLDocument, ObjectRegistry
from cdxml_om.core.ids import IdBatch, IdManager, IdRegistry

SOURCE = '<CDXML><page id="3"/></CDXML>'


def _record(doc, method, stop=None):
    code = inspect.unwrap(method).__code__
    visited = []
    previous = sys.gettrace()

    def trace(frame, event, arg):
        if frame.f_code is not code:
            return None
        if event == "line":
            visited.append(frame.f_lineno)
            if len(visited) == stop:
                raise KeyboardInterrupt
        return trace

    try:
        sys.settrace(trace)
        with doc.transaction():
            doc.get_or_create_font("A")
            doc.pages[0].graphics.create_many([{}, {}])
    finally:
        sys.settrace(previous)
    return visited


@pytest.mark.parametrize(
    ("owner", "name"),
    [
        (IdBatch, "commit"),
        (IdRegistry, "__cdxml_register__"),
        (IdRegistry, "publish"),
        (ObjectRegistry, "__cdxml_set_transaction__"),
        (ObjectRegistry, "__cdxml_savepoint__"),
        (ObjectRegistry, "__cdxml_indexing__"),
        (IdManager, "reserve"),
    ],
)
def test_cancellation_rolls_back_every_namespace_and_the_next_claim(owner, name):
    method = getattr(owner, name)
    sites = _record(CDXMLDocument.from_string(SOURCE), method)
    assert sites
    for step, line in enumerate(sites, 1):
        doc = CDXMLDocument.from_string(SOURCE)
        initial = doc.to_string()
        with pytest.raises(KeyboardInterrupt):
            _record(doc, method, step)
        assert not doc.in_transaction and doc.objects.transaction is None, line
        assert doc.to_string() == initial, line
        assert not doc.fonts and not doc.graphics and not doc.objects.ids._local, line
        assert doc.objects.ids.document.next_available() == 1, line
        with doc.transaction():
            assert doc.get_or_create_font("B").id == 1, line
            assert doc.pages[0].graphics.create().id == 1, line
        assert doc.get(1) is doc.graphics[0] and doc.fonts[0].id == 1, line
