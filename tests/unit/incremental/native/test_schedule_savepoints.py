"""A child can accept or discard a sparse solve without committing its parent."""

from collections import Counter
from itertools import product

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.layout.engine import Solver


def _doc():
    return CDXMLDocument.from_string(
        '<CDXML><page id="20">'
        '<fragment><n id="1" p="10.00 20"/><n id="2" p="30 20"/><b id="3" B="1" E="2"/></fragment>'
        '<t id="4" p="17 12"><s size="9">ABC</s></t>'
        '</page><page id="21">'
        '<fragment><n id="5" p="15 60"/><n id="6" p="45 60"/><b id="7" B="5" E="6"/></fragment>'
        '<group id="8"><arrow Visible="no" Head3D="30 10 0" Tail3D="4 2 0"/></group>'
        "</page></CDXML>"
    )


def _result(doc):
    xml = doc.to_string()
    return xml, doc.to_svg(page=1), doc.to_svg(page=2)


def _pending(doc):
    return tuple(doc._fields.layout.model.schedule.take(None).requests)


def _edit(doc, value):
    doc.get(1).geometry.position = (value, 20)
    doc.get(4).runs[0].size = value
    doc.get(5).position = (value, 60)


@pytest.mark.parametrize("child,middle,outer", tuple(product((False, True), repeat=3)))
@pytest.mark.parametrize("read", ["none", "first", "second", "both", "control"])
def test_nested_scope_owns_only_its_writer_and_its_reversible_measurements(
    read, child, middle, outer
):
    actual, expected = _doc(), _doc()
    _edit(actual, 16)
    _edit(expected, 16)
    pending = _pending(actual)
    root = actual.begin()
    _edit(actual, 17)
    parent = actual.begin_nested()
    _edit(actual, 18)
    at_parent = _pending(actual)
    tx = actual.begin_nested()
    _edit(actual, 19)
    if read == "first":
        actual.to_svg(page=1)
    elif read == "second":
        actual.to_svg(page=2)
    elif read == "both":
        tx.flush()
    elif read == "control":
        assert actual.get(1).position == Point2D(19, 20)
    if child:
        tx.commit()
    else:
        tx.rollback()
        assert _pending(actual) == at_parent
    if middle:
        parent.commit()
    else:
        parent.rollback()
    if outer:
        root.commit()
        _edit(expected, 17)
        if middle:
            _edit(expected, 18)
            if child:
                _edit(expected, 19)
    else:
        root.rollback()
        assert _pending(actual) == pending
    assert not actual.in_transaction
    assert _result(actual) == _result(expected)


def test_nested_writer_cannot_modify_an_already_suspended_parent_request(monkeypatch):
    actual, expected = _doc(), _doc()
    a, b = actual.get(1), actual.get(5)
    count = Counter()
    publish = Solver._publish

    def invoke(*args, **kwargs):
        count["published"] += 1
        return publish(*args, **kwargs)

    monkeypatch.setattr(Solver, "_publish", invoke)
    with actual.transaction():
        b.position = (14, 61)
        a.position = (11, 21)
        with actual.begin_nested():
            assert not count
            assert a.position == Point2D(11, 21)
            assert count["published"] == 1
        assert count["published"] == 1 and actual.layout_pending
        a.position = (12, 22)
        assert a.position == Point2D(12, 22)
        assert count["published"] == 2 and actual.layout_pending
    assert count["published"] == 3
    expected.get(5).position = (14, 61)
    expected.get(1).position = (12, 22)
    assert _result(actual) == _result(expected)


@pytest.mark.parametrize("read", ["page", "control", "all"])
def test_parent_recovers_its_unflushed_writes_after_child_rejection(read):
    actual, expected = _doc(), _doc()
    with actual.transaction():
        _edit(actual, 17)
        pending = _pending(actual)
        with pytest.raises(MutationError):
            with actual.begin_nested() as tx:
                _edit(actual, 18)
                if read == "page":
                    actual.to_svg(page=2)
                if read == "control":
                    assert actual.get(5).position == Point2D(18, 60)
                if read == "all":
                    tx.flush()
                actual.get(8).geometry.rotate(20)
                tx.flush()
        assert _pending(actual) == pending
        actual.get(1).position = (42, 18)
    _edit(expected, 17)
    expected.get(1).position = (42, 18)
    assert _result(actual) == _result(expected)


def test_interruption_unwinding_a_failed_savepoint_restores_the_outer_writer(monkeypatch):
    actual, expected = _doc(), _doc()
    with actual.transaction():
        _edit(actual, 17)
        _edit(expected, 17)
        pending = _pending(actual)
        schedule = actual._fields.layout.model.schedule
        outer, cutoff = schedule._undo, schedule._cutoff
        close = schedule._end_isolation
        interrupt = True

        def close_once(*args):
            nonlocal interrupt
            if interrupt:
                interrupt = False
                raise KeyboardInterrupt
            close(*args)

        with monkeypatch.context() as hooks:
            hooks.setattr(schedule, "_end_isolation", close_once)
            with pytest.raises(KeyboardInterrupt):
                with actual.begin_nested():
                    _edit(actual, 18)
                    actual.to_svg(page=2)
                    raise RuntimeError("discard this savepoint")
        assert schedule._undo is outer and schedule._cutoff == cutoff
        assert _pending(actual) == pending
        actual.get(5).position = (12, 3)
        expected.get(5).position = (12, 3)
    assert _result(actual) == _result(expected)
