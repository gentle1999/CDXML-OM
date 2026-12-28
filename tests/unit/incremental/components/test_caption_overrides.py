"""Dormant caption defaults and glyph attributes survive temporary formatting."""

from dataclasses import replace

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om.canvas import Align, Canvas, Span, Text, TextFlow


def _source(placement, justification, face):
    baseline = 'p="54.13 82.34"' if placement == "baseline" else ""
    alignment = f'Justification="{justification}"' if justification else ""
    override = f'face="{face}"' if face is not None else ""
    return Canvas.from_string(
        '<CDXML CaptionFont="2" CaptionFace="1">'
        '<fonttable><font id="2" name="Arial"/></fonttable>'
        '<page id="1" Width="500" Height="300"><group id="2">'
        f'<t id="3" {baseline} BoundingBox="42.52 73.11 102.12 94.89" {alignment}>'
        f'<s font="2" size="12" {override}>abcd</s></t></group></page></CDXML>',
        unit="pt",
    )


@pytest.mark.parametrize("placement", ["baseline", "box"])
@pytest.mark.parametrize("justification", [None, "Right", "Center"])
@pytest.mark.parametrize("face", [None, 0, 1])
@pytest.mark.parametrize("nested", [False, True])
def test_temporary_formatting_preserves_inheritance_and_explicit_defaults(
    placement, justification, face, nested
):
    board = _source(placement, justification, face)
    label = board.get(3)
    style = label.lettering
    with board.begin() as tx:
        label.translate(4, 3)
        initial = tx.flush()
        original = initial.to_cdxml()
        if nested:
            with board.begin_nested() as child:
                label.lettering = replace(style, bold=not style.bold, align=Align.CENTER)
                child.flush()
                child.rollback()
            assert initial.to_cdxml() == original
        target = Align.RIGHT if style.align != Align.RIGHT else Align.CENTER
        label.lettering = replace(style, bold=not style.bold, align=target)
        temporary = tx.flush()
        saved = temporary.to_cdxml()
        assert ink(temporary.to_svg()) != ink(initial.to_svg())
        label.lettering = style
        # Another surviving input means rollback of the whole draft cannot
        # recover the original overrides on this caption.
        label.translate(1.25, -0.5)
    assert temporary.to_cdxml() == saved
    node = etree.fromstring(board.to_cdxml().encode()).find(".//t")
    assert node.get("Justification") == justification
    assert node.find("s").get("face") == (str(face) if face is not None else None)
    assert (node.get("p") is None) == (placement == "box")
    assert ink(board.to_svg()) == ink(board.rebuild().to_svg())


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("factor", [0.5, 2])
def test_new_text_runs_precede_only_provisional_scale_metadata(opened, factor):
    def execute(observe):
        board = Canvas(unit="pt")
        label = board.add_page(width=490, height=320).text("abc", at=(24, 51), size=10)
        if opened:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            (label,) = board.find(Text)
        board.layout()
        with board.begin() as tx:
            label.scale(factor)
            if observe:
                draft = tx.flush()
                before = draft.to_cdxml()
            label.set_text("preview", Span("suffix", italic=True))
        if observe:
            assert draft.to_cdxml() == before
        node = etree.fromstring(board.to_cdxml().encode()).find(".//t")
        children = [(element.tag, element.get("Keyword"), element.text) for element in node]
        return children, ink(board.to_svg())

    assert execute(True) == execute(False)


@pytest.mark.parametrize("explicit", [False, True])
def test_paragraph_default_does_not_move_the_left_anchor(explicit):
    board = _source("baseline", "Left" if explicit else None, 0)
    text = board.get(3)
    original = text.lettering
    with board.begin() as tx:
        text.translate(1, 0)
        text.lettering = replace(
            original, paragraph=replace(original.paragraph, default_flow=TextFlow.RIGHT)
        )
        temporary = tx.flush()
        saved = temporary.to_cdxml()
        node = etree.fromstring(saved.encode()).find(".//t")
        assert node.get("Justification") == "Left"
        assert node.get("CaptionJustification") == "Right"
        assert Canvas.from_string(saved).get(3).lettering.align is Align.LEFT
        text.lettering = original
    assert temporary.to_cdxml() == saved
    node = etree.fromstring(board.to_cdxml().encode()).find(".//t")
    assert node.get("Justification") == ("Left" if explicit else None)
    assert node.get("CaptionJustification") is None
