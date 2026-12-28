"""A field stage measures each changed mark and enclosing frame once."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Rectangle, Stroke, sub
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.adapters.context import Projection
from cdxml_om.layout.engine.frames import Frame
from cdxml_om.layout.engine.solver import Solver


def _scene():
    sheet = """<CDXML LineWidth="0.8" BoundingBox="0 0 700 300">
      <page id="1" Width="700" Height="300">
      <group id="2" BoundingBox="13 26 400 224"><group id="3" BoundingBox="20 43 385 212">
        <group id="10" BoundingBox="35 48 87 92">
          <graphic id="12" GraphicType="Line" BoundingBox="72 66 40 60"/>
        </group>
        <group id="20" BoundingBox="105 48 160 92">
          <arrow id="22" BoundingBox="109 58 144 70" Head3D="142 66 1" Tail3D="110 60 2"/>
        </group>
        <group id="30" BoundingBox="175 48 228 92">
          <graphic id="32" GraphicType="Rectangle" BoundingBox="180 60 212 70"/>
        </group>
        <group id="40" BoundingBox="245 48 300 92">
          <graphic id="42" GraphicType="Line" BoundingBox="282 66 250 60"/>
        </group>
      </group></group></page></CDXML>"""
    board = Canvas.from_string(sheet, unit="pt")
    board.to_svg()
    return board


def _change(board, stage):
    line, arrow, rectangle, last = [board.get(i) for i in (12, 22, 32, 42)]
    if stage != "style":
        line.end = (76, 84)
        arrow.end = (63, 30)
        rectangle.size = (38, 22)
        if stage != "mixed":
            last.end = (66, 50)
    if stage != "shape":
        for i, item in enumerate((line, arrow, rectangle, last)):
            item.stroke_width = 1.25 + i / 3
        rectangle.radius = 2.5
        last.pattern = "wavy"


def _ink(view):
    return svg_without_cdxml_ids(view.to_svg())


def _count(hooks):
    work, frames, calls = Counter(), Counter(), Counter()
    project, publish, update = edits.revise, Solver._publish, Frame.update

    def stage(item, *args, **kwargs):
        calls[item] += 1
        return project(item, *args, **kwargs)

    def submit(*args, **kwargs):
        work["publish"] += 1
        return publish(*args, **kwargs)

    def fit(frame, *args, **kwargs):
        frames[frame.owner] += 1
        return update(frame, *args, **kwargs)

    hooks.setattr(edits, "revise", stage)
    hooks.setattr(Solver, "_publish", submit)
    hooks.setattr(Frame, "update", fit)
    return work, frames, calls


@pytest.mark.parametrize(
    ("stage", "shaft"),
    [
        ("shape", (109, 58, 197.5, 104)),
        ("style", (108.61, 57.61, 144.39, 70.39)),
        ("mixed", (108.61, 57.61, 197.89, 104.39)),
    ],
)
def test_siblings_share_one_measurement_of_each_manual_frame(stage, shaft, monkeypatch):
    board = _scene()
    leaves = [board.get(i) for i in (12, 22, 32, 42)]
    with board.transaction() as tx:
        _change(board, stage)
        with monkeypatch.context() as hooks:
            work, frames, calls = _count(hooks)
            preview = tx.flush()
            assert tx.flush() is preview
            assert calls == Counter(leaves)
            assert work == {"publish": 1}
            assert len(frames) == 7
            assert set(frames.values()) == {1}
    native = preview.to_document()
    assert astuple(native.get(22).bounding_box) == pytest.approx(shaft)
    assert astuple(native.get(32).bounding_box) == (
        (180, 60, 212, 70) if stage == "style" else (180, 60, 218, 82)
    )
    assert _ink(preview) == _ink(board.rebuild()) == _ink(Canvas.from_document(native))


def test_nested_components_refit_each_shared_frame_once(monkeypatch):
    board = Canvas.from_string(
        """<CDXML LineWidth="0.8"><page id="1" Width="560" Height="280">
        <group id="2" BoundingBox="17 26 418 245">
          <graphic id="12" GraphicType="Line" BoundingBox="72 66 40 60"/>
          <group id="3" BoundingBox="101 43 392 212">
            <graphic id="22" GraphicType="Rectangle" BoundingBox="180 60 212 70"/>
            <group id="4" BoundingBox="225 48 372 178">
              <t id="32" p="254 78"><s size="12">TS</s></t>
            </group>
          </group>
        </group></page></CDXML>""",
        unit="pt",
    )
    board.to_svg()
    line, box, label = [board.get(i) for i in (12, 22, 32)]
    with board.transaction() as tx:
        line.stroke_width = 1.5
        box.size = (48, 23)
        label.size = 17
        with monkeypatch.context() as hooks:
            work, frames, calls = _count(hooks)
            snapshot = tx.flush()
            assert calls == Counter((line, box, label))
            assert work == {"publish": 1}
            assert {frame.id: count for frame, count in frames.items()} == {2: 1, 3: 1, 4: 1}
    native = snapshot.to_document()
    assert native.get(12).line_width == 1.5
    assert astuple(native.get(22).bounding_box) == (180, 60, 228, 83)
    assert native.get(32).runs[0].size == 17
    assert _ink(snapshot) == _ink(board.rebuild()) == _ink(Canvas.from_document(native))


@pytest.mark.parametrize("opened", [False, True])
def test_a_pen_only_target_does_not_round_a_siblings_directed_box(opened):
    board = Canvas(unit="pt")
    group = board.add_page(width=340, height=300).group(at=(15, 16))
    line = group.line((20, 15), (89, 15))
    box = group.rectangle(at=(26, 93), size=(67, 25), radius=3)
    group.rotate(-45)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (line,) = board.find(Stroke)
        (box,) = board.find(Rectangle)
    before = board.to_document()
    key = board.object_id(box)
    with board.transaction() as tx:
        line.pattern = "wavy"
        box.radius = 0
        preview = tx.flush()
        held = preview.to_cdxml()
        box.radius = 3
    assert preview.to_cdxml() == held
    original = before.get(key).bounding_box
    assert preview.to_document().get(key).bounding_box == original
    assert board.to_document().get(key).bounding_box == original


def _distributed(kind, opened):
    board = Canvas(unit="pt")
    group = board.add_page(width=640, height=360).group(at=(32, 40))
    items = []
    if kind in ("levels", "captions"):
        profile = group.energy_profile(width=38)
        for i in range(4):
            level = profile.level(at=(30 + i * 80, 60 + i % 2 * 23))
            if kind == "captions":
                level.text(f"L{i}", at=(0, -14))
            items.append(level)
        profile.path(*items)
    else:
        for i in range(4):
            at = (40 + i * 90, 65)
            if kind == "divider":
                item = group.stage_divider(at=at, height=26)
            elif kind == "pairs":
                item = group.equilibrium_arrow(at=at, length=45)
                item.label(f"U{i}", side="above")
                item.label(f"V{i}", side="below")
            else:
                item = group.text("H", sub("2"), "O", at=at, size=11)
            items.append(item)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        items = list(board.find(type(items[0])))
    board.to_svg()
    assert len(items) == 4
    return board, items


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize(
    "kind", ["divider", "levels", "captions", "pairs", "place", "resize", "both"]
)
def test_several_dependent_parts_share_one_physical_solve(kind, opened, monkeypatch):
    board, items = _distributed(kind, opened)
    before = _ink(board)
    with board.transaction() as tx:
        for i, item in enumerate(items):
            if kind == "divider":
                item.end = (item.end[0] + 11, item.end[1] + 4)
            elif kind in ("levels", "captions"):
                item.width = 44 + i
            elif kind == "pairs":
                item.length = 55 + i
            else:
                if kind != "resize":
                    item.translate(7 + i, -3)
                if kind != "place":
                    item.size = 14 + i
        with monkeypatch.context() as hooks:
            work, frames, calls = _count(hooks)
            preview = tx.flush()
            assert tx.flush() is preview
            assert calls == Counter(items)
            assert work == {"publish": 1}
            assert all(count == 1 for count in frames.values())
    native = preview.to_document()
    assert not native.validate().errors
    assert before != _ink(preview)
    assert _ink(preview) == _ink(board.rebuild()) == _ink(Canvas.from_document(native))


def _paint(board):
    for key, color in ((32, "#fc3602"), (12, "#2795a5"), (42, "#afa2ca"), (22, "#0357fd")):
        board.get(key).color = color
    _change(board, "mixed")


def test_palette_order_survives_joint_geometry_and_paint(monkeypatch):
    board = _scene()
    with board.transaction() as tx:
        _paint(board)
        with monkeypatch.context() as hooks:
            work, frames, calls = _count(hooks)
            preview = tx.flush()
            assert tx.flush() is preview
            assert calls == Counter(board.get(i) for i in (12, 22, 32, 42))
            assert work == {"publish": 1}
            assert len(frames) == 7
            assert set(frames.values()) == {1}
    native = preview.to_document()
    assert [native.get(key).color for key in (32, 12, 42, 22)] == [4, 5, 6, 7]
    assert _ink(preview) == _ink(board.rebuild()) == _ink(Canvas.from_document(native))


def test_interrupting_deferred_palette_allocation_discards_the_whole_child(monkeypatch):
    board = _scene()
    project = Projection.project_ink
    seen = []

    def cancel(*args, **kwargs):
        seen.append(project(*args, **kwargs))
        if len(seen) == 2:
            raise KeyboardInterrupt("second paint")
        return seen[-1]

    with board.transaction() as parent:
        held = parent.flush()
        source = held.to_cdxml()
        with pytest.raises(KeyboardInterrupt, match="second paint"):
            with board.begin_nested() as child, monkeypatch.context() as hooks:
                hooks.setattr(Projection, "project_ink", cancel)
                _paint(board)
                child.flush()
        assert seen == [4, 5]
        assert parent.active and not child.active
        assert parent.flush().to_cdxml() == source
        _paint(board)
    assert held.to_cdxml() == source
    fresh = _scene()
    with fresh.transaction():
        _paint(fresh)
    assert board.to_cdxml() == fresh.to_cdxml()
    assert _ink(board) == _ink(fresh)


def test_interrupting_a_combined_target_keeps_the_parent_and_its_preview(monkeypatch):
    board = _scene()
    publish = Solver._publish

    def cancel(*args, **kwargs):
        publish(*args, **kwargs)
        raise KeyboardInterrupt("after the field batch")

    with board.transaction() as parent:
        board.get(12).end = (57, 32)
        held = parent.flush()
        source = held.to_cdxml()
        with pytest.raises(KeyboardInterrupt, match="field batch"):
            with board.begin_nested() as child, monkeypatch.context() as hooks:
                hooks.setattr(Solver, "_publish", cancel)
                _change(board, "mixed")
                child.flush()
        assert parent.active and not child.active
        assert parent.flush().to_cdxml() == source
        _change(board, "mixed")
    assert held.to_cdxml() == source
    assert _ink(board) == _ink(board.rebuild())
