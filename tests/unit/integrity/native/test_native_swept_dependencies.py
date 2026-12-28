"""Incremental contact predictions must preserve the same ordered prefixes as flush."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.observation.native.test_native_pending_work import chain, check_output

from cdxml_om import Point2D
from cdxml_om.core.editing.links import LinkProjection
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.layout.schedule import Schedule


def _loading(size, warm, *, stepped=False):
    doc = chain(size, contact=35, warm=warm)
    for i in range(1, size):
        doc.get(i).geometry.translate(1, 2)
        if stepped:
            doc.flush()
    return doc


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("transaction", [True, False])
@pytest.mark.parametrize("size", [10, 64])
def test_one_new_vertex_keeps_the_existing_swept_index(monkeypatch, warm, transaction, size):
    doc = _loading(size, warm)
    middle = doc.get(size // 2)
    expected = _loading(size, warm, stepped=True)
    expected.get(size // 2).geometry.translate(1, 2)
    with doc.transaction() if transaction else nullcontext():
        assert doc.get(902).crossing_bonds == ()
        assert doc.layout_pending
        with monkeypatch.context() as hooks:
            calls = track(
                hooks,
                (Schedule, "moving_vertices"),
                (LogicalGeometry, "_project"),
                (LinkProjection, "incident"),
                (Solver, "_publish"),
            )
            middle.geometry.translate(1, 2)
            assert not calls
            assert doc.get(912).crossing_bonds == ()
            assert not calls[Schedule] and not calls[Solver]
            assert calls[LogicalGeometry] == calls[LinkProjection] == 1
            assert doc.layout_pending
            prior = calls.copy()
            assert doc.get(902).crossing_bonds == ()
            assert calls == prior
            assert not any(r.projection for r in doc._fields.layout.model.schedule._requests)
    assert check_output(doc) == check_output(expected)


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("preload", [True, False])
@pytest.mark.parametrize("enter", [True, False])
def test_prediction_uses_the_previous_vertex_even_if_a_later_drag_reverses_it(warm, preload, enter):
    def edit(stepped):
        doc = chain(8, contact=35, warm=warm)
        first, last = doc.get(1), doc.get(2)
        first.geometry.translate(0, 25)
        if stepped:
            doc.flush()
        last.geometry.translate(0, 25)
        if stepped:
            doc.flush()
        if preload:
            assert doc.get(902).crossing_bonds == ()
        # Applying -35 to the imported y=40 misses the stationary stroke.
        # The earlier +25 puts the translated horizontal edge at y=30.
        doc.geometry(first, last).translate(0, -35 if enter else -5)
        if stepped:
            doc.flush()
        return doc

    doc, expected = edit(False), edit(True)
    assert doc.get(902).crossing_bonds == ((doc.get(1002),) if enter else ())
    assert doc.layout_pending is not enter
    assert check_output(doc) == check_output(expected)


@pytest.mark.parametrize("flush", [True, False])
def test_reverting_an_extended_preview_restores_the_exact_prior_drivers(flush):
    doc = _loading(12, True)
    first, last = doc.get(1), doc.get(2)
    assert doc.get(902).crossing_bonds == ()
    with doc.transaction() as tx:
        doc.geometry(first, last).translate(0, -12)
        if flush:
            tx.flush()
        assert doc.get(902).crossing_bonds == (doc.get(1002),)
        tx.rollback()
    assert doc.layout_pending
    assert doc.get(902).crossing_bonds == ()
    assert first.position == Point2D(26, 42)
    assert check_output(doc) == check_output(_loading(12, True, stepped=True))
