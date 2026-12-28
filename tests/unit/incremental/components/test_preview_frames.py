"""Repeated previews must use the logical endpoints and caption margins."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Stroke


@pytest.mark.parametrize("source", ["new", "ready", "opened"])
@pytest.mark.parametrize("side", ["start", "end"])
@pytest.mark.parametrize("observe", ["flush", "svg", "xml"])
def test_a_second_drag_preserves_distinct_divider_vertices(source, side, observe):
    board = Canvas(unit="pt")
    sheet = board.add_page(width=220, height=160)
    offset = 1e-13
    divider = sheet.stage_divider(at=(20 + offset if side == "start" else 20, 20), height=35)
    if source == "ready":
        board.layout()
    if source == "opened":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (divider,) = board.find(Stroke)
    with board.transaction() as tx:
        divider.translate(4, 3)
        if observe == "flush":
            tx.flush()
        elif observe == "svg":
            board.to_svg()
        else:
            board.to_cdxml()
        divider.end = (24 + offset if side == "end" else 24, 23)
        earlier = tx.flush()
        divider.translate(2, 2)
        result = tx.flush()

    def pair(snapshot):
        doc = CDXMLDocument.from_string(snapshot.to_cdxml())
        (bond,) = doc.pages[0].fragments[0].bonds
        a, b = bond.begin.position, bond.end.position
        assert a.y == b.y and a.x != b.x
        assert (a.x < b.x) == (side == "end")
        return a, b

    assert pair(earlier)[0].y == 23
    assert pair(result)[0].y == 25
    assert pair(result) == pair(board.rebuild()) == pair(board.layout())
    assert svg_without_cdxml_ids(result.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())


@pytest.mark.parametrize("mode", ["scale", "rotate"])
@pytest.mark.parametrize("ancestor", [False, True])
def test_box_only_caption_preserves_fixed_margins_during_gestures(mode, ancestor):
    source = (
        '<CDXML CaptionFont="2"><fonttable><font id="2" name="Arial"/></fonttable>'
        '<page id="1" Width="500" Height="300"><group id="2" BoundingBox="20 42 105 69">'
        '<t id="3" BoundingBox="16.38 40.07 99.322 58.82" Justification="Right">'
        '<s font="2" size="9">abc</s></t></group></page></CDXML>'
    )

    def project(observe):
        board = Canvas.from_string(source, unit="pt")
        label = board.get(3)
        owner = label.parent if ancestor else label
        with board.transaction() as tx:
            label.size = 14
            if observe:
                tx.flush()
            if mode == "rotate":
                owner.rotate(25)
            else:
                owner.scale(0.5)
        document = board.to_document()
        caption = document.get(3)
        assert caption.position is None
        image = svg_without_cdxml_ids(board.to_svg())
        assert image == svg_without_cdxml_ids(board.rebuild().to_svg())
        return caption.bounding_box, document.get(2).bounding_box, image

    assert project(True) == project(False)


@pytest.mark.parametrize("observe", [False, True])
@pytest.mark.parametrize("shape", ["line", "legacy", "rectangle"])
def test_carried_control_refits_its_manual_group_frame_after_a_partial_flush(shape, observe):
    graphic = {
        "line": '<graphic id="3" GraphicType="Line" BoundingBox="100 51 24 51"/>',
        "legacy": (
            '<graphic id="3" GraphicType="Line" BoundingBox="100.12345678901237 51 '
            '24.000000000000217 51" Head3D="12 25 5" AngularSize="-20" LineType="Dashed"/>'
        ),
        "rectangle": (
            '<graphic id="3" GraphicType="Rectangle" BoundingBox="24 51 100 65" '
            'Center3D="62 58 11" MajorAxisEnd3D="100 58 2" MinorAxisEnd3D="62 65 1" '
            'RectangleType="RoundEdge" CornerRadius="128"/>'
        ),
    }[shape]
    board = Canvas.from_string(
        '<CDXML LineWidth="0.80"><page id="1" Width="500" Height="300">'
        f'<group id="2" BoundingBox="20 42 105 69">{graphic}</group></page></CDXML>',
        unit="pt",
    )
    group, child = board.get(2), board.get(3)
    with board.transaction() as tx:
        if shape == "rectangle":
            child.move_to((33, 77))
            group.scale(0.5)
        else:
            child.translate(8, -2)
        if observe:
            tx.flush()
        group.translate(5, 6)
        if shape == "rectangle":
            child.size = (79, 18)
        expanded = tx.flush()
        first = expanded.to_document().get(2).bounding_box
        assert first == board.rebuild().to_document().pages[0].groups[0].bounding_box
        # After the first overflow, moving back must recover the original slack.
        if shape == "rectangle":
            child.size = (71, 13)
        else:
            child.translate(-8, 2)
        group.translate(4, 1)
    final = board.to_document().get(2).bounding_box
    assert final == board.rebuild().to_document().pages[0].groups[0].bounding_box
    if shape == "rectangle":
        assert (first.right, first.bottom) == (123.7, 109.2)
        assert (final.right, final.bottom) == (123.7, 107.7)
    else:
        assert first.right == (113.4 if shape == "line" else 113.523456789)
        assert final.right == 114
    assert expanded.to_document().get(2).bounding_box == first


@pytest.mark.parametrize(
    "frame",
    [
        "",
        ' Center3D="64 18.17 9" MajorAxisEnd3D="71.5 16.612 8"',
        ' MinorAxisEnd3D="60.50 29 11"',
        ' Head3D="12 44 11"',
        ' Center3D="60.5 22.5 9" MajorAxisEnd3D="70 22.5 8" MinorAxisEnd3D="60.5 29 11"',
    ],
)
@pytest.mark.parametrize("driver", [2, 6])
@pytest.mark.parametrize("after", ["sibling", "parent", "self", "resize", "precision"])
def test_turn_reversal_recovers_only_temporary_axes_in_the_same_gesture(
    frame, driver, after, monkeypatch
):
    from cdxml_om.layout.engine.solver import Solver

    box = "70.340123456789876 16.002143291 50.12345678987654 29.002143291"
    if after != "precision":
        box = "70 16 51 29"
    # Give one of the two edited groups a source ID for its marker. Otherwise
    # the two equally valid allocation orders obscure an exact XML comparison.
    marker = (
        '<annotation id="8" Keyword="cdxml-om.local-cm" Content="0 0.42333333333333334 0 1"/>'
        if after == "sibling"
        else ""
    )
    source = (
        '<CDXML><page id="1" BoundingBox="0 0 320 240"><group id="2"><group id="3">'
        '<graphic id="4" GraphicType="Line" BoundingBox="84 43 50 40"/>'
        f'<graphic id="5" GraphicType="Line" BoundingBox="82 75 39 60"/>{marker}</group>'
        f'<graphic id="6" GraphicType="Rectangle" BoundingBox="{box}"{frame}/></group>'
        '<graphic id="7" GraphicType="Rectangle" BoundingBox="171 56 199 79"/></page></CDXML>'
    )

    def draw(staged):
        board = Canvas.from_string(source, unit="pt")
        shape = board.get(6)
        target = board.get(driver)
        with board.transaction() as tx:
            board.get(7).color = "red"
            target.rotate(90)
            if staged:
                held = tx.flush()
                before = held.to_cdxml()
                promoted = held.to_document().get(6)
                assert (
                    promoted.center_3d and promoted.major_axis_end_3d and promoted.minor_axis_end_3d
                )
                with board.begin_nested() as child:
                    target.rotate(-90)
                    child.flush()
                    child.rollback()
                assert tx.flush().to_cdxml() == before
            target.rotate(-90)
            if after == "self":
                shape.translate(0.244, 1.125)
            elif after == "parent":
                board.get(2).translate(0.245, 3.125)
            elif after == "sibling":
                board.get(5).translate(0, 15)
            elif after == "resize":
                shape.size = (21.37, 19.125)
            with monkeypatch.context() as hooks:
                calls = 0
                publish = Solver._publish

                def check(*args, **kwargs):
                    nonlocal calls
                    calls += 1
                    return publish(*args, **kwargs)

                hooks.setattr(Solver, "_publish", check)
                final = tx.flush()
                assert tx.flush() is final
                assert calls <= 1
        assert final.to_cdxml() == board.to_cdxml()
        if staged:
            assert held.to_cdxml() == before
        ink = svg_without_cdxml_ids(board.to_svg())
        assert ink == svg_without_cdxml_ids(board.rebuild().to_svg())
        return board.to_cdxml(), ink

    assert draw(True) == draw(False)
