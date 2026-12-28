"""Count real projection, graph, caption and frame work on interleaved controls."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.geometry.operations.controls.molecules import AtomControls
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.engine.frames import Frame
from cdxml_om.layout.followers import labels
from cdxml_om.layout.logical import LogicalGeometry


def _doc(frame="", label=True, *, extra=""):
    box = ' BoundingBox="0 0 180 125"'
    caption = '<t id="4" p="16 41"><s size="10">O</s></t>' if label else ""
    return CDXMLDocument.from_string(
        f"<CDXML{box if frame == 'crop' else ''}><page><group>"
        f"<fragment{box if frame == 'fragment' else ''}>"
        f'<n id="1" p="18.000, 40" Element="8" xyz="7 12 42">{caption}</n>'
        '<n id="2" p="47 40"/><b id="3" B="1" E="2"/></fragment></group>'
        f"{extra}</page></CDXML>"
    )


def _edits(doc, mode, *, steps=16, flush=False):
    a, b, bond = map(doc.get, (1, 2, 3))
    for i in range(steps):
        one = (13 + i / 8, 23 + i / 4)
        other = (44 + i / 2, 19 - i / 8)
        if mode == "translate":
            a.geometry.translate(0.25, 0.5)
        elif mode == "endpoint":
            bond.geometry.tail = one
        elif mode == "field":
            a.position = one
        else:
            a.geometry.position = one
        if flush:
            doc.flush()
        if mode == "translate":
            b.geometry.translate(1, -0.5)
        elif mode == "field":
            b.position = other
        else:
            b.geometry.position = other
        if flush:
            doc.flush()


def _view(doc):
    xml = doc.to_string()
    rendered = tuple(doc.to_svg(strict=True, page=i + 1) for i in range(len(doc.pages)))
    reopened = CDXMLDocument.from_string(xml)
    assert (
        tuple(reopened.to_svg(strict=True, page=i + 1) for i in range(len(doc.pages))) == rendered
    )
    return xml, rendered


@pytest.mark.parametrize("mode", ["position", "endpoint", "field", "translate"])
@pytest.mark.parametrize("frame", ["", "fragment", "crop"])
@pytest.mark.parametrize("transaction", [False, True])
def test_connected_writers_solve_their_shared_ink_once(mode, frame, transaction, monkeypatch):
    expected, actual = _doc(frame), _doc(frame)
    _edits(expected, mode, flush=True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (Solver, "_publish"),
            (AtomControls, "place"),
            (Frame, "update"),
            (Network, "__init__"),
            (PagePlan, "_compute"),
            (labels, "terminal_offset"),
        )
        with actual.transaction() if transaction else nullcontext():
            _edits(actual, mode)
            assert not calls
        actual.flush()
        assert calls[Solver] == calls[Network] == calls[labels] == 1
        assert calls[AtomControls] == (2 if mode in ("position", "endpoint") else 0)
        assert calls[Frame] == bool(frame)
        assert calls[PagePlan] == (3 if frame else 0)  # two vertices and their edge
    assert actual.get(1).xyz == expected.get(1).xyz
    assert _view(actual) == _view(expected)
    # A later move must reuse the same manual reference as the ordered edits.
    for doc in actual, expected:
        doc.clear_geometry_cache()
        doc.get(2).geometry.translate(180, 9)
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mode", ["position", "endpoint"])
@pytest.mark.parametrize("inside", [False, True])
def test_sparse_projection_reuses_the_final_control_when_publishing(mode, inside, monkeypatch):
    actual, expected = _doc(), _doc()
    _edits(expected, mode, flush=True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (LogicalGeometry, "_project"),
            (AtomControls, "place"),
            (Solver, "_publish"),
            (Network, "__init__"),
            (labels, "terminal_offset"),
        )
        with actual.transaction() if inside else nullcontext():
            _edits(actual, mode)
            for _ in range(4):
                assert actual.get(1).position == Point2D(14.875, 26.75)
                assert actual.get(3).geometry.tail == Point2D(14.875, 26.75)
            assert calls[LogicalGeometry] == calls[AtomControls] == 1
            assert calls[Solver] == calls[Network] == calls[labels] == 0
            assert actual.layout_pending
            actual.flush()
        assert calls[LogicalGeometry] == calls[Solver] == calls[Network] == calls[labels] == 1
        assert calls[AtomControls] == 2
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mode", ["heads", "fields", "pen", "bond"])
@pytest.mark.parametrize("count", [1, 19])
def test_shaft_inputs_preserve_depth_and_first_write_order(mode, count, monkeypatch):
    arrow = '<arrow id="9" Head3D="77 55 4" Tail3D="33 22 -5"/>'

    def edit(doc, *, flush):
        item = doc.get(3 if mode == "bond" else 9)
        for i in range(count):
            if mode == "heads":
                item.geometry.head = (80 + i, 64)
            elif mode == "fields":
                item.head_3d = (80 + i, 64, 7 + i)
            else:
                item.bold_width = 2 + i / 10
            if flush:
                doc.flush()
            if mode == "heads":
                item.geometry.tail = (12 + i, 21)
            elif mode == "fields":
                item.tail_3d = (12 + i, 21, 2 - i)
            else:
                item.line_width = 1 + i / 10
                if flush:
                    doc.flush()
                item.bold_width = 4 + i / 10
            if flush:
                doc.flush()

    actual, expected = _doc(extra=arrow), _doc(extra=arrow)
    edit(expected, flush=True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        edit(actual, flush=False)
        actual.flush()
        assert calls[Solver] == 1
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("cross", [True, False])
def test_a_declared_follower_uses_the_motion_of_its_own_sheet(monkeypatch, cross):
    between = "</page><page>" if cross else ""
    extra = (
        f'{between}<t id="9" p="31 53"><s>B</s>'
        '<annotation Keyword="cdxml-om.follow" Content="1"/></t>'
    )
    actual, expected = _doc(extra=extra), _doc(extra=extra)
    for i in range(12):
        expected.get(1).geometry.position = (24 + i, 44 + i / 4)
        expected.flush()
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        for i in range(12):
            actual.get(1).geometry.position = (24 + i, 44 + i / 4)
        actual.flush()
        assert calls[Solver] == 1
    assert actual.get(9).position == (Point2D(31, 53) if cross else Point2D(48, 59.75))
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mark", ["move", "field", "shaft", "text"])
@pytest.mark.parametrize("sparse", [True, False])
def test_one_measurement_of_geometry_and_style_uses_the_final_pair(mark, sparse, monkeypatch):
    extra = (
        '<arrow id="9" Head3D="77 55 4" Tail3D="33 22 -5"/>'
        '<t id="10" p="72 30"><s size="12">label</s></t>'
    )

    def edit(doc, flush):
        atom, bond, shaft, text = map(doc.get, (1, 3, 9, 10))
        for i in range(12):
            if mark == "shaft":
                shaft.line_width = 1 + i / 5
            elif mark == "text":
                text.runs[0].size = 10 + i
            else:
                bond.line_width = 1 + i / 5
            if flush:
                doc.flush()
            point = Point2D(12 + i, 24 + i)
            if mark == "shaft":
                shaft.geometry.head = point
            elif mark == "text":
                text.position = point
            elif mark == "move":
                atom.geometry.position = point
            else:
                atom.position = point
            if flush:
                doc.flush()

    actual, expected = _doc(extra=extra), _doc(extra=extra)
    edit(expected, True)
    actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"), (Network, "__init__"))
        edit(actual, False)
        if sparse:
            if mark == "shaft":
                assert actual.get(9).geometry.head == Point2D(23, 35)
            elif mark == "text":
                assert actual.get(10).position == Point2D(23, 35)
            else:
                assert actual.get(1).position == Point2D(23, 35)
            assert not calls
        actual.flush()
        assert calls[Solver] == 1
        assert calls[Network] == (1 if mark in ("move", "field") else 0)
    assert _view(actual) == _view(expected)


@pytest.mark.parametrize("mode", ["position", "field", "translate"])
@pytest.mark.parametrize("release", [True, False])
@pytest.mark.parametrize("commit", [True, False])
def test_a_nested_joint_solve_can_restore_each_older_writer(mode, release, commit, monkeypatch):
    actual, expected = _doc("crop"), _doc("crop")
    _edits(actual, mode, steps=2)
    _edits(expected, mode, steps=2, flush=True)
    schedule = actual._fields.layout.model.schedule
    pending = tuple(schedule.take(None).requests)
    initial_version = actual.geometry_version
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"), (Frame, "update"))
        root = actual.begin()
        _edits(actual, mode, steps=3)
        parent = tuple(schedule.take(None).requests)
        child = actual.begin_nested()
        _edits(actual, mode, steps=4)
        assert not calls
        child.flush()
        assert calls[Solver] == calls[Frame] == 1
        if release:
            child.commit()
        else:
            child.rollback()
            assert tuple(schedule.take(None).requests) == parent
        if commit:
            root.commit()
            assert calls[Solver] == calls[Frame] == (1 if release else 2)
        else:
            root.rollback()
            assert calls[Solver] == calls[Frame] == 1
            assert tuple(schedule.take(None).requests) == pending
            assert actual.geometry_version == initial_version
    if commit:
        _edits(expected, mode, steps=3, flush=True)
        if release:
            _edits(expected, mode, steps=4, flush=True)
    assert _view(actual) == _view(expected)
