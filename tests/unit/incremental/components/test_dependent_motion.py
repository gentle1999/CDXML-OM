"""Physical storage is not necessarily the frame driving the next motion."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Graphic
from cdxml_om.canvas import Canvas, Group, Level, Text
from cdxml_om.layout.engine.solver import Solver


@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize("gesture", ["translate", "rotate", "scale"])
def test_a_cross_branch_charge_can_cancel_its_implicit_motion(gesture, preview):
    board = Canvas.from_string(
        '<CDXML><page id="80" BoundingBox="0 0 200 200">'
        '<group id="66"><graphic id="13" BoundingBox="19 7 14 7" '
        'GraphicType="Symbol" SymbolType="Plus">'
        '<represent attribute="Charge" object="19"/></graphic></group>'
        '<fragment id="21"><n id="19" p="10 15" Element="11" Charge="1" '
        'NumHydrogens="0"/></fragment></page></CDXML>',
        unit="pt",
    )
    marker, atom = board.get(13), board.get(19)
    anchor = marker.page_position
    with board.transaction() as tx:
        if gesture == "translate":
            atom.translate(8, 2)
        elif gesture == "scale":
            atom.scale(2)
        else:
            atom.rotate(90)
        if preview:
            held = tx.flush()
            saved = held.to_cdxml()
        if gesture == "rotate":
            marker.rotate(-90)
        elif gesture == "scale":
            marker.scale(0.5)
        marker.page_position = anchor
    if preview:
        assert held.to_cdxml() == saved
    for view in (board, board.rebuild()):
        (mark,) = view.to_document().find(Graphic)
        assert astuple(mark.bounding_box) == pytest.approx((19, 7, 14, 7))
        assert mark.representations[0].object_reference.element == 11


@pytest.mark.parametrize("opened", [False, True])
def test_transfer_uses_both_source_and_destination_transforms_once(opened, monkeypatch):
    board = Canvas(unit="pt")
    group = board.add_page(width=420, height=320).group(at=(25, 30))
    level = group.energy_profile(at=(10, 8), width=37).level(at=(56, 73))
    caption = group.text("TS", at=(42, 35), size=9)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (group,) = board.find(Group)
        (level,) = board.find(Level)
        (caption,) = board.find(Text)
    board.to_svg()
    key = board.object_id(caption)
    calls = []
    publish = Solver._publish

    def record(*args, **kwargs):
        calls.append(1)
        return publish(*args, **kwargs)

    with monkeypatch.context() as hooks, board.transaction() as tx:
        hooks.setattr(Solver, "_publish", record)
        group.rotate(20)
        level.attach(caption)
        group.scale(1.25)
        level.profile.rotate(-17)
        level.scale(1.2)
        caption.translate(4, 3)
        final = tx.flush()
        assert calls == [1]
    native = final.to_document().get(key)
    assert astuple(native.position) == pytest.approx(caption.page_position)
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())
