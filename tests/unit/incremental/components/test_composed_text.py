"""Carried typography and upright arrow labels share the final placement solve."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple, replace

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, EquilibriumArrow, Group, Text
from cdxml_om.geometry.operations.equilibrium import Stack
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


def _watch(hooks):
    """Count actual replacements of native slots as well as joint publications."""
    changes, calls = Counter(), Counter()
    publish = Scene.publish

    def observe(scene, owner, key, rule, undo):
        if scene.get(owner, key) != rule:
            changes[owner, key] += 1
        return publish(scene, owner, key, rule, undo)

    hooks.setattr(Scene, "publish", observe)
    for cls, name in ((Solver, "_publish"), (Stack, "placement")):
        method = getattr(cls, name)

        def count(*args, before=method, action=name, **kwargs):
            calls[action] += 1
            return before(*args, **kwargs)

        hooks.setattr(cls, name, count)
    return calls, changes


def _check(board):
    image = svg_without_cdxml_ids(board.to_svg())
    assert image == svg_without_cdxml_ids(board.rebuild().to_svg())
    assert image == svg_without_cdxml_ids(Canvas.from_document(board.to_document()).to_svg())


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("on_level", [False, True])
@pytest.mark.parametrize("gesture", ["turn", "scale", "compensate", "parent"])
def test_run_size_and_motion_share_the_final_controls(opened, on_level, gesture, monkeypatch):
    board = Canvas(unit="pt")
    frame = board.add_page(width=420, height=310).group(at=(80, 72))
    parent = frame.energy_profile(width=38).level(at=(85, 92)) if on_level else frame
    label = parent.text("sample", at=(12, -10), size=12)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (label,) = board.find(Text)
        (frame,) = board.find(Group)
    board.to_svg()
    with monkeypatch.context() as hooks, board.transaction() as tx:
        calls, slots = _watch(hooks)
        if gesture == "turn":
            label.rotate(23)
        elif gesture == "parent":
            frame.scale(2)
            frame.rotate(12)
            label.translate(9, 2)
        else:
            label.scale(2)
        # Even an unchanged physical size must override the enclosing scale.
        label.size = 6 if gesture == "compensate" else 14
        held = tx.flush()
        assert tx.flush() is held
        assert calls["_publish"] == 1
        if gesture == "compensate":
            assert not slots
        else:
            assert max(slots.values()) == 1
    native = held.to_document().get(board.object_id(label))
    expected = 12 if gesture == "compensate" else 14 if gesture == "turn" else 28
    assert native.runs[0].size == pytest.approx(expected)
    _check(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("gesture", ["direct", "inherited", "nested", "manual"])
def test_equilibrium_stack_never_publishes_an_intermediate_rotated_frame(
    opened, gesture, monkeypatch
):
    board = Canvas(unit="pt")
    frame = board.add_page(width=450, height=410).group(at=(32, 40))
    arrow = frame.equilibrium_arrow(at=(138, 115), length=76)
    arrow.label("heat", side="above", gap=5)
    if gesture == "manual":
        arrow.label("pinned", at=(6, 14), side="below")
    arrow.label("cool", side="below", gap=3)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (arrow,) = board.find(EquilibriumArrow)
        (frame,) = board.find(Group)
    board.to_svg()
    with monkeypatch.context() as hooks, board.transaction() as tx:
        calls, slots = _watch(hooks)
        if gesture != "direct":
            frame.scale(1.4)
            frame.rotate(8)
            arrow.length = 88
        if gesture in ("direct", "nested"):
            arrow.rotate(13)
            arrow.scale(1.25)
        held = tx.flush()
        assert tx.flush() is held
        assert calls["placement"] == 2
        assert calls["_publish"] == 1
        assert max(slots.values()) == 1
    _check(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("movement", ["shift", "turn", "scale", "inverse"])
def test_pen_dimensions_and_manual_labels_share_the_same_motion(opened, movement, monkeypatch):
    board = Canvas(unit="pt")
    group = board.add_page(width=600, height=420).group(at=(35, 57))
    line = group.line((22, 32), (107, 32))
    arrow = group.arrow((25, 129), (128, 132), sweep=25)
    rectangle = group.rectangle(at=(159, 64), size=(74, 58), radius=2)
    pair = group.equilibrium_arrow(at=(220, 194), length=75)
    pair.label("A", side="above")
    pair.label("B", side="below")
    pair.label("pinned", side="below", at=(6, 8))
    board.layout()
    keys = [board.object_id(o) for o in (group, line, arrow, rectangle, pair)]
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        group, line, arrow, rectangle, pair = [board.get(i) for i in keys]
    board.to_svg()
    incoming = Counter()
    motion = Solver.motion

    def record(solver, edit, *args, **kwargs):
        incoming.update((p.owner.id, p.property_id) for p in edit.strokes)
        return motion(solver, edit, *args, **kwargs)

    with monkeypatch.context() as hooks, board.transaction() as tx:
        calls, slots = _watch(hooks)
        hooks.setattr(Solver, "motion", record)
        if movement == "turn":
            group.rotate(17)
        elif movement == "shift":
            group.translate(7, 2)
        else:
            group.scale(1.25)
        for i, part in enumerate((line, arrow, rectangle, pair)):
            if movement == "inverse":
                part.scale(0.8)
            part.stroke_width = 1.25 + i / 3
            if part is not rectangle:
                part.pattern = "bold"
        rectangle.radius = 5
        rectangle.size = (68, 45)
        arrow.end = (133, 135)
        pair.length = 98
        pair.arrow_style = replace(pair.arrow_style, length=13, ratio=0.67)
        held = tx.flush()
        assert tx.flush() is held
        assert calls == {"_publish": 1, "placement": 2}
        assert set(slots.values()) == {1}
        assert {key for key, _ in incoming} == set(keys[1:])
        assert set(incoming.values()) == {1}
    native = held.to_document()
    zoom = 1.25 if movement == "scale" else 1
    assert native.get(keys[1]).bold_width == pytest.approx(1.25 * zoom)
    assert native.get(keys[3]).line_width == pytest.approx((1.25 + 2 / 3) * zoom)
    assert native.get(keys[4]).bold_width == pytest.approx(2.25 * zoom)
    assert native.get(keys[4]).arrow_equilibrium_ratio == 67
    _check(board)


@pytest.mark.parametrize(
    ("formatting", "runs"),
    [
        ('RotationAngle="2179072" Justification="Center"', '<s size="9">abc</s>'),
        ('Justification="Right"', '<s size="7">a</s><s size="13">bc</s>'),
    ],
)
@pytest.mark.parametrize("at", ["first", "last"])
def test_moving_and_resizing_imported_type_keeps_manual_margins(formatting, runs, at):
    source = f"""<CDXML><page Width="420" Height="300">
    <group id="2" BoundingBox="20 42 105 69">
      <t id="3" p="24 51" BoundingBox="16.38 40.07 99.322 58.82" {formatting}>{runs}</t>
    </group></page></CDXML>"""

    def result(preview):
        board = Canvas.from_string(source, unit="pt")
        item = board.get(3)
        with board.transaction() as tx:
            if at == "first":
                item.translate(4, 3)
            else:
                item.size = 14
            if preview:
                tx.flush()
            if at == "last":
                item.translate(4, 3)
            else:
                item.size = 14
        return board.to_document()

    direct = result(False)
    observed = result(True)
    assert svg_without_cdxml_ids(direct.to_svg()) == svg_without_cdxml_ids(observed.to_svg())
    for key in (2, 3):
        expected = astuple(observed.get(key).bounding_box)
        assert astuple(direct.get(key).bounding_box) == pytest.approx(expected, abs=1e-8, rel=0)
