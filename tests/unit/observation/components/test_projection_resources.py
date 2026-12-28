"""Ordinary resource edits remain legal outside an adapter's projection.

The injected rule exercises the adapter boundary without mutating the registry.
"""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Graphic
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.dependencies import SELF, Dependencies, Relation, ports
from cdxml_om.canvas.adapters.program import Update, derive, on
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.solve import Delta
from cdxml_om.geometry.effects import Effect

_SOURCE = (
    '<CDXML><colortable><color r="1" g="0" b="0"/><color r="0" g="0.25" b="1"/></colortable>'
    '<fonttable><font id="3" name="Arial"/><font id="6" name="Courier"/></fonttable>'
    '<page id="1" BoundingBox="0 0 250 150"><graphic id="2" GraphicType="Rectangle" '
    'BoundingBox="10 10 90 50"/><t id="3" p="75 90"><s color="2" font="3">X</s></t></page></CDXML>'
)
_OPERATIONS = ("move_color", "rename_font_id", "delete_color", "delete_font")


def _edit(doc, operation):
    if operation == "move_color":
        doc.move_color(doc.colors[-1], 2)
    elif operation == "rename_font_id":
        doc.rename_font_id(doc.fonts[0], 7)
    elif operation == "delete_color":
        doc.delete_resource(doc.colors[-1])
    else:
        doc.delete_resource(doc.fonts[-1])


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_ordinary_resource_edits_preserve_references(operation):
    doc = CDXMLDocument.from_string(_SOURCE)
    before, svg = doc.to_string(), doc.to_svg(strict=True)
    _edit(doc, operation)
    assert doc.to_string() != before
    assert not doc.validate().errors
    assert doc.to_svg(strict=True) == svg
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == svg


@pytest.mark.parametrize("operation", _OPERATIONS)
@pytest.mark.parametrize("scope", ["initial", "derive", "action", "append_resources"])
def test_component_rules_cannot_rewrite_document_resource_tables(operation, scope):
    board = Canvas.from_string(_SOURCE, unit="pt")
    board.layout()
    ctx = board._session._ctx
    box = board.get(2)
    before = ctx.doc.to_string()

    def calculate(item, context, delta):
        _edit(context.doc, operation)
        return {"line_width": 2}

    def project(item, context, delta):
        context.native(item, Graphic).line_width = 1.75
        _edit(context.doc, operation)

    if scope in ("initial", "derive"):
        rule = derive(calculate, Control.SIZE, writes=(Graphic.line_width,))
    else:
        writes = ports(Graphic.line_width)
        if scope == "append_resources":
            writes |= ports(Relation.RESOURCES)
        rule = on(project, Control.SIZE, depends=Dependencies(SELF, writes, Effect.DRAWING))
    update = Update.compile({Control.SIZE}, (rule,), ())
    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch():
        if scope == "initial":
            update.initial(box, ctx)
        else:
            update(box, ctx, Delta(Change({Control.SIZE: box.size})))
    assert ctx.doc.to_string() == before
    box.color = "red"
    assert not board.to_document().validate().errors
    assert 'stroke="#ff0000"' in board.to_svg()
