"""Claim a live editor before handing its tree or indexes to a long-running operation."""

from __future__ import annotations

import pytest
from tests.unit.integrity.transactions.interruption import each_interruption, foreign, interrupt

from cdxml_om import CDXMLDocument, Point2D, svg
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.session import Session
from cdxml_om.canvas.changes import Journal
from cdxml_om.core import document
from cdxml_om.core.editing.fields import FieldWriter
from cdxml_om.core.editing.geometry import GeometryEditor
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.core.editing.references import ReferenceEditor
from cdxml_om.core.editing.tree import TreeEditor
from cdxml_om.core.ids.index import ElementIndex
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.registry.membership import MemberIndex
from cdxml_om.core.transactions import Access

SOURCE = '<CDXML><page BoundingBox="0 0 90 70"><t id="1" p="3 4"><s>a</s></t></page></CDXML>'


def during(monkeypatch, cls, name, visit, operation):
    original = getattr(cls, name)
    reached = False

    def pause(*args, **kwargs):
        nonlocal reached
        if not reached:
            reached = True
            visit()
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(cls, name, pause)
        operation()
    assert reached, name


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize(
    "name",
    [
        "to_string",
        "to_file",
        "to_svg",
        "copy",
        "validate",
        "find",
        "members",
        "lookup",
        "geometry",
        "pending",
        "attributes",
        "translate",
        "assign",
        "append",
        "rename",
    ],
)
def test_native_operation_cannot_be_overtaken_by_a_new_writer(monkeypatch, tmp_path, visitor, name):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(1)
    held = text.geometry
    rows = doc.pages[0].texts
    independent = doc.copy()
    registry = doc.objects
    lookup = registry.by_id
    if name == "pending":
        held.translate(2, 0)

    def attempt():
        assert independent.get(1).position == Point2D(3, 4)
        with pytest.raises(RuntimeError, match="thread or task"), doc.transaction():
            pytest.fail("started a new transaction while a live operation was in progress")
        for call in (
            lambda: held.translate(6, 1),
            lambda: setattr(text, "position", (9, 10)),
            lambda: rows.create(position=(12, 3)),
            lambda: doc.rename_id(text, 9),
            lambda: lookup(1),
            lambda: text.position,
            lambda: len(rows),
            doc.to_string,
        ):
            with pytest.raises(RuntimeError, match="thread or task"):
                call()

    def visit():
        # The local owner may read again. Neither the lock nor this call
        # should block an independent document, including a detached copy.
        assert doc.get(1) is text and len(rows) == 1
        assert "a" in doc.to_string()
        foreign(visitor, attempt)

    target = tmp_path / "accepted.cdxml"
    operations = {
        "to_string": (document, "serialize_cdxml", doc.to_string),
        "to_file": (document, "write_cdxml", lambda: doc.to_file(target)),
        "to_svg": (svg, "render_page", doc.to_svg),
        "copy": (document, "clone_tree", doc.copy),
        "validate": (GeometrySession, "output", doc.validate),
        "find": (ObjectRegistry, "__cdxml_candidates__", lambda: doc.find(type(text))),
        "members": (MemberIndex, "members", lambda: len(rows)),
        "lookup": (ElementIndex, "matches", lambda: lookup(1)),
        "geometry": (GeometryEditor, "_selection", lambda: held.position),
        "pending": (GeometrySession, "require_field", lambda: text.position),
        "attributes": (GeometrySession, "attributes", lambda: text.raw_attributes),
        "translate": (GeometrySession, "edit", lambda: held.translate(2, 0)),
        "assign": (FieldWriter, "write_field", lambda: setattr(text, "position", (5, 4))),
        "append": (TreeEditor, "create_many", lambda: rows.create(position=(12, 3))),
        "rename": (ReferenceEditor, "rename_id", lambda: doc.rename_id(text, 7)),
    }
    cls, method, run = operations[name]
    during(monkeypatch, cls, method, visit, run)
    assert not doc.in_transaction
    assert doc.get(7 if name == "rename" else 1) is text
    assert len(rows) == (2 if name == "append" else 1)
    expected_x = 5 if name in ("translate", "pending", "assign") else 3
    assert text.position == Point2D(expected_x, 4)
    if name == "to_file":
        assert CDXMLDocument.from_file(target).to_string() == doc.to_string()
    with doc.transaction() as tx:
        held.translate(1, 0)
        tx.flush()
        assert doc.copy().texts[0].position.x == expected_x + 1
    assert text.position.x == expected_x + 1


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize("action", ["get", "number", "pending", "outstanding"])
def test_retained_canvas_query_cannot_straddle_a_write(monkeypatch, visitor, action):
    board = Canvas(unit="pt")
    page = board.add_page(width=90, height=70)
    text = page.text("a", at=(3, 4))
    board.layout()
    key = board.object_id(text)
    edits = page.units.changes
    text.translate(3, 0)

    def attempt():
        with pytest.raises(RuntimeError, match="thread or task"), board.transaction():
            pytest.fail("transaction overtook an active index query")

    operations = {
        "get": (Session, "get", lambda: board.get(key)),
        "number": (Session, "object_id", lambda: board.object_id(text)),
        "pending": (Journal, "pending", lambda: edits.pending(page)),
        "outstanding": (Journal, "outstanding", lambda: edits.outstanding(page)),
    }
    cls, name, run = operations[action]
    during(monkeypatch, cls, name, lambda: foreign(visitor, attempt), run)
    assert board.get(key) is text and edits.change(text) is not None
    assert board.to_document().texts[0].position == Point2D(6, 4)


@pytest.mark.parametrize("visitor", ["thread", "task"])
@pytest.mark.parametrize("mode", ["layout", "export", "rebuild"])
def test_canvas_export_retains_exclusive_access_until_completion(monkeypatch, visitor, mode):
    board = Canvas(unit="pt")
    page = board.add_page(width=150, height=150)
    text = page.text("a", at=(3, 4))
    before = board.layout()
    old = before.to_cdxml()
    independent = before.to_document()
    text.translate(5, 2)

    def attempt():
        assert independent.to_string() == old
        for call in (lambda: board.unit, lambda: text.position, lambda: page.children, board.begin):
            with pytest.raises(RuntimeError, match="thread or task"):
                call()

    run = {"layout": board.layout, "export": board.to_cdxml, "rebuild": board.rebuild}[mode]
    during(monkeypatch, Session, "_commit", lambda: foreign(visitor, attempt), run)
    assert before.to_cdxml() == old
    assert board.to_document().texts[0].position == Point2D(8, 6)


def interrupt_export(*, stop):
    doc = CDXMLDocument.from_string(SOURCE)
    visits = interrupt(doc.to_string, Access.__module__, stop)
    assert not doc._access.claim.locked()

    def edit():
        with doc.transaction():
            doc.get(1).geometry.translate(1, 0)

    foreign("thread", edit)
    assert doc.get(1).position == Point2D(4, 4)
    return visits


def test_interrupting_a_short_claim_releases_the_editor():
    each_interruption(interrupt_export)
