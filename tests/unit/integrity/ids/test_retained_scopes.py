"""Resumed ID previews and mixed batches use the same current namespace."""

from itertools import permutations

import pytest

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.core.models import unwrap

SOURCE = (
    '<CDXML><fonttable><font id="7" name="A"/></fonttable>'
    '<page id="10"><t id="14"><s font="7">x</s></t></page></CDXML>'
)


@pytest.mark.parametrize("occupied", [True, False])
@pytest.mark.parametrize("observed", [True, False])
def test_resuming_a_cursor_observes_new_and_departed_resource_users(observed, occupied):
    doc = CDXMLDocument.from_string(SOURCE)
    run = doc.get(14).runs[0]
    manager = doc.objects.ids.for_edit(unwrap(doc.font_table))
    if observed:
        assert doc.tree.find("./fonttable/font").get("id") == "7"
    if not occupied:
        run.font_id = 2
    cursor = manager.candidates(set())
    assert next(cursor) == 1
    run.font_id = 2 if occupied else 7
    expected = 3 if occupied else 2
    assert next(cursor) == manager.next_available({1}) == expected
    assert manager.plan([None, 1], set()) == [expected, 1]
    assert not manager.committed(expected)


@pytest.mark.parametrize("local", [False, True])
def test_resumed_preview_rechecks_an_escaped_handle_without_consuming_the_number(local):
    doc = CDXMLDocument.from_string(SOURCE)
    manager = (
        doc.objects.ids.for_edit(unwrap(doc.font_table)) if local else doc.objects.ids.document
    )
    cursor = manager.candidates(set())
    assert next(cursor) == 1
    row = (doc.fonts[0] if local else doc.get(14)).raw_element
    old = row.get("id")
    row.set("id", "2")
    assert next(cursor) == manager.next_available({1}) == 3
    row.set("id", old)
    assert manager.next_available({1}) == 2
    assert not manager.is_reserved(2)


def test_a_retained_local_lookup_never_adopts_another_documents_table():
    doc = CDXMLDocument.from_string(SOURCE)
    foreign = CDXMLDocument.from_string(SOURCE)
    resources = doc.objects.resources
    table = foreign.font_table.raw_element
    with pytest.raises(MutationError, match="different document"):
        resources.local_rows(table, 7)
    with pytest.raises(MutationError, match="different document"):
        resources.require_local_id(table[0], "font", "font.id")


@pytest.mark.parametrize("alias", [True, 1.0, "1"])
def test_local_lookup_and_staging_reject_non_integer_aliases_without_publishing_xml(alias):
    doc = CDXMLDocument.from_string(SOURCE.replace('="7"', '="1"'))
    table = unwrap(doc.font_table)
    ids, resources = doc.objects.ids, doc.objects.resources
    for check in (
        lambda: resources.local_rows(table, alias),
        lambda: resources.is_unique(table[0], alias),
        lambda: resources.users("font", alias),
        lambda: ids.local_unique(table[0], alias),
    ):
        with pytest.raises(TypeError, match="integer"):
            check()
    assert not doc.objects.raw_exposed
    batch = ids.batch()
    with pytest.raises(TypeError, match="integer"):
        batch.reserve(ids.document, (1, alias))
    batch.claim(1)
    assert ids.document.next_available() == 1


@pytest.mark.parametrize("kind", ["s", "graphic"])
def test_an_internal_dtd_default_is_distinct_from_an_already_assigned_id(kind):
    doc = CDXMLDocument.from_string(
        f'<!DOCTYPE CDXML [<!ATTLIST {kind} id CDATA "1">]>'
        '<CDXML><page id="10"><t id="14"/></page></CDXML>'
    )
    if kind == "s":
        doc.get(14).runs.create(content="x")
    graphic = doc.pages[0].graphics.create()
    assert graphic.id == (2 if kind == "s" else 1)
    assert doc.get(graphic.id) is graphic
    assert CDXMLDocument.from_string(doc.to_string()).get(graphic.id).id == graphic.id


@pytest.mark.parametrize("observed", [False, True])
def test_every_explicit_and_automatic_order_survives_repeated_previews_and_rollback(observed):
    doc = CDXMLDocument.from_string(SOURCE)
    if observed:
        assert doc.fonts[0].raw_element.get("id") == "7"
        doc.reindex()
    graphics = doc.pages[0].graphics
    fonts = doc.font_table.fonts
    managers = doc.objects.ids.document, doc.objects.ids.for_edit(unwrap(doc.font_table))
    original = doc.to_string()
    for order in dict.fromkeys(permutations((None, None, 1, 3))):
        free = iter((2, 4))
        expected = [n if n is not None else next(free) for n in order]
        with doc.transaction() as tx:
            for manager in managers:
                assert manager.plan(order, set()) == expected
            rows = graphics.create_many({"id": n} for n in order)
            local = fonts.create_many({"id": n, "name": str(i)} for i, n in enumerate(order))
            tx.flush()
            assert [r.id for r in rows] == [f.id for f in local] == expected
            assert all(doc.get(r.id) is r for r in rows)
            saved = doc.to_string()
            with pytest.raises(MutationError):
                graphics.create_many([{}, {"id": 5}, {"id": 5}])
            with pytest.raises(MutationError):
                fonts.create_many([{"name": "C", "id": 5}, {"name": "D", "id": 5}])
            assert doc.to_string() == saved
            assert all(manager.next_available() == 5 for manager in managers)
            tx.rollback()
        assert doc.to_string() == original
        assert all(manager.next_available() == 1 for manager in managers)
