"""Sparse previews remember whether an edit spans one step or the full run."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.incremental.native.test_control_series import _doc, _edits, _view

from cdxml_om.geometry.operations.controls.molecules import AtomControls
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.followers import labels
from cdxml_om.layout.logical import LogicalGeometry


def _observe(doc):
    pos = doc.get(1).position
    assert pos == doc.get(3).geometry.tail
    return pos, doc.get(1).xyz


@pytest.mark.parametrize("mode", ["translate", "position", "endpoint"])
@pytest.mark.parametrize("n", [1, 10])
@pytest.mark.parametrize("transaction", [True, False])
def test_one_projection_per_observed_revision_and_one_final_placement(
    mode, n, transaction, monkeypatch
):
    actual, expected = _doc(), _doc()
    snapshots = []
    for _ in range(4):
        # Repeat the same endpoint to make the final individual step a no-op.
        # Only its enclosing history still owns a non-zero displacement.
        _edits(expected, mode, steps=n, flush=True)
        snapshots.append(_observe(expected))
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (LogicalGeometry, "_project"),
            (AtomControls, "project" if mode == "translate" else "place"),
            (Solver, "_publish"),
            (Network, "__init__"),
            (labels, "terminal_offset"),
        )
        with actual.transaction() if transaction else nullcontext():
            for i, state in enumerate(snapshots, 1):
                _edits(actual, mode, steps=n)
                assert _observe(actual) == _observe(actual) == state
                assert calls[LogicalGeometry] == calls[AtomControls] == i
                assert calls[Solver] == calls[Network] == calls[labels] == 0
                assert actual.layout_pending
        actual.flush()
        # The only unobserved controller is the other end of the bond.
        assert calls[LogicalGeometry] == 4 and calls[AtomControls] == 5
        assert calls[Solver] == calls[Network] == calls[labels] == 1
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mode", ["translate", "position", "endpoint"])
@pytest.mark.parametrize("boundary", ["turn", "label", "depth", "width", "reverse", "return"])
@pytest.mark.parametrize("transaction", [True, False])
def test_a_later_barrier_cannot_replay_a_whole_delta_as_the_last_step(mode, boundary, transaction):
    def trial(step):
        doc = _doc("fragment")
        with doc.transaction() if transaction else nullcontext():
            _edits(doc, mode, steps=4, flush=step)
            first = _observe(doc)
            _edits(doc, mode, steps=6, flush=step)
            second = _observe(doc)
            if boundary == "turn":
                doc.get(3).parent.geometry.rotate(17, origin=(33, 47))
            elif boundary == "label":
                doc.get(4).position = (22, 33)
            elif boundary == "depth":
                doc.get(1).xyz = (15, 23, 71)
            elif boundary == "width":
                doc.get(3).line_width = 2.5
            elif boundary == "reverse":
                doc.get(1).geometry.translate(-2.5, -3)
            else:
                doc.get(1).geometry.position = (18, 40)
            if step:
                doc.flush()
            _edits(doc, mode, steps=3, flush=step)
            last = _observe(doc)
        doc.flush()
        doc.clear_geometry_cache()
        return first, second, last, _view(doc)

    assert trial(False) == trial(True)


@pytest.mark.parametrize("mode", ["translate", "position", "endpoint"])
@pytest.mark.parametrize("outer", [False, True])
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("flush", [True, False])
def test_parent_checkpoint_survives_a_child_that_stages_a_longer_series(
    mode, outer, nested, flush, monkeypatch
):
    actual, expected = _doc(), _doc()
    _edits(actual, mode, steps=4)
    _edits(expected, mode, steps=4, flush=True)
    preexisting = _observe(actual)
    assert preexisting == _observe(expected)
    schedule = actual._fields.layout.model.schedule

    def snapshot():
        return tuple((r, r.projection) for r in schedule.take(None).requests)

    def restored(reading, before):
        with monkeypatch.context() as hooks:
            calls = track(hooks, (LogicalGeometry, "_project"), (Solver, "_publish"))
            assert _observe(actual) == reading
            assert not calls and snapshot() == before

    original = snapshot()
    root = actual.begin()
    _edits(actual, mode, steps=5)
    prior = _observe(actual)
    parent = snapshot()
    nested_tx = actual.begin_nested()
    _edits(actual, mode, steps=6)
    assert _observe(actual) != prior
    if flush:
        nested_tx.flush()
        assert not actual.layout_pending
    if nested:
        nested_tx.commit()
    else:
        nested_tx.rollback()
        restored(prior, parent)
    if outer:
        root.commit()
        _edits(expected, mode, steps=5, flush=True)
        if nested:
            _edits(expected, mode, steps=6, flush=True)
    else:
        root.rollback()
        restored(preexisting, original)
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mode", ["translate", "position", "endpoint"])
@pytest.mark.parametrize("frame", ["crop", "fragment"])
def test_cold_point_trials_do_not_measure_their_enclosing_manual_frame(mode, frame, monkeypatch):
    actual, expected = _doc(frame), _doc(frame)
    _edits(expected, mode, steps=8, flush=True)
    reference = _observe(expected)
    _edits(actual, mode, steps=8)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (LogicalGeometry, "_project"),
            (PagePlan, "_compute"),
            (Solver, "_publish"),
            (Network, "__init__"),
        )
        assert _observe(actual) == reference
        assert calls[LogicalGeometry] == 1
        assert calls[Network] == calls[Solver] == calls[PagePlan] == 0
        assert actual.layout_pending
        actual.flush()
        assert calls[Solver] == 1
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mode", ["drag", "head", "tail", "anchor"])
@pytest.mark.parametrize("order", ["before", "after"])
@pytest.mark.parametrize("transaction", [True, False])
def test_absolute_and_relative_points_share_the_last_pen_revision(
    mode, order, transaction, monkeypatch
):
    def edit(doc, *, step):
        def flush():
            if step:
                doc.flush()

        reads = []
        a, b, bond = map(doc.get, (1, 2, 3))
        for i in range(12):
            if order == "before":
                bond.line_width = 1 + i / 8
                flush()
            a.geometry.translate(0.125, 0.25)
            flush()
            target = (16 + i / 8, 41 - i / 4)
            if mode == "drag":
                b.geometry.translate(0.125, -0.25)
            elif mode == "head":
                bond.geometry.head = (42 + i / 4, 31 - i / 8)
            elif mode == "tail":
                bond.geometry.tail = target
            else:
                a.geometry.position = target
            flush()
            bond.bold_width = 2 + i / 8
            flush()
            if order == "after":
                bond.line_width = 1 + i / 8
                flush()
            a.geometry.translate(0.25, 0.5)
            flush()
            if i in (2, 6, 11):
                reads.append(_observe(doc))
        return reads

    actual, expected = _doc(), _doc()
    observed = edit(expected, step=True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (LogicalGeometry, "_project"),
            (Solver, "_publish"),
            (Network, "__init__"),
            (labels, "terminal_offset"),
        )
        with actual.transaction() if transaction else nullcontext():
            assert edit(actual, step=False) == observed
            assert calls[LogicalGeometry] == 3
            assert calls[Network] == calls[Solver] == calls[labels] == 0
        actual.flush()
        assert calls[Solver] == calls[Network] == calls[labels] == 1
    assert _view(actual) == _view(expected)
