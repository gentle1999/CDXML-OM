"""Native gestures preserve local drawing tools across the next logical edit."""

from __future__ import annotations

import pytest

from cdxml_om import Annotation
from cdxml_om.canvas import Canvas, EquilibriumArrow, Span
from cdxml_om.core.markers import Hint


def _scene():
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=860, height=640).group(at=(100, 100))
    items = (
        group.rectangle(at=(10, 10), size=(50, 30), radius=4),
        group.arrow((10, 60), (80, 63)),
        group.line((10, 100), (80, 106)),
        group.arc((10, 145), (80, 145), sweep=45),
        group.stage_divider(at=(100, 25), height=120),
        group.text("A", Span("2", size_ratio=0.6), at=(35, 185)),
    )
    return canvas, group, items


@pytest.mark.parametrize("preexisting", [False, True])
def test_local_pen_and_font_edits_after_several_native_pose_changes(preexisting):
    board, parent, items = _scene()
    if preexisting:
        for item in items:
            item.rotate(15)
            item.scale(1.2)
    doc = board.to_document()
    for item in items:
        native = doc.get(board.object_id(item)).geometry
        origin = (4, 27)
        for turn, scale in ((33, 2), (21, 0.8)):
            item.rotate(turn, origin=origin)
            item.scale(scale, origin=origin)
            native.rotate(turn, origin=parent.to_page(origin))
            native.scale(scale, origin=parent.to_page(origin), scale_strokes=True)
    assert not doc.validate().errors
    a = Canvas.from_string(board.to_cdxml(), unit="pt")
    b = Canvas.from_string(doc.to_string(), unit="pt")
    assert a.to_svg() == b.to_svg()
    for original in items:
        index = board.object_id(original)
        first, second = a.get(index), b.get(index)
        assert first.to_page((10, 0)) == pytest.approx(second.to_page((10, 0)), abs=1e-7)
        if original is items[-1]:
            first.size = second.size = 15
        else:
            first.stroke_width = second.stroke_width = 2
    assert a.to_svg() == b.to_svg()


def test_first_native_pose_marker_and_its_next_update_roll_back_with_ink():
    board, _, items = _scene()
    doc = board.to_document()
    shaft = doc.get(board.object_id(items[2]))
    before = doc.to_string(), doc.geometry_version
    assert not shaft.annotations

    def move():
        shaft.geometry.transform(origin=(50, 40), degrees=24, factor=2, scale_strokes=True)
        return doc.to_string()

    with pytest.raises(RuntimeError, match="late failure"), doc.transaction():
        first = move()
        assert {a.keyword for a in shaft.annotations} == {Hint.TURN, Hint.ZOOM}
        move()
        assert {a.content for a in shaft.annotations} == {"48.0", "4.0"}
        raise RuntimeError("late failure")
    assert (doc.to_string(), doc.geometry_version) == before
    assert not shaft.annotations
    assert move() == first


def test_implicit_pose_rows_do_not_reserve_ids_in_the_order_controls_are_read():
    board, _, items = _scene()

    def solve(read):
        doc = board.to_document()
        selected = [doc.get(board.object_id(i)) for i in items[1:4]]
        for shaft in selected:
            shaft.geometry.rotate(31, origin=(0, 0))
        if read:
            assert selected[-1].geometry.head is not None
        result = doc.to_string()
        assert all(row.id is None for shaft in selected for row in shaft.annotations)
        assert selected[0].annotations.create(keyword="memo", content="custom").id is not None
        return result

    assert solve(False) == solve(True)


def test_annotation_observers_require_only_pending_pose_writers():
    board, _, items = _scene()
    doc = board.to_document()
    rectangle, first, second, third = [doc.get(board.object_id(i)) for i in items[:4]]
    retained = first.annotations
    rectangle.geometry.translate(5, 7)
    for shaft in (first, second, third):
        shaft.geometry.rotate(31, origin=(0, 0))
    assert [row.content for row in retained] == ["31.0"]
    assert doc.layout_pending
    assert [row.content for row in second.children] == ["31.0"]
    assert sum(row.keyword == Hint.TURN for row in doc.find(Annotation)) == 3
    assert doc.layout_pending
    assert not doc.validate().errors


def test_side_constraints_use_the_transformed_manual_neighbor_then_new_font_metrics():
    board = Canvas(unit="pt")
    group = board.add_page(width=430, height=265).group(at=(100, 100))
    arrow = group.equilibrium_arrow(at=(40, 16), length=60)
    arrow.label("manual", at=(0, -14))
    arrow.label("automatic", gap=4)
    arrow.label("H", Span("2", size_ratio=0.7), side="left", gap=2)
    doc = board.to_document()
    for target in (group, doc.get(board.object_id(group)).geometry):
        target.rotate(33, origin=(45, 48))
        target.scale(1.5, origin=(45, 48))
    twin = Canvas.from_string(doc.to_string(), unit="pt")
    assert board.to_svg() == twin.to_svg()
    for canvas in (board, twin):
        (item,) = canvas.find(EquilibriumArrow)
        assert [label.placement is None for label in item.labels] == [False, True, True]
        item.length = 83
    assert board.to_svg() == twin.to_svg()
