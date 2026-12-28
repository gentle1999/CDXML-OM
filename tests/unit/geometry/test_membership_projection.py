"""Visibility, insertion order and resource bindings on a previously measured sheet."""

import pytest

from cdxml_om import CDXMLDocument, Graphic, GraphicType
from cdxml_om.geometry import resolve_page


def _compare_fresh(doc, *, strict=True):
    page = doc.pages[0]
    snapshot = resolve_page(page)
    saved = doc.to_string()
    svg = doc.to_svg(strict=strict)
    doc.clear_geometry_cache()
    assert resolve_page(page) == snapshot
    assert doc.to_svg(strict=strict) == svg
    assert doc.to_string() == saved
    again = CDXMLDocument.from_string(saved)
    assert again.to_svg(strict=strict) == svg
    assert [issue.message for issue in resolve_page(again.pages[0]).issues] == [
        issue.message for issue in snapshot.issues
    ]


@pytest.mark.parametrize("cell", [False, True])
def test_repeated_batch_appends_keep_existing_edges_and_hidden_slots(cell):
    body = '<group id="2"><group id="3"/></group>'
    if cell:
        body = f'<table id="4"><page id="5" BoundsInParent="0 0 420 170">{body}</page></table>'
    doc = CDXMLDocument.from_string(f'<CDXML><page id="1">{body}</page></CDXML>')
    parent = doc.get(3)
    sheet = doc.get(5 if cell else 1)
    doc.to_svg(strict=True)
    graphics = []
    for count in (1, 2, 3, 4, 5, 8, 9, 16, 17, 32, 33):
        graphics.extend(
            parent.graphics.create_many(
                [
                    dict(
                        graphic_type=GraphicType.LINE,
                        bounding_box=(10 + 10 * i, 20, 15 + 10 * i, 30),
                        visible=i % 4 != 0,
                    )
                    for i in range(len(graphics), count)
                ]
            )
        )
        current = resolve_page(sheet)
        visible = [mark for i, mark in enumerate(graphics) if i % 4]
        assert [item for item in current.items if isinstance(item, Graphic)] == visible
        if visible:
            assert parent.geometry.bounds.right == current[visible[-1]].frame.right
        else:
            assert parent.geometry.bounds is None
        assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == doc.to_svg(
            strict=True
        )
    graphics[0].visible = graphics[-1].visible = True
    assert parent.geometry.bounds.left < 10
    assert parent.geometry.bounds.right > 335
    assert graphics[0] not in current.items and graphics[-1] not in current.items
    _compare_fresh(doc)


def test_multiple_visibility_edits_recover_original_order_and_stored_parent_frame():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1" BoundingBox="0 0 200 100">'
        '<group id="2"><graphic id="3" GraphicType="Line" BoundingBox="20 30 70 30"/>'
        '<t id="4" p="55 70"><s>middle</s></t></group>'
        '<graphic id="5" GraphicType="Line" BoundingBox="110 40 160 40"/></group>'
        "</page></CDXML>"
    )
    page = doc.pages[0]
    original = resolve_page(page)
    svg = doc.to_svg(strict=True)
    left, text, right = (doc.get(i) for i in (3, 4, 5))
    for item in (left, right, text):
        item.visible = False
    assert page.geometry.bounds is None
    assert not resolve_page(page).items
    hidden = doc.get(2).graphics.create(
        graphic_type=GraphicType.LINE, bounding_box=(30, 35, 50, 35), visible=False
    )
    assert not resolve_page(page).items
    for item in (right, text, hidden, left):
        item.visible = True
    hidden.visible = False
    assert tuple(resolve_page(page).items) == tuple(original.items)
    assert page.geometry.bounds == original.bounds
    assert doc.to_svg(strict=True) == svg
    _compare_fresh(doc)


@pytest.mark.parametrize("repair_hidden", [True, False])
def test_new_palette_and_font_rows_replace_only_the_rebound_missing_references(repair_hidden):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1"><t id="2" p="15 25">'
        '<s font="42" color="49">glyph</s></t></group></page></CDXML>'
    )
    page = doc.pages[0]
    old = resolve_page(page)
    assert any("missing color 49" in issue.message for issue in old.issues)
    assert any("missing font 42" in issue.message for issue in old.issues)
    text = doc.get(2)
    text.visible = False
    assert not resolve_page(page).issues
    if not repair_hidden:
        text.visible = True
        assert resolve_page(page).issues == old.issues
    red = doc.get_or_create_color(1, 0, 0)
    font = doc.get_or_create_font("Courier New")
    text.runs[0].font_resource = font
    text.runs[0].color_resource = red
    text.visible = True
    svg = doc.to_svg(strict=True)
    assert "Courier New" in svg and "#ff0000" in svg
    assert not resolve_page(page).issues
    _compare_fresh(doc)


def test_appending_beside_an_unreadable_mark_keeps_only_current_diagnostics():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="1"><graphic id="2" GraphicType="Line" '
        'BoundingBox="10 15 50"/></group></page></CDXML>'
    )
    page = doc.pages[0]
    broken = doc.get(2)
    assert any(issue.source is broken for issue in resolve_page(page).issues)
    added = doc.get(1).graphics.create(graphic_type=GraphicType.LINE, bounding_box=(10, 60, 30, 80))
    assert added in resolve_page(page).items
    _compare_fresh(doc, strict=False)
    broken.visible = False
    assert added in resolve_page(page).items
    assert not resolve_page(page).issues
    broken.visible = True
    assert any(issue.source is broken for issue in resolve_page(page).issues)
    broken.bounding_box = (10, 15, 50, 60)
    assert not resolve_page(page).issues
    _compare_fresh(doc)
