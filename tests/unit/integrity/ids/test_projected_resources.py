"""A projected style uses the same selectors as the original resource field."""

from __future__ import annotations

import pytest
from tests.exports import marked_cdxml
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import BuiltinColor, CDXMLDocument, ResourceResolutionError
from cdxml_om.canvas import Canvas
from cdxml_om.geometry import resolve_page
from cdxml_om.svg import SVGRenderError


@pytest.mark.parametrize("scope", ["text", "run", "line"])
@pytest.mark.parametrize(
    ("index", "color", "ink"),
    [
        (0, BuiltinColor.BLACK, "#000000"),
        (1, BuiltinColor.WHITE, "#ffffff"),
        (2, BuiltinColor.WHITE, "#ffffff"),
        (3, BuiltinColor.BLACK, "#000000"),
    ],
)
def test_implicit_palette_is_stable_before_during_and_after_table_creation(
    scope, index, color, ink
):
    paint = f' color="{index}"'
    body = (
        f'<t id="2" p="17 25"{paint if scope == "text" else ""}>'
        f'<s size="12"{paint if scope == "run" else ""}>Hi</s></t>'
    )
    if scope == "line":
        body = f'<graphic id="2" GraphicType="Line" BoundingBox="17 25 90 25"{paint}/>'
    doc = CDXMLDocument.from_string(
        f'<CDXML><page id="1" BoundingBox="0 0 160 90">{body}</page></CDXML>'
    )
    source = doc.to_string()
    owner = doc.get(2).runs[0] if scope == "run" else doc.get(2)
    assert owner.color_resource is color
    assert not resolve_page(doc.pages[0]).issues
    expected = doc.to_svg(strict=True)
    assert f'{"stroke" if scope == "line" else "fill"}="{ink}"' in expected
    board = Canvas.from_document(doc)
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())
    assert doc.to_string() == source
    assert board.to_cdxml() == marked_cdxml(doc)
    with doc.transaction() as tx:
        doc.get_or_create_color(1, 0.25, 0.5)
        tx.flush()
        assert doc.to_svg(strict=True) == expected
        if index >= 2:
            assert owner.color_resource is doc.colors[index - 2]
        tx.rollback()
    assert owner.color_resource is color and doc.color_table is None
    assert doc.to_string() == source and doc.to_svg(strict=True) == expected


@pytest.mark.parametrize("primary", ["Times New Roman", "Verdana"])
@pytest.mark.parametrize("scope", ["CaptionFont", "LabelFont"])
@pytest.mark.parametrize("explicit", [True, False])
def test_ambiguous_font_is_never_picked_by_document_order(scope, primary, explicit):
    first, second = "Times New Roman", "Verdana"
    if primary == second:
        first, second = second, first
    link = ' font="7"' if explicit else ""
    doc = CDXMLDocument.from_string(
        f'<CDXML {scope}="7"><fonttable><font id="7" name="{first}"/>'
        f'<font id="7" name="{second}"/></fonttable>'
        '<page id="7" BoundingBox="0 0 160 90">'
        f'<t id="2" p="17 25"><s size="12"{link}>Hi</s></t></page></CDXML>'
    )
    source = doc.to_string()
    with pytest.raises(ResourceResolutionError, match="multiple Font"):
        if scope == "LabelFont":
            _ = doc.root.label_font_resource
        else:
            _ = doc.root.caption_font_resource
    with pytest.raises(SVGRenderError):
        doc.to_svg(strict=True)
    actual = doc.to_svg(strict=False, frame="page", padding=0)
    assert first not in actual and second not in actual
    board = Canvas.from_document(doc)
    assert doc.get(7) is doc.pages[0]
    assert doc.to_string() == source
    assert board.to_cdxml() == marked_cdxml(doc)
    rebuilt = board.rebuild()
    assert first not in rebuilt.to_cdxml() and second not in rebuilt.to_cdxml()
    assert svg_without_cdxml_ids(actual) == svg_without_cdxml_ids(
        rebuilt.to_svg(frame="page", padding=0)
    )
    assert doc.validate().errors


def test_missing_row_in_an_existing_palette_cannot_use_the_absent_table_defaults():
    doc = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="0.5" g="0.25" b="1"/></colortable>'
        '<page id="1"><t id="2" p="17 25"><s color="3">Hi</s></t></page></CDXML>'
    )
    with pytest.raises(ResourceResolutionError):
        _ = doc.get(2).runs[0].color_resource
    with pytest.raises(SVGRenderError, match="missing color 3"):
        doc.to_svg(strict=True)
