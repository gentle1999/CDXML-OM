"""Only imported explicit pen overrides survive a temporary bold line type."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas


def _shaft(kind, width):
    if width == "new":
        board = Canvas(unit="pt")
        group = board.add_page(width=240, height=180).group(at=(15, 20))
        if kind == "line":
            item = group.line((20, 30), (85, 31))
        elif kind == "pair":
            item = group.equilibrium_arrow(at=(80, 30), length=42)
        else:
            item = group.arrow((20, 30), (85, 31))
        return board, item

    tag = 'graphic GraphicType="Line" BoundingBox="85 31 20 30"'
    if kind != "line":
        tag = 'arrow Head3D="85 31 0" Tail3D="20 30 0"'
    if kind == "pair":
        tag += ' ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft" ArrowShaftSpacing="200"'
    source = ' BoldWidth="2.75"' if width == "custom" else ""
    board = Canvas.from_string(
        '<CDXML BoldWidth="3.5"><page BoundingBox="0 0 240 180"><group id="1"><group>'
        f'<{tag} id="2" LineWidth="0.8"{source}/></group></group></page></CDXML>',
        unit="pt",
    )
    return board, board.get(2)


@pytest.mark.parametrize("kind", ["line", "arrow", "pair"])
@pytest.mark.parametrize("width", ["new", "custom", "inherited"])
@pytest.mark.parametrize("zoom", ["direct", "inherited", "none"])
def test_the_source_owns_its_inactive_width_even_after_a_scaled_preview(kind, width, zoom):
    def draw(read):
        board, shaft = _shaft(kind, width)
        with board.transaction() as tx:
            shaft.pattern = "bold"
            shaft.stroke_width = 1.5
            if read:
                before = tx.flush()
                raw = before.to_cdxml()
                assert 'BoldWidth="1.5"' in raw
            if zoom == "direct":
                shaft.scale(1.5)
            if zoom == "inherited":
                shaft.parent.scale(1.5)
            shaft.pattern = "dashed"
            shaft.stroke_width = 1.25
        if read:
            assert before.to_cdxml() == raw
        result = board.layout()
        native = result.to_document().get(board.object_id(shaft))
        assert native.line_width == pytest.approx(1.25 if zoom == "none" else 1.875)
        assert native.bold_width == (2.75 if width == "custom" else None)
        image = svg_without_cdxml_ids(result.to_svg())
        rebuilt = board.rebuild()
        assert image == svg_without_cdxml_ids(rebuilt.to_svg())
        other = rebuilt.to_document().find(type(native))[0]
        assert (other.line_width, other.bold_width) == (native.line_width, native.bold_width)
        return image

    assert draw(True) == draw(False)
