"""Provisional resources must live no longer than their drawing revision."""

from __future__ import annotations

from contextlib import nullcontext

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("target", [1, 2])
def test_aborted_color_reused_on_same_or_other_sheet(imported, warm, target):
    canvas = Canvas(unit="pt")
    for _ in range(2):
        canvas.add_page(width=130, height=110).text("base", at=(15, 30))
    original = canvas.to_cdxml()
    if imported:
        canvas = Canvas.from_string(original, unit="pt")
    if warm:
        for number in (1, 2):
            canvas.to_svg(page=number)
    first = canvas.pages[0]
    with canvas.transaction() as tx:
        first.text("temporary", at=(35, 58), color="#abc123")
        trial = tx.flush()
        assert "#abc123" in trial.to_svg()
        trial.to_svg(page=2)
        first.text("extra", at=(65, 60), color="#d11337")
        assert "#d11337" in canvas.to_svg()
        tx.rollback()

    canvas.pages[target - 1].line((20, 70), (80, 70), color="#4589ae")
    result = canvas.layout()
    svg = result.to_svg(page=target)
    assert "#4589ae" in svg and "#abc123" not in svg
    assert "temporary" not in result.to_cdxml() and "extra" not in result.to_cdxml()
    assert "#abc123" in trial.to_svg() and "#d11337" not in trial.to_svg()
    assert svg == Canvas.from_string(result.to_cdxml()).to_svg(page=target)


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("target", [1, 2])
@pytest.mark.parametrize("fail", [False, True])
def test_resource_table_and_svg_survive_reuse_of_provisional_ids(warm, target, fail):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><t id="2" p="10 25"><s>first</s></t></page>'
        '<page><t id="4" p="10 25"><s>second</s></t></page></CDXML>'
    )
    original = doc.to_string()
    if warm:
        for number in (1, 2):
            doc.to_svg(page=number)
    first = doc.get(2)
    run = first.runs[0]
    with pytest.raises(ArithmeticError) if fail else nullcontext():
        with doc.transaction() as tx:
            run.font_resource = doc.get_or_create_font("Courier New")
            run.color_resource = doc.get_or_create_color(0.75, 0.875, 0.125)
            tx.flush()
            assert "Courier New" in doc.to_svg()
            run.font_resource = doc.get_or_create_font("Consolas")
            run.color_resource = doc.get_or_create_color(0.8, 0.7, 0.5)
            assert "Consolas" in doc.to_svg()
            if fail:
                raise ArithmeticError
            tx.rollback()

    assert first is doc.get(2) and first.runs[0] is run
    assert doc.to_string() == original
    with doc.transaction():
        run = doc.get(target * 2).runs[0]
        run.font_resource = doc.get_or_create_font("Times New Roman")
        run.color_resource = doc.get_or_create_color(0.125, 0.25, 0.5)
    svg = doc.to_svg(page=target)
    assert "Times New Roman" in svg and "#204080" in svg
    assert svg == CDXMLDocument.from_string(doc.to_string()).to_svg(page=target)
