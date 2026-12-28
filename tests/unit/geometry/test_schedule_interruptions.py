"""A cancelled batch must leave exactly the earlier, still readable queue."""

import inspect
import sys
from types import CodeType

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.layout.schedule.history import ControlHistory, discard_request
from cdxml_om.layout.schedule.queue import Schedule


def _source():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="30 20"/><n id="2" p="60 20"/>'
        '<b id="3" B="1" E="2"/></fragment><t id="4" p="90 90"><s>A</s></t></page></CDXML>'
    )
    doc.get(1).geometry.rotate(15, origin=(0, 0))
    doc.get(4).geometry.scale(1.5, origin=(0, 0), scale_strokes=True)
    doc.get(2).position = (61, 20)
    return doc


def _indexes(schedule):
    history = schedule._history
    return (
        schedule.take(None).requests,
        {owner: dict(row) for owner, row in schedule._inputs.items()},
        {key: tuple(row) for key, row in history._writers.items()},
        *(
            {owner: set(row) for owner, row in index.items()}
            for index in (
                schedule._strokes,
                schedule._marker_requests,
                schedule._inside,
                schedule._direct,
                history._point_trials,
                history._ordered,
                history._barriers,
                history._staged,
            )
        ),
    )


def _exercise(doc, watched, stop=None):
    """Exercise each executed source line, distinguishing old and new requests."""
    visits = {}

    def interrupt(frame, event, arg):
        if frame.f_code not in watched:
            return None
        if event == "line":
            site = frame.f_code.co_qualname, frame.f_lineno, frame.f_locals.get("retain")
            visits[site] = None
            if site == stop:
                raise KeyboardInterrupt
        return interrupt

    previous = sys.gettrace()
    try:
        sys.settrace(interrupt)
        with doc.transaction() as tx:
            doc.get(1).geometry.rotate(-30, origin=(1, 2))
            doc.get(4).geometry.scale(1.25, origin=(2, 1), scale_strokes=True)
            tx.flush()
            doc.rename_id(doc.get(2), 22)
            doc.get(22).position = (62, 29)
            doc.flush()
            doc.get(1).geometry.translate(3, 7)
    finally:
        sys.settrace(previous)
    return visits


@pytest.mark.parametrize(
    "functions",
    [
        (Schedule.isolate, Schedule._end_isolation),
        (Schedule.append, Schedule._index, ControlHistory.append),
        (Schedule.release, Schedule._remove, ControlHistory.remove, discard_request),
    ],
    ids=["isolation", "register", "release"],
)
def test_interrupted_scheduler_restores_every_prior_writer_exactly_once(functions):
    watched = {inspect.unwrap(fn).__code__ for fn in functions}
    watched.update(
        code
        for fn in tuple(watched)
        for code in fn.co_consts
        if isinstance(code, CodeType) and code.co_name == "commit"
    )
    expected = _source().to_string()
    sites = _exercise(_source(), watched)
    assert sites
    for site in sites:
        doc = _source()
        atom = doc.get(2)
        schedule = doc._fields.layout.model.schedule
        before = _indexes(schedule)
        with pytest.raises(KeyboardInterrupt):
            _exercise(doc, watched, site)
        assert not doc.in_transaction and doc.layout_pending, site
        assert schedule._undo is schedule._cutoff is None and not schedule._suspended, site
        assert _indexes(schedule) == before, site
        assert doc.get(2) is atom and doc.get(3).end is atom, site
        assert doc.to_string() == expected, site
        with doc.transaction():
            doc.rename_id(atom, 77)
        assert doc.get(77) is atom and doc.get(3).end is atom, site
