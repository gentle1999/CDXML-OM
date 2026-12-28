"""The same transaction handle has a distinct flush result for each editing surface."""

from typing import assert_type

from cdxml_om import CDXMLDocument, Transaction
from cdxml_om.canvas import Canvas, Drawing


def edit(canvas: Canvas, document: CDXMLDocument) -> None:
    assert_type(canvas.in_transaction, bool)
    assert_type(document.in_transaction, bool)
    with canvas.transaction() as drawing:
        assert_type(drawing, Transaction[Drawing])
        assert_type(drawing.flush(), Drawing)
        assert_type(canvas.flush(), Drawing)
    with document.transaction() as typed:
        assert_type(typed, Transaction[None])
        assert_type(typed.active, bool)
        typed.flush()
    manual = canvas.begin()
    assert_type(manual, Transaction[Drawing])
    manual.commit()
    changes = document.begin()
    assert_type(changes, Transaction[None])
    changes.rollback()
