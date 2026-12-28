"""The shaft and the caption stack each consume a single final target."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, EquilibriumArrow, Group, sub
from cdxml_om.geometry.operations.equilibrium import Stack
from cdxml_om.layout.engine.solver import Solver


def _pair(opened, *, manual=False):
    board = Canvas(unit="pt")
    page = board.add_page(width=450, height=410)
    arrow = page.equilibrium_arrow(at=(220, 208), length=80)
    for i in range(8):
        arrow.label("H", sub("2"), "O", side="above" if i % 2 else "below", size=9 + i)
    if manual:
        arrow.label("pinned", at=(5, 19))
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (arrow,) = board.find(EquilibriumArrow)
    board.to_svg()
    return board, arrow


def _track(hooks):
    counts = Counter()
    for cls, name in ((Solver, "_publish"), (Solver, "motion"), (Stack, "placement")):
        method = getattr(cls, name)

        def count(*args, key=name, before=method, **kwargs):
            counts[key] += 1
            return before(*args, **kwargs)

        hooks.setattr(cls, name, count)
    return counts


def _verify(board):
    image = svg_without_cdxml_ids(board.to_svg())
    rebuilt = board.rebuild()
    assert image == svg_without_cdxml_ids(rebuilt.to_svg())
    assert image == svg_without_cdxml_ids(Canvas.from_document(board.to_document()).to_svg())


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("gesture", ["shift", "rotate", "scale", "combined"])
def test_automatic_captions_are_measured_once_at_the_final_size(opened, gesture, monkeypatch):
    board, arrow = _pair(opened)
    with monkeypatch.context() as hooks:
        events = _track(hooks)
        with board.transaction() as tx:
            if gesture == "shift":
                arrow.translate(12, 1)
            if gesture in ("rotate", "combined"):
                arrow.rotate(24, origin=(120, 76))
            if gesture in ("scale", "combined"):
                arrow.scale(1.25)
            arrow.length = 100
            arrow.stroke_width = 1.75
            preview = tx.flush()
            assert tx.flush() is preview
        assert events["_publish"] == 1
        assert not events["motion"]
        assert events["placement"] == arrow.label_count
    factor = 1.25 if gesture in ("scale", "combined") else 1
    for i, label in enumerate(preview.to_document().pages[0].groups[0].texts):
        assert [run.size for run in label.runs] == pytest.approx([(9 + i) * factor] * 3)
    _verify(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("change", ["width", "heads", "combined"])
def test_pen_and_head_updates_place_only_automatic_labels_once(opened, change, monkeypatch):
    board, arrow = _pair(opened, manual=True)
    before = board.to_document().pages[0].groups[0].texts[-1].position
    with monkeypatch.context() as hooks, board.transaction() as tx:
        events = _track(hooks)
        if change != "heads":
            arrow.stroke_width = 1.45
        if change != "width":
            arrow.arrow_style = replace(arrow.arrow_style, length=9, ratio=0.75, gap=0.23)
        if change == "combined":
            arrow.length = 116
            arrow.pattern = "dashed"
        preview = tx.flush()
        assert tx.flush() is preview
        assert events == {"_publish": 1, "placement": 8}
    assert preview.to_document().pages[0].groups[0].texts[-1].position == before
    _verify(board)


@pytest.mark.parametrize("opened", [False, True])
def test_appending_and_recoloring_only_places_the_new_caption(opened, monkeypatch):
    board, arrow = _pair(opened)
    with monkeypatch.context() as hooks:
        events = _track(hooks)
        arrow.label("new", side="above", gap=8)
        arrow.color = "red"
        board.layout()
        assert events["placement"] == 1
    _verify(board)


@pytest.mark.parametrize("opened", [False, True])
def test_a_manual_caption_keeps_its_own_rotation_and_size(opened):
    board, arrow = _pair(opened, manual=True)
    with board.transaction() as tx:
        arrow.rotate(37)
        arrow.length = 92
        previous = tx.flush()
        before = previous.to_cdxml()
        arrow.scale(1.25)
        arrow.length = 115
    assert previous.to_cdxml() == before
    _verify(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("unrelated", ["paint", "sibling"])
def test_resetting_a_previewed_arrow_also_resets_its_captions(opened, manual, unrelated):
    def draw(preview):
        board = Canvas(unit="pt")
        page = board.add_page(width=420, height=360)
        group = page.group(at=(20, 24))
        group.line((10, 70), (81, 72))
        arrow = page.equilibrium_arrow(at=(270, 145), length=63)
        arrow.label("eq")
        if manual:
            arrow.label("fixed", at=(4, 19), side="below")
        if opened:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            (arrow,) = board.find(EquilibriumArrow)
            (group,) = board.find(Group)
        board.to_svg()
        origin = arrow.position
        with board.transaction() as tx:
            arrow.translate(7, 3)
            if unrelated == "paint":
                arrow.color = "red"
            if preview:
                first = tx.flush()
                saved = first.to_cdxml()
            if unrelated == "sibling":
                group.rotate(90)
            arrow.move_to(origin)
        if preview:
            assert first.to_cdxml() == saved
        _verify(board)
        return svg_without_cdxml_ids(board.to_svg())

    assert draw(True) == draw(False)


@pytest.mark.parametrize("change", ["scale", "parent", "manual", "shrink", "turn"])
@pytest.mark.parametrize("resize", [False, True])
def test_roundtripping_the_origin_does_not_carry_fields_on_an_empty_motion(
    change, resize, monkeypatch
):
    source = Canvas(unit="pt")
    frame = source.add_page(width=420, height=320).group(at=(84, 64))
    pair = frame.equilibrium_arrow(at=(100, 70), length=62)
    pair.label("A", side="above", gap=6)
    if change == "manual":
        pair.label("T", side="below", at=(17, 16))
    pair.label("B", side="below", gap=5)
    original = source.to_cdxml()

    def draw(preview):
        board = Canvas.from_string(original, unit="pt")
        (group,) = board.find(Group)
        (arrow,) = board.find(EquilibriumArrow)
        board.to_svg()
        origin = arrow.position
        with board.transaction() as tx:
            if change in ("scale", "manual"):
                arrow.color = "red"
            if change in ("shrink", "turn"):
                arrow.stroke_width = 1.4
            if change == "parent":
                group.rotate(12)
            if change in ("parent", "turn", "manual"):
                arrow.rotate(18)
            else:
                arrow.scale(1.25 if change == "scale" else 0.8)
            if preview:
                first = tx.flush()
                saved = first.to_cdxml()
            # The pt -> cm conversion changes the local origin by one ulp.
            # The native displacement is zero even if the endpoints change.
            arrow.position = origin
            if resize:
                arrow.length = 76
            if preview:
                with monkeypatch.context() as hooks:
                    events = _track(hooks)
                    tx.flush()
                    assert not events["motion"]
                assert first.to_cdxml() == saved
        _verify(board)
        return svg_without_cdxml_ids(board.to_svg())

    assert draw(True) == draw(False)
