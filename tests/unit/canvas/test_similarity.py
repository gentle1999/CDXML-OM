"""A logical pose has one final placement, regardless of observation boundaries."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.canvas import Canvas, Group, Rectangle, Span
from cdxml_om.layout.engine.solver import Solver


def observe(board, history):
    if history == "preview":
        board.to_svg()
    elif history == "file":
        return Canvas.from_string(board.to_cdxml(), unit="pt")
    elif history == "document":
        return Canvas.from_document(board.to_document(), unit="pt")
    return board


def tilted_text(history):
    board = Canvas(unit="pt")
    parent = board.add_page(width=540, height=390).group(at=(110, 85))
    parent.text("Q", Span("αβ", size_ratio=0.9), "‡", at=(30, 140), size=12)
    arrow = parent.equilibrium_arrow(at=(190, 55), length=80, angle=14)
    arrow.label("ΔG", at=(8, -31))
    board = observe(board, history)
    (parent,) = board.find(Group)
    parent.rotate(26.35, origin=(120, 115))
    return board


@pytest.mark.parametrize("history", ["preview", "file", "document"])
def test_fractional_rotation_is_shared_by_free_and_pinned_text(history):
    direct = tilted_text("direct")
    board = tilted_text(history)
    for c in direct, board:
        parent = c.to_document().pages[0].groups[0]
        assert parent.texts[0].rotation_angle / 65536 == pytest.approx(26.35, abs=1e-10)
        pinned = parent.groups[0].texts[0]
        assert pinned.rotation_angle / 65536 == pytest.approx(40.35, abs=1e-10)
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(direct.to_svg())


def shrink(history):
    board = Canvas(unit="pt")
    group = board.add_page(width=480, height=280).group(at=(110, 85))
    group.rectangle(at=(1, 14), size=(54, 42), radius=2.4, dashed=True)
    group.translate(10.1, -7.7)
    for _ in range(2):
        board = observe(board, history)
        (group,) = board.find(Group)
        group.scale(0.6, origin=(49, 109))
    return board


@pytest.mark.parametrize("history", ["preview", "file", "document"])
def test_fractional_rectangle_edges_use_the_same_precision_as_the_axes(history):
    board = shrink(history)
    direct = shrink("direct")
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(direct.to_svg())
    box = board.to_document().get(board.object_id(board.find(Rectangle)[0]))
    actual = box.bounding_box
    assert (actual.left, actual.top, actual.right, actual.bottom) == pytest.approx(
        (74.956, 102.628, 94.396, 117.748), abs=1e-10
    )
    assert actual.right == pytest.approx(box.major_axis_end_3d.x, abs=1e-10)
    assert actual.bottom == pytest.approx(box.minor_axis_end_3d.y, abs=1e-10)


def test_parent_pose_arrives_as_one_native_motion(monkeypatch):
    board = Canvas(unit="pt")
    group = board.add_page(width=540, height=390).group(at=(110, 85))
    group.text("R", at=(10, 25), size=7)
    board.to_svg()
    calls = []
    original = Solver.motion

    def record(solver, edit, *args, **kwargs):
        calls.append(edit)
        return original(solver, edit, *args, **kwargs)

    monkeypatch.setattr(Solver, "motion", record)
    group.rotate(90, origin=(20, 30))
    group.scale(1.5, origin=(10, 5))
    group.translate(3, -7)
    doc = board.to_document()
    assert len(calls) == 1
    text = doc.pages[0].groups[0].texts[0]
    # (120, 110) -> (-60, 130) -> (-95, 192.5) -> (-92, 185.5)
    assert text.position == Point2D(-92, 185.5)
    assert text.rotation_angle == 90 * 65536
    assert text.runs[0].size == pytest.approx(10.5)


def test_compound_motion_treats_a_local_offset_as_a_vector():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><t id="3" p="10 24"><s size="6">S</s></t></page></CDXML>'
    )
    text = doc.get(3)
    local = replace(text.geometry.page_space, origin=Point2D(10, 20), degrees=90, factor=2)
    editor = text.geometry.in_space(local)
    # Local (2, 0) -> (1, 2) -> (4, 1), mapped back to page (8, 28).
    editor.transform(degrees=90, factor=2, origin=(1, 0), offset=(3, -1))
    assert text.position == Point2D(8, 28)
    assert text.runs[0].size == 12
    assert text.rotation_angle == 90 * 65536
    saved = doc.to_string()
    with pytest.raises(ValueError):
        editor.transform(origin=(1, 0), factor=0, offset=(2, 3))
    assert doc.to_string() == saved
