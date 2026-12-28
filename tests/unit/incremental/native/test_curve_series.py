"""A curve gesture owns the complete point tuple and preserves authored depths."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.incremental.native.test_control_series import _view

from cdxml_om import CDXMLDocument, Point2D, Point3D
from cdxml_om.geometry.operations.controls import CurveControls
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry


def _curve(kind):
    flat = ' CurvePoints="5 18 10 10 15 12 40 30 45 45 50 60"' if kind != "3d" else ""
    depth = ' CurvePoints3D="5 18 1 10 10 2 15 12 3 40 30 4 45 45 5 50 60 6"'
    spatial = depth if kind in ("3d", "both") else ""
    frame = ' BoundingBox="7 8 50 56"' if kind == "frame" else ""
    return CDXMLDocument.from_string(
        f'<CDXML><page><group><curve id="5"{flat}{spatial}{frame}/></group></page></CDXML>'
    )


def _path(i):
    coords = ((5, 18), (10, 10), (15 + i / 8, 12), (40 + i / 4, 30), (45, 45), (50, 60))
    return tuple(Point2D(x, y) for x, y in coords)


@pytest.mark.parametrize("kind", ["2d", "3d", "both"])
@pytest.mark.parametrize("read", [False, True])
@pytest.mark.parametrize("transaction", [False, True])
def test_one_curve_candidate_per_path_and_pen(kind, read, transaction, monkeypatch):
    actual, expected = _curve(kind), _curve(kind)

    def edit(doc, step):
        curve = doc.get(5)
        for i in range(1, 9):
            curve.geometry.points = _path(i)
            if step:
                doc.flush()
            curve.line_width = 1 + i / 8
            if step:
                doc.flush()
            if read and i in (4, 8):
                assert curve.geometry.points == _path(i)
                assert curve.geometry.points == _path(i)

    edit(expected, True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (CurveControls, "set_points"),
            (LogicalGeometry, "_project"),
            (Solver, "_publish"),
        )
        with actual.transaction() if transaction else nullcontext():
            edit(actual, False)
            assert calls[Solver] == 0
        actual.flush()
        assert calls[LogicalGeometry] == (2 if read else 0)
        assert calls[CurveControls] == (2 if read else 1)
        assert calls[Solver] == 1
    item = actual.get(5)
    assert (item.curve_points is None) == (kind == "3d")
    if kind != "2d":
        assert tuple(p.z for p in item.curve_points_3d) == (1, 2, 3, 4, 5, 6)
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("kind", ["3d", "both", "frame"])
def test_a_new_depth_source_or_residual_frame_keeps_its_order(kind):
    def run(step):
        doc = _curve(kind)
        item = doc.get(5)
        for i in range(1, 7):
            item.geometry.points = _path(i)
            if step:
                doc.flush()
            if kind == "frame":
                item.line_width = 1 + i
            else:
                item.curve_points_3d = tuple(
                    Point3D(p.x, p.y, 10 * i + k) for k, p in enumerate(_path(0))
                )
            if step:
                doc.flush()
        item.geometry.points = _path(8)
        doc.flush()
        if kind != "frame":
            assert tuple(p.z for p in item.curve_points_3d) == tuple(range(60, 66))
        return _view(doc)

    assert run(False) == run(True)


@pytest.mark.parametrize("first", ["width", "path", "bold"])
def test_new_curve_fields_follow_the_first_writer_across_control_kinds(first, monkeypatch):
    def edit(doc, step):
        curve = doc.get(5)
        order = dict.fromkeys((first, "width", "path", "bold"))
        for i in range(3):
            for item in order:
                if item == "width":
                    curve.line_width = 1 + i / 2
                elif item == "bold":
                    curve.bold_width = 2 + i / 4
                else:
                    curve.curve_points = _path(i)
                if step:
                    doc.flush()
        doc.flush()

    expected, actual = _curve("3d"), _curve("3d")
    edit(expected, True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        edit(actual, False)
        assert calls[Solver] == 1
    assert _view(actual) == _view(expected)
