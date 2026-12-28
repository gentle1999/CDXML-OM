"""Cancellation of a trial or publication must return the parent's read view."""

import inspect
import sys

import pytest
from tests.unit.incremental.native.test_control_series import _doc, _edits, _view
from tests.unit.integrity.transactions.interruption import each_interruption

from cdxml_om.core import handles
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.layout.scene import Scene
from cdxml_om.layout.scene.inheritance import InheritanceIndex
from cdxml_om.layout.schedule import Schedule


def _candidate(doc, codes, stop, *, membership):
    visits = 0

    def trace(frame, event, arg):
        nonlocal visits
        if frame.f_code not in codes:
            return None
        if event == "line":
            visits += 1
            if visits == stop:
                raise KeyboardInterrupt("candidate interrupted")
        return trace

    solver = doc._fields.layout.model.solver
    previous = sys.gettrace()
    try:
        with doc.begin_nested():
            try:
                sys.settrace(trace)
                if membership:
                    group = doc.group(doc.get(3).parent)
                    doc.get(4).position = (18, 21)
                doc.get(3).line_width = 2
                _edits(doc, "translate", steps=2)
                assert doc.get(1).position
                doc.flush()
                if membership:
                    doc.ungroup(group)
                doc.clear_geometry_cache()
                with solver.metadata_owner(native=False):
                    assert doc.get(1).position
            finally:
                sys.settrace(previous)
    except KeyboardInterrupt as error:
        assert str(error) == "candidate interrupted" and stop == visits
    else:
        assert stop is None
    return visits


def _indexes(scene):
    index = scene.restrictions
    return (
        {key: row.copy() for key, row in scene._followers.items()},
        {key: dict(counts) for key, counts in index._counts.items()},
        {key: row.copy() for key, row in index._rules.items()},
        index._paths.copy(),
    )


def _exercise(codes, expected, membership, *, stop):
    doc = _doc()
    model = doc._fields.layout.model
    with doc.transaction() as parent:
        _edits(doc, "translate", steps=2)
        if membership:
            doc.get(3).line_width = 1.25
            doc.flush()
        before = _indexes(model.scene)
        prior = doc.geometry_version
        visits = _candidate(doc, codes, stop, membership=membership)
        assert parent.active and not doc.in_nested_transaction
        assert not model.reading and model._prior is None
        assert model.schedule._placements is None
        assert model.solver.native_metadata and model.solver.proposed is None
        if stop is not None:
            assert doc.geometry_version == prior and doc.layout_pending is not membership
            assert _indexes(model.scene) == before
            assert (doc.to_string(), doc.to_svg(strict=True)) == expected
    return visits


def _operations(scope):
    if scope == "views":
        return LogicalGeometry.published, LogicalGeometry._placement, LogicalGeometry._project
    if scope == "candidate":
        return Schedule.publishing, Solver.metadata_owner, Solver._parameter, handles.restore_writer
    if scope == "solve":
        return LogicalGeometry.resolve, LogicalGeometry.apply, LogicalGeometry._joint
    if scope == "writers":
        return Schedule.stage, Schedule.release, Schedule._remove
    return (
        Scene._put,
        Scene._unlink,
        InheritanceIndex._changing,
        InheritanceIndex._count,
        InheritanceIndex.replace,
        InheritanceIndex._move,
    )


@pytest.mark.parametrize("scope", ["views", "candidate", "solve", "writers", "indexes", "group"])
def test_cancellation_during_a_child_solve_releases_the_entire_candidate(scope):
    expected = _doc()
    _edits(expected, "translate", steps=2, flush=True)
    if scope == "group":
        expected.get(3).line_width = 1.25
    xml, (svg,) = _view(expected)
    codes = {inspect.unwrap(fn).__code__ for fn in _operations(scope)}
    each_interruption(_exercise, codes, (xml, svg), scope == "group")
