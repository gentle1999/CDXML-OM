"""Allocation, scoped batches and host journal ownership."""

from contextlib import ExitStack
from itertools import islice

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.core.errors import IDAllocationError
from cdxml_om.core.ids import IdManager, IdRegistry
from cdxml_om.core.values import LEVEL_REFERENCE_KEY


@pytest.mark.parametrize("space", ["object_id", "local_id"])
def test_previews_leave_no_trace_even_after_descending_import(space):
    live = ExitStack()
    ids = IdManager(datatype_id=space, active=lambda: live)
    for n in range(4096, 0, -1):
        ids.reserve(n)
    mark = ids._next
    assert mark == 4097
    assert ids.next_available((4097, 4101)) == 4098
    assert list(islice(ids.candidates({4098, 4099}), 3)) == [4097, 4100, 4101]
    assert ids._next == mark
    assert ids.allocate() == 4097
    live.close()
    assert ids.allocate() == 1 and not ids.is_reserved(4097)


def test_reserving_the_last_local_id_and_rolling_back_exhaustion():
    ids = IdManager(range(1, 65535), datatype_id="local_id")
    assert ids.plan([None, 0], set()) == [65535, 0]
    with pytest.raises(IDAllocationError):
        ids.plan([None, None], set())
    with ExitStack() as undo:
        ids.commit([65535], undo)
        with pytest.raises(IDAllocationError):
            ids.next_available()
    assert ids.next_available() == 65535
    assert not ids.is_reserved(0)


@pytest.mark.parametrize("failure", ["duplicate", "blocked", "wrong_type", "dangling"])
def test_invalid_request_cannot_consume_a_scope_or_partially_number_rows(failure):
    ids = IdRegistry()
    plan = ids.batch()
    owner = etree.Element("t")
    ids.document.reserve(6)
    values = {
        "duplicate": [None, 4, 4],
        "blocked": [7, None, 6],
        "wrong_type": [7, None, True],
        "dangling": [None, 1, None],
    }[failure]
    rows = [(etree.Element("annotation"), n) for n in values]
    rows[-1][0].set("Keyword", LEVEL_REFERENCE_KEY)
    rows[-1][0].set("Content", "1")
    with pytest.raises(MutationError):
        plan.assign(owner, "annotation", rows)
    assert not any("id" in item.attrib for item, _ in rows)
    assert ids.document.next_available() == 1
    assert not ids.document.is_reserved(4)
    # The failed preflight must not have left a pending reference in this batch.
    other = etree.Element("annotation")
    plan.assign(owner, "annotation", [(other, None)])
    assert other.get("id") == "1"


@pytest.mark.parametrize("rollback", [True, False])
def test_scopes_publish_together_and_only_at_commit(rollback):
    users = {2}
    scopes = IdRegistry(users=lambda name: users if name == "font" else set())
    batch = scopes.batch()
    owner = etree.Element("t")
    tables = [etree.Element("fonttable") for _ in range(2)]
    managers = [batch.local(table) for table in tables]
    rows = [(etree.Element("annotation"), None), (etree.Element("annotation"), 2)]
    rows[-1][0].set("Keyword", LEVEL_REFERENCE_KEY)
    rows[-1][0].set("Content", "1")
    batch.assign(owner, "annotation", rows)
    assert [row.get("id") for row, _ in rows] == ["3", "2"]
    for table in tables:
        fonts = [(etree.Element("font"), None), (etree.Element("font"), 1)]
        batch.assign(table, "font", fonts)
        assert [row.get("id") for row, _ in fonts] == ["3", "1"]
        follow = etree.Element("font")
        batch.assign(table, "font", [(follow, None)])
        assert follow.get("id") == "4"
    assert len(set(managers)) == 2
    assert not scopes._local
    assert all(m.next_available() == 1 for m in [scopes.document, *managers])
    with ExitStack() as undo:
        batch.commit(undo)
        assert scopes.document.next_available() == 4
        assert all(m.next_available() == 5 and m.is_reserved(4) for m in managers)
        users.clear()
        assert all(m.next_available() == 2 for m in managers)
        assert [scopes.for_edit(t) for t in tables] == managers
        if not rollback:
            undo.pop_all()
    assert bool(scopes._local) is not rollback
    assert all(m.is_reserved(1) is not rollback for m in [scopes.document, *managers])


@pytest.mark.parametrize("operation", ["commit", "publish", "forget_table"])
def test_unrelated_journal_cannot_capture_document_reservations(operation):
    doc = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="1" name="A"/></fonttable><page id="1"/></CDXML>'
    )
    ids = doc.objects.ids
    table = next(iter(ids._local))
    manager = ids._local[table]
    with ExitStack() as outside, doc.transaction() as tx:
        with pytest.raises(RuntimeError, match="active transaction"):
            if operation == "commit":
                ids.document.commit((2, 5), outside)
            elif operation == "publish":
                ids.publish(etree.Element("fonttable"), manager, outside)
            else:
                ids.forget_table(table, outside)
        assert doc.pages[0].graphics.create().id == 2
        assert doc.font_table.fonts.create(name="other").id == 2
        tx.flush()
        tx.rollback()
    assert ids.document.next_available() == manager.next_available() == 2
    assert ids._local == {table: manager}
    assert not ids.document.is_reserved(5)
    assert len(doc.fonts) == 1 and not doc.graphics


@pytest.mark.parametrize("blocked", [1, 2, 3, 4])
def test_occupied_referenced_renamed_and_deleted_ids_are_ineligible_for_reuse(blocked):
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><graphic id="3"/><graphic id="4"/>'
        '<t id="5"><annotation Keyword="cdxml-om.level" Content="2"/></t></page></CDXML>'
    )
    ids = doc.objects.ids.document
    with doc.transaction() as tx:
        owner = doc.get(3)
        doc.rename_id(owner, 6)
        doc.delete(doc.get(4))
        original = doc.to_string()
        with pytest.raises(MutationError, match="reserved|already exists"):
            doc.rename_id(owner, blocked)
        with pytest.raises(MutationError, match="reserved|already exists"):
            doc.pages[0].graphics.create(id=blocked)
        assert ids.is_reserved(blocked) and ids.next_available() == 7
        assert doc.get(6) is owner and doc.to_string() == original
        tx.rollback()
    assert doc.get(3) is owner and doc.get(4) is not None
    assert ids.next_available() == 6 and doc.get(6) is None
