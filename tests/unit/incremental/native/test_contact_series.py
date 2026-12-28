"""A crossing query consumes swept vertex extents without staging controls."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.incremental.native.test_control_series import _doc, _edits, _view

from cdxml_om import CDXMLDocument, Point2D, Point3D
from cdxml_om.geometry.operations.controls.molecules import AtomControls
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry


def _contact(x):
    stationary = f'<n id="7" p="{x} 5"/><n id="8" p="{x} 115"/><b id="9" B="7" E="8" Z="1"/>'
    source = _doc().to_string().replace("</fragment>", stationary + "</fragment>")
    return CDXMLDocument.from_string(source)


def _crossing(doc):
    return tuple(b.id for b in doc.get(9).crossing_bonds)


@pytest.mark.parametrize("mode", ["position", "translate", "endpoint", "field"])
@pytest.mark.parametrize("near", [True, False])
@pytest.mark.parametrize("transaction", [False, True])
def test_reading_a_stationary_bond_keeps_just_the_moving_endpoints(
    mode, near, transaction, monkeypatch
):
    x = 27 if near else 170
    expected, actual = _contact(x), _contact(x)
    _edits(expected, mode, steps=12, flush=True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (LogicalGeometry, "_project"),
            (AtomControls, "project"),
            (Network, "__init__"),
            (Solver, "_publish"),
        )
        with actual.transaction() if transaction else nullcontext():
            _edits(actual, mode, steps=12)
            assert _crossing(actual) == _crossing(actual) == ((3,) if near else ())
            assert actual.layout_pending is not near
            assert calls[LogicalGeometry] == 0
            assert calls[AtomControls] == (2 if near and mode != "field" else 0)
            assert calls[Network] == calls[Solver] == int(near)
            schedule = actual._fields.layout.model.schedule
            assert not any(r.projection for r in schedule.take(None).requests)
        actual.flush()
        assert calls[Solver] == 1
    assert _view(actual) == _view(expected)


def test_a_later_relative_motion_can_recover_both_staged_spatial_axes():
    # Applying the extra shift to the imported x=18 would miss the crossing.
    actual, expected = _contact(120), _contact(120)
    for doc, step in ((actual, False), (expected, True)):
        _edits(doc, "translate", steps=16, flush=step)
        assert _crossing(doc) == () and doc.layout_pending is not step
        doc.get(1).geometry.translate(100, 1)
        if step:
            doc.flush()
        assert _crossing(doc) == (3,) and not doc.layout_pending
        assert doc.get(1).position == Point2D(122, 49)
        assert doc.get(1).xyz == Point3D(111, 21, 42)
    assert _view(actual) == _view(expected)


def test_a_transient_contact_retains_the_full_swept_extent(monkeypatch):
    def edit(doc, step):
        for x in (20, 130, 33):
            doc.get(1).geometry.position = (x, 40)
            if step:
                doc.flush()

    actual, expected = _contact(120), _contact(120)
    edit(expected, True)
    edit(actual, False)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "_project"), (Solver, "_publish"))
        # The middle writer entered the query region. Even though the final
        # stroke left it again, this read must resolve the affected branch.
        assert _crossing(actual) == () and not actual.layout_pending
        assert calls[LogicalGeometry] == 0 and calls[Solver] == 1
    assert _view(actual) == _view(expected)
