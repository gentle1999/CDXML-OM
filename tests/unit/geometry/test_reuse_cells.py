"""Sparse changes retain table boundaries, neighboring pages and document defaults."""

from __future__ import annotations

import pytest
from tests.unit.geometry.test_reuse_controls import check_fresh, observe
from tests.unit.geometry.test_sparse_geometry import IndexedOnly

from cdxml_om import CDXMLDocument
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.style import DrawingStyle


def table_document():
    cells = "".join(
        f'<page id="{i + 10}" BoundsInParent="{i * 80} 0 {i * 80 + 80} 40">'
        f'<t id="{i + 200}" p="10 25"><s font="3">Cell {i}</s></t></page>'
        for i in range(100)
    )
    return CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="3" name="Arial" charset="iso-8859-1"/></fonttable>'
        '<colortable><color r="1" g="0" b="0"/></colortable>'
        '<page><table id="1"><page id="2" BoundsInParent="0 0 8050 45">'
        f'<table id="3">{cells}</table></page></table>'
        '<t id="4" p="10 100"><s font="3" color="2">Outer</s></t></page></CDXML>'
    )


@pytest.mark.parametrize("edit", ["content", "size", "color", "outer", "cell"])
def test_a_single_control_under_nested_tables_does_not_measure_neighboring_cells(edit, monkeypatch):
    doc = table_document()
    page, outer, peer, item = doc.pages[0], doc.get(2), doc.get(11), doc.get(256)
    drawing = doc._fields.layout.model.drawing
    first = resolve_page(page)
    initial = doc.to_svg(strict=True)
    nested = first.cells[outer]
    sibling = nested.cells[peer]
    table = drawing.page(outer)
    table.cells = IndexedOnly(table.cells)
    drawing._snapshots = IndexedOnly(drawing._snapshots)
    with monkeypatch.context() as hooks:
        hooks.setattr(
            DrawingStyle, "_resources", lambda *_: pytest.fail("reloaded unchanged resources")
        )
        calls = observe(hooks)
        if edit == "size":
            item.runs[0].size = 15
        elif edit == "content":
            item.runs[0].content = "Updated"
        elif edit == "color":
            item.runs[0].color = 2
        elif edit == "outer":
            item = doc.get(4)
            item.rotation_angle = 45
        else:
            item.parent.bounds_in_parent = (40, 40, 90, 60)
            item = doc.get(3)
        assert doc.to_svg(strict=True) != initial
        assert calls == {item: 1}
        assert resolve_page(peer) is sibling
    plan = drawing.page(outer)
    plan.cells = {member: child for member, child in dict.items(plan.cells)}
    fresh = resolve_page(page)
    assert fresh is not first
    assert (fresh.cells[outer] is nested) == (edit == "outer")
    assert fresh.cells[outer].cells[peer] is sibling
    doc.clear_geometry_cache()
    assert resolve_page(page) == fresh
    check_fresh(doc)


def test_resource_edits_are_visible_to_inherited_and_explicit_glyphs():
    doc = table_document()
    doc.pages[0].color = 2
    assert "#ff0000" in doc.to_svg(strict=True)
    doc.colors[0].g = 1
    svg = doc.to_svg(strict=True)
    assert "#ffff00" in svg and "#ff0000" not in svg
    doc.fonts[0].name = "Courier New"
    assert "Courier New" in doc.to_svg(strict=True)
    doc.get(256).runs[0].content = "warm"
    assert "#ffff00" in doc.to_svg(strict=True)
    check_fresh(doc)


def test_a_warm_sheet_requests_only_changed_layer_entries(monkeypatch):
    doc = table_document()
    doc.to_svg(strict=True)
    actual = PagePlan.resolve
    item = doc.get(4)

    def guarded(plan, key):
        assert key is item
        return actual(plan, key)

    with monkeypatch.context() as hooks:
        hooks.setattr(PagePlan, "resolve", guarded)
        item.runs[0].size = 15
        item.runs[0].content = "edited in place"
        assert "edited in place" in doc.to_svg(strict=True)
    check_fresh(doc)


def test_new_cell_diagnostics_follow_table_order_and_disappear_when_repaired():
    doc = table_document()
    page = doc.pages[0]
    original = resolve_page(page)
    assert not original.issues
    for number in (278, 213):
        doc.get(number).runs[0].color = number
    damaged = resolve_page(page)
    assert damaged.issues
    assert "213" in damaged.issues[0].message and "278" in damaged.issues[1].message
    doc.clear_geometry_cache()
    assert resolve_page(page) == damaged
    for number in (278, 213):
        doc.get(number).runs[0].color = 2
    assert not resolve_page(page).issues
    check_fresh(doc)
