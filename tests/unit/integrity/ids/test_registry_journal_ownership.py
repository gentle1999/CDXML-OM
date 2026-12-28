"""Only the document writer can install, transfer and close an ID journal."""

from contextlib import ExitStack, nullcontext

import pytest
from tests.unit.observation.transactions.test_retained_services import attempt

from cdxml_om import CDXMLDocument

SOURCE = '<CDXML><page id="9"/></CDXML>'


@pytest.mark.parametrize("inside", [True, False])
@pytest.mark.parametrize("entry", ["recording", "transaction", "commit"])
def test_an_external_exit_stack_cannot_adopt_document_reservations(inside, entry):
    doc = CDXMLDocument.from_string(SOURCE)
    objects = doc.objects
    with ExitStack() as external:
        with doc.transaction() if inside else nullcontext():
            if entry == "transaction":
                with pytest.raises(AttributeError):
                    objects.transaction = external
            elif entry == "recording":
                with pytest.raises(RuntimeError, match="active transaction"):
                    with objects.recording(external):
                        objects.ids.document.reserve(1)
            else:
                with pytest.raises(RuntimeError, match="active transaction"):
                    objects.ids.document.commit([1], external)
            assert doc.pages[0].graphics.create().id == 1
        assert objects.transaction is None
    assert doc.get(1) is doc.pages[0].graphics[0]
    assert objects.ids.document.allocate() == 2


@pytest.mark.parametrize("place", ["task", "thread"])
def test_retained_transaction_observer_cannot_end_or_drain_the_writer(place):
    doc = CDXMLDocument.from_string(SOURCE)
    ids = doc.objects.ids.document
    with doc.transaction() as tx:
        item = doc.pages[0].graphics.create()
        observer = doc.objects.transaction
        assert not hasattr(observer, "pop_all")
        assert observer.active
        assert attempt(place, observer.close) == ("blocked", None)
        with pytest.raises(RuntimeError, match="document writer"):
            observer.close()
        tx.flush()
        assert doc.get(1) is item and ids.is_reserved(1)
    assert not observer.active
    with doc.transaction() as tx:
        observer.close()
        assert ids.allocate() == 2
        tx.rollback()
    assert doc.get(1) is item and ids.next_available() == 2


@pytest.mark.parametrize("imported", [True, False])
def test_first_row_and_direct_reservations_share_an_initially_empty_table(imported):
    doc = CDXMLDocument.from_string(
        SOURCE.replace("<CDXML>", "<CDXML><fonttable/>") if imported else SOURCE
    )
    table = doc.font_table if imported else doc.create_font_table()
    raw = table.raw_element
    doc.reindex()
    ids = doc.objects.ids
    scope = ids.for_edit(raw)
    with doc.transaction() as tx:
        assert scope.allocate() == 1
        assert table.fonts.create(name="A").id == 2
        tx.rollback()
    assert ids.for_edit(raw) is scope
    assert table.fonts.create(name="B").id == 1


def test_a_cancelled_table_cannot_allocate_for_the_next_table():
    doc = CDXMLDocument.from_string(SOURCE)
    ids = doc.objects.ids
    with doc.transaction() as tx:
        doc.get_or_create_font("discard")
        (manager,) = ids._local.values()
        tx.rollback()
    assert not ids._local
    with pytest.raises(RuntimeError, match="attached"):
        manager.allocate()
    assert doc.get_or_create_font("new").id == 1
