"""A document's ID scopes share an admission path and a transaction boundary."""

from contextlib import ExitStack

import pytest
from lxml import etree
from tests.unit.observation.transactions.test_retained_services import attempt

from cdxml_om import CDXMLDocument, Font, MutationError
from cdxml_om.core.ids import IdManager, IdRegistry

NATIVE = (
    '<CDXML LabelFont="9"><fonttable><font id="9" name="A"/></fonttable>'
    '<page id="10"><graphic id="12"/><t id="13" p="10 20"><s font="9">label</s>'
    '<annotation Keyword="cdxml-om.level" Content="14"/></t>'
    '<vendor/><fragment><n id="14"/><n id="15"/><b id="16" B="14" E="15"/></fragment>'
    "</page></CDXML>"
)


@pytest.mark.parametrize("raw", [False, True])
@pytest.mark.parametrize(
    ("host", "name"),
    [
        ("CDXML", "id"),
        ("fonttable", "id"),
        ("s", "id"),
        ("vendor", "id"),
        ("graphic", "id"),
        ("b", "B"),
        ("annotation", "Content"),
    ],
)
def test_opaque_and_live_ids_and_reference_targets_never_gain_an_unrelated_owner(host, name, raw):
    doc = CDXMLDocument.from_string(NATIVE)
    root = doc.root.raw_element
    (element,) = root.iter(host)
    element.set(name, "1")
    if not raw:
        doc = CDXMLDocument.from_string(etree.tostring(root))
    saved = doc.to_string()
    with pytest.raises(MutationError, match="reserved|already exists"):
        doc.pages[0].graphics.create(id=1)
    with pytest.raises(MutationError, match="reserved|already exists"):
        doc.rename_id(doc.get(13), 1)
    assert doc.to_string() == saved
    assert doc.pages[0].graphics.create().id == 2
    doc.reindex()
    assert (doc.get(1) is not None) == (host == "graphic")


def test_table_identity_is_private_even_when_its_numbers_equal_document_ids():
    doc = CDXMLDocument.from_string(NATIVE)
    font = doc.fonts[0]
    graphic = doc.pages[0].graphics.create(id=9)
    assert doc.get(9) is graphic and doc.get(Font, 9) is None
    for current in (doc, CDXMLDocument.from_string(doc.to_string())):
        assert current.root.label_font_resource is current.fonts[0]
        assert current.get(13).runs[0].font_resource is current.fonts[0]
        assert current.get(9) is current.pages[0].graphics[1]
    with doc.transaction() as tx:
        doc.rename_font_id(font, 20)
        doc.rename_id(graphic, 20)
        tx.flush()
        assert doc.get(20) is graphic and doc.root.label_font_resource is font
        assert doc.get(13).runs[0].font_id == 20
        tx.rollback()
    assert doc.root.label_font_resource is font and font.id == 9
    assert doc.get(9) is graphic
    doc.rename_font_id(font, 20)
    doc.rename_id(graphic, 20)
    assert doc.get(20) is graphic and doc.root.label_font_resource is font


@pytest.mark.parametrize("owner", ["n", "vendor"])
def test_live_duplicate_cannot_redirect_references_before_a_reindex(owner):
    doc = CDXMLDocument.from_string(NATIVE)
    atom = doc.get(14)
    other = doc.get(15).raw_element if owner == "n" else doc.root.raw_element.find(".//vendor")
    other.set("id", "14")
    saved = doc.to_string()
    with pytest.raises(MutationError, match="ambiguous"):
        doc.rename_id(atom, 7)
    assert doc.to_string() == saved
    assert not doc.objects.ids.document.is_reserved(7)


@pytest.mark.parametrize("kind", ["object", "first font", "later font", "rename"])
def test_two_preflighted_batches_cannot_claim_the_same_slot(kind):
    ids = IdRegistry()
    table = etree.Element("fonttable")
    if kind == "later font":
        with ExitStack() as undo:
            ids.publish(table, ids.for_edit(table), undo)
            undo.pop_all()
    first, second = (ids.batch() for _ in range(2))
    for batch in (first, second):
        if kind == "rename":
            batch.claim(1)
        elif kind == "object":
            batch.assign(etree.Element("page"), "graphic", [(etree.Element("graphic"), None)])
        else:
            batch.assign(table, "font", [(etree.Element("font"), None)])
    # A cross-scope loser may not publish any otherwise valid claims.
    second.claim(4)
    with ExitStack() as undo:
        first.commit(undo)
        with pytest.raises(MutationError):
            second.commit(undo)
        assert not ids.document.is_reserved(4)
    assert ids.document.next_available() == 1


@pytest.mark.parametrize("target", ["document", "font", "publish", "forget"])
def test_bound_allocator_cannot_install_a_late_undo_outside_its_writer(target):
    doc = CDXMLDocument.from_string(NATIVE)
    ids = doc.objects.ids
    table = doc.font_table.raw_element
    local = ids.for_edit(table)
    with ExitStack() as external, pytest.raises(RuntimeError, match="active transaction"):
        if target == "forget":
            ids.forget_table(table, external)
        elif target == "publish":
            ids.publish(table, local, external)
        else:
            manager = local if target == "font" else ids.document
            manager.commit((1,), external)
    assert ids.for_edit(table) is local
    assert ids.document.next_available() == local.next_available() == 1


@pytest.mark.parametrize("place", ["thread", "task"])
@pytest.mark.parametrize("operation", ["reserve", "local", "cursor"])
def test_rejected_foreign_use_preserves_the_owners_batch_and_preview(place, operation):
    doc = CDXMLDocument.from_string(NATIVE)
    ids = doc.objects.ids
    table = doc.font_table.raw_element
    doc.reindex()
    with doc.transaction() as tx:
        batch = ids.batch()
        local = batch.local(table)
        cursor = local.candidates(set())
        assert next(cursor) == 1
        action = {
            "reserve": lambda: batch.reserve(local, [2]),
            "local": lambda: batch.local(table),
            "cursor": lambda: next(cursor),
        }[operation]
        assert attempt(place, action) == ("blocked", None)
        assert next(cursor) == 2
        batch.claim(2, table=table)
        batch.commit(doc.objects.__cdxml_transaction__)
        assert local.is_reserved(2)
        tx.rollback()
    assert not local.is_reserved(2)


@pytest.mark.parametrize("boundary", ["commit", "rollback", "reindex"])
def test_abandoned_batch_cannot_publish_into_the_next_unit_of_work(boundary):
    doc = CDXMLDocument.from_string(NATIVE)
    ids = doc.objects.ids
    if boundary == "reindex":
        batch = ids.batch()
        batch.claim(1)
        doc.reindex()
    else:
        with doc.transaction() as tx:
            batch = ids.batch()
            batch.claim(1)
            getattr(tx, boundary)()
    with doc.transaction():
        with pytest.raises(RuntimeError, match="ID batch"):
            batch.reserve(ids.document, [2])
        with pytest.raises(RuntimeError, match="ID batch"):
            batch.commit(doc.objects.__cdxml_transaction__)
        assert doc.pages[0].graphics.create().id == 1


def test_binding_and_allocation_services_cannot_be_replaced_or_mixed():
    doc, other = (CDXMLDocument.from_string(NATIVE) for _ in range(2))
    ids = doc.objects.ids
    with pytest.raises(AttributeError):
        ids.document = IdManager()
    with pytest.raises(AttributeError):
        doc.objects.ids = other.objects.ids
    with pytest.raises(MutationError):
        ids.batch().reserve(other.objects.ids.document, [1])
    with pytest.raises(MutationError):
        ids.for_edit(other.font_table.raw_element)
    assert doc.pages[0].graphics.create().id == other.pages[0].graphics.create().id == 1


def test_global_registry_binds_only_live_rows_and_releases_temporary_ids_on_rollback():
    doc = CDXMLDocument.from_string(NATIVE)
    old = doc.get(12)
    doc.rename_id(old, 17)
    ids = doc.objects.ids.document
    assert doc.get(17) is old and doc.get(12) is None
    assert ids.is_reserved(12)
    with doc.transaction() as tx:
        row = doc.pages[0].graphics.create()
        annotation = row.annotations.create(keyword="test")
        font = doc.font_table.fonts.create(name="independent")
        assert font.id == row.id == 1
        assert doc.get(1) is row and doc.get(2) is annotation
        doc.rename_id(row, 20)
        assert doc.get(20) is row and doc.get(1) is None
        assert doc.get(2) is annotation
        doc.delete(row)
        assert all(doc.get(key) is None and ids.is_reserved(key) for key in (1, 2, 20))
        tx.rollback()
    assert all(doc.get(key) is None and not ids.is_reserved(key) for key in (1, 2, 20))
    assert doc.get(17) is old and ids.is_reserved(12)
    assert doc.pages[0].graphics.create().id == 1
    assert doc.font_table.fonts.create(name="independent").id == 1
