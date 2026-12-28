"""Conversions of user values run inside the operation that consumes them."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.canvas import Canvas

SOURCE = '<CDXML><page><t id="1" p="3 4"><s>a</s></t></page></CDXML>'


@pytest.mark.parametrize("decision", ["commit", "rollback", "flush"])
@pytest.mark.parametrize("operation", ["field", "position", "translate", "rotate", "batch", "file"])
def test_conversion_cannot_end_or_flush_a_manual_transaction(tmp_path, operation, decision):
    doc = CDXMLDocument.from_string(SOURCE)
    source = doc.to_string()
    text = doc.get(1)
    rows = doc.pages[0].texts
    target = tmp_path / "preview.cdxml"
    tx = doc.begin()
    text.geometry.translate(1, 1)
    close = getattr(tx, decision)

    class Number(float):
        def __float__(self):
            close()
            return super().__float__()

    class Point(tuple):
        def __iter__(self):
            close()
            return super().__iter__()

        def __getitem__(self, key):
            close()
            return super().__getitem__(key)

    class Path:
        def __fspath__(self):
            close()
            return str(target)

    def values():
        close()
        yield {"position": (8, 4)}

    actions = {
        "field": lambda: setattr(text, "position", Point((8, 4))),
        "position": lambda: setattr(text.geometry, "position", Point((8, 4))),
        "translate": lambda: text.geometry.translate(Number(5), 0),
        "rotate": lambda: text.geometry.rotate(Number(45)),
        "batch": lambda: rows.create_many(values()),
        "file": lambda: doc.to_file(Path()),
    }
    with pytest.raises(RuntimeError, match="uncommitted operation"):
        actions[operation]()
    assert tx.active and doc.in_transaction
    assert text.position == Point2D(4, 5) and len(rows) == 1 and not target.exists()
    tx.rollback()
    assert not tx.active and doc.to_string() == source
    with doc.transaction():
        text.geometry.translate(2, 3)
    assert rows[0] is text and text.position == Point2D(5, 7)


@pytest.mark.parametrize("decision", ["commit", "rollback", "flush"])
@pytest.mark.parametrize("stage", ["path", "detached"])
def test_canvas_export_keeps_the_transaction_until_the_consumer_finishes(tmp_path, decision, stage):
    board = Canvas(unit="pt")
    label = board.add_page(width=90, height=70).text("before", at=(18, 20))
    source = board.to_cdxml()
    target = tmp_path / "draft.cdxml"
    tx = board.begin()
    label.value = "draft"
    preview = tx.flush()
    preview.detach()
    close = getattr(tx, decision)

    class Target:
        def __fspath__(self):
            close()
            return str(target)

    class Page(int):
        def __ge__(self, other):
            if not board._transactions.flushing:
                close()
            return super().__ge__(other)

    with pytest.raises(RuntimeError, match="uncommitted operation"):
        if stage == "path":
            board.save(Target())
        else:
            board.to_svg(page=Page(1))
    assert tx.active and label.value == "draft" and not target.exists()
    tx.rollback()
    assert board.to_cdxml() == source and "draft" in preview.to_cdxml()
