"""An edit with several controls must publish each effective target once."""

from __future__ import annotations

from collections import Counter

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Level, Rectangle, Stroke
from cdxml_om.core.editing.fields import FieldWriter
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.geometry.graphics.arcs import Arc
from cdxml_om.layout.engine.solver import Solver


def _scene(kind, opened, *, labels=0):
    board = Canvas(unit="pt")
    group = board.add_page(width=430, height=360).group(at=(24, 35))
    if kind == "rectangle":
        item = group.rectangle(at=(55, 55), size=(38, 15), radius=2)
    elif kind == "level":
        profile = group.energy_profile(width=25)
        item = profile.level(at=(55, 55))
        for index in range(labels):
            item.text(f"A{index}", at=(index * 18 - 6, -10))
        profile.path(item, profile.level(at=(218, 96)))
    elif kind == "divider":
        item = group.stage_divider(at=(55, 55), height=42)
    elif kind == "line":
        item = group.line((55, 55), (75, 55))
    else:
        item = group.arrow((55, 55), (75, 55), sweep=30)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        item = board.find(type(item))[0]
    board.to_svg()
    return board, item


def _compare(board):
    actual = board.layout()
    assert not actual.to_document().validate().errors
    refreshed = Canvas.from_string(actual.to_cdxml(), unit="pt")
    image = svg_without_cdxml_ids(actual.to_svg())
    assert image == svg_without_cdxml_ids(board.rebuild().to_svg())
    assert image == svg_without_cdxml_ids(refreshed.to_svg())


def _count(hooks):
    events = Counter()
    for owner, name in (
        (Solver, "_publish"),
        (Solver, "motion"),
        (GeometrySession, "project_parts"),
    ):
        original = getattr(owner, name)

        def invoke(*args, method=original, key=name, **kwargs):
            events[key] += 1
            return method(*args, **kwargs)

        hooks.setattr(owner, name, invoke)
    return events


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("kind", ["line", "arrow", "rectangle", "level", "divider"])
@pytest.mark.parametrize("gesture", ["scale", "rotate", "both"])
def test_resize_and_gesture_share_one_effective_target(monkeypatch, opened, kind, gesture):
    board, item = _scene(kind, opened, labels=3)
    with monkeypatch.context() as hooks, board.transaction() as tx:
        work = _count(hooks)
        if gesture in ("rotate", "both"):
            item.rotate(30, origin=(90, 90))
        if gesture in ("scale", "both"):
            item.scale(1.5)
        if isinstance(item, Rectangle):
            item.size = (45, 16)
        elif isinstance(item, Level):
            item.width = 43
        else:
            item.end = (95, 65)
        held = tx.flush()
        assert tx.flush() is held
        assert work["_publish"] == 1
        assert work["motion"] == int(kind in ("level", "divider"))
        assert not work["project_parts"]
    _compare(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("parent", ["translate", "rotate", "scale"])
def test_joint_divider_uses_its_final_local_end_after_a_parent_motion(opened, parent):
    board, line = _scene("divider", opened)
    assert isinstance(line, Stroke)
    with board.transaction() as tx:
        if parent == "translate":
            line.parent.translate(4, 1)
        if parent == "rotate":
            line.parent.rotate(30)
        if parent == "scale":
            line.parent.scale(2)
        line.scale(2)
        line.end = (95, 65)
        held = tx.flush()
        before = held.to_cdxml()
        line.rotate(15)
        line.end = (130, 70)
    assert held.to_cdxml() == before
    _compare(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize(("initial", "sweep"), [(0, 36), (33, 0), (-85, 48)])
def test_arc_dimensions_and_axes_are_derived_once_with_their_parent(
    opened, initial, sweep, monkeypatch
):
    board = Canvas(unit="pt")
    frame = board.add_page(width=600, height=420).group(at=(35, 57))
    arrow = frame.arrow((25, 129), (128, 132), sweep=initial)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (arrow,) = board.find(Stroke)
    board.to_svg()
    fits, settings = [], []
    fit, inputs = Arc.fit_axes, FieldWriter.component_inputs

    def axes(*args, **kwargs):
        fits.append(args[2])
        return fit(*args, **kwargs)

    def decode(writer, owner, fields, values):
        if "angular_size" in values:
            settings.append(values["angular_size"])
        return inputs(writer, owner, fields, values)

    with board.transaction() as tx:
        arrow.parent.rotate(17)
        arrow.sweep = sweep
        arrow.stroke_width = 1.75
        arrow.end = (133, 135)
        with monkeypatch.context() as hooks:
            hooks.setattr(Arc, "fit_axes", staticmethod(axes))
            hooks.setattr(FieldWriter, "component_inputs", decode)
            work = _count(hooks)
            held = tx.flush()
            assert tx.flush() is held
            assert work["_publish"] == 1
            assert settings == [-sweep or None]
            assert fits == ([-sweep] if sweep else [])
    native = held.to_document().arrows[0]
    assert native.angular_size == (-sweep or None)
    assert native.line_width == 1.75
    assert (native.center_3d is not None) == bool(sweep)
    _compare(board)


@pytest.mark.parametrize("opened", [False, True])
def test_joint_geometry_is_retained_only_when_its_savepoint_succeeds(opened):
    board, level = _scene("level", opened, labels=3)
    initial = board.to_cdxml()
    with board.transaction() as outer:
        level.translate(9, -7)
        level.width = 61
        parent = outer.flush()
        saved = parent.to_cdxml()
        with board.begin_nested() as child:
            level.rotate(19)
            level.scale(1.8)
            level.width = 47
            preview = child.flush()
            changed = preview.to_cdxml()
            assert changed != saved
            child.rollback()
        assert outer.flush().to_cdxml() == saved
        outer.rollback()
    assert initial == board.to_cdxml()
    assert saved == parent.to_cdxml()
    assert changed == preview.to_cdxml()
    _compare(board)
