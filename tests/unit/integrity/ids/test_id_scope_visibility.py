"""Read-only occupancy and allocation agree without editing the registry on a read."""

from itertools import islice

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument, MutationError

SOURCE = (
    '<CDXML LabelFont="1"><fonttable><font id="5" name="Old"/></fonttable>'
    '<page id="10"><graphic id="12"/><t id="13"><s font="4">x</s></t></page>'
    '<page id="18"><vendor><fonttable><font id="8" name="nested"/></fonttable>'
    "</vendor></page></CDXML>"
)


@pytest.mark.parametrize("raw", [True, False])
@pytest.mark.parametrize("scope", ["document", "table"])
def test_preview_and_assignment_use_the_same_live_namespace(raw, scope):
    doc = CDXMLDocument.from_string(SOURCE)
    ids = doc.objects.ids
    table = doc.font_table.raw_element
    doc.reindex()
    manager = ids.document if scope == "document" else ids.for_edit(table)
    if raw:
        doc.get(12).raw_element.set("id", "1")
        doc.get(13).runs[0].raw_element.set("font", "2")
    elif scope == "table":
        doc.get(13).runs[0].font_id = 2
    expected = (2 if raw else 1) if scope == "document" else 3
    original = doc.to_string()
    for _ in range(3):
        assert manager.next_available() == expected
        assert next(manager.candidates(set())) == expected
        assert manager.plan([None], set()) == [expected]
    assert doc.to_string() == original
    member = (
        doc.pages[0].graphics.create()
        if scope == "document"
        else doc.font_table.fonts.create(name="New")
    )
    assert member.id == expected


@pytest.mark.parametrize("scope", ["document", "table", "user"])
def test_probing_a_raw_change_cannot_permanently_reserve_its_temporary_number(scope):
    doc = CDXMLDocument.from_string(SOURCE.replace(' LabelFont="1"', ""))
    ids = doc.objects.ids
    table = doc.font_table.raw_element
    if scope == "document":
        host, key, temporary, owner = doc.get(12).raw_element, "id", 1, None
    elif scope == "table":
        host, key, temporary, owner = table[0], "id", 1, table
    else:
        host, key, temporary, owner = doc.get(13).runs[0].raw_element, "font", 1, table
    manager = ids.document if owner is None else ids.for_edit(owner)
    original = host.get(key)
    before = manager.next_available()
    assert before == temporary
    host.set(key, str(temporary))
    for _ in range(2):
        current = ids.document if owner is None else ids.for_edit(owner)
        assert current.next_available() > before
        assert temporary not in tuple(islice(manager.candidates(set()), 3))
        assert doc.get(temporary) is None
    host.set(key, original)
    assert manager.next_available() == temporary
    assert not manager.is_reserved(temporary)


@pytest.mark.parametrize("commit", [True, False])
def test_nested_table_history_follows_its_actual_owning_subtree(commit):
    doc = CDXMLDocument.from_string(SOURCE)
    ids = doc.objects.ids
    root, nested = doc.root.raw_element.iter("fonttable")
    doc.reindex()
    table = ids.for_edit(nested)
    assert ids.for_edit(root).next_available() == 2
    # Only the root table participates in LabelFont resolution.
    assert table.next_available() == 1
    table.reserve(4)
    doc.reindex()
    assert ids.for_edit(nested) is table and table.is_reserved(4)
    with doc.transaction() as tx:
        doc.delete(doc.get(18))
        assert ids.current(nested) is None
        if not commit:
            tx.rollback()
    if commit:
        assert ids.current(nested) is None
        assert doc.get(18) is None
    else:
        assert ids.current(nested) is table and table.is_reserved(4)
        assert doc.get(18) is not None


def test_an_unrelated_tree_cannot_reserve_ids_through_the_import_hook():
    doc = CDXMLDocument.from_string(SOURCE)
    with pytest.raises(MutationError, match="different document"):
        doc.objects.ids.observe(etree.Element("graphic", id="1"))
    assert doc.pages[0].graphics.create().id == 1
