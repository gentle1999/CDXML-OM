"""Dangling level references reserve document IDs just like native XML references."""

import pytest

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.core.ids import IdManager
from cdxml_om.core.values import LEVEL_REFERENCE_KEY

SOURCE = (
    '<CDXML><page id="10"><t id="15" p="30 40"><s>Label</s>'
    '<annotation id="12" Keyword="vendor" Content="1"/></t>'
    '<fragment id="13"><annotation id="14" Keyword="cdxml-om.level" Content="2"/>'
    "</fragment></page></CDXML>"
)


@pytest.mark.parametrize("entry", ["load", "raw", "keyword", "content", "raw-held"])
def test_only_level_references_on_text_reserve_missing_ids(entry):
    source = SOURCE.replace("vendor", LEVEL_REFERENCE_KEY) if entry == "load" else SOURCE
    doc = CDXMLDocument.from_string(source)
    note = doc.get(12)
    if entry == "raw":
        note.raw_element.set("Keyword", LEVEL_REFERENCE_KEY)
        doc.reindex()
    elif entry == "content":
        note.content = "bad"
        note.keyword = LEVEL_REFERENCE_KEY
        note.content = "1"
    elif entry in ("keyword", "raw-held"):
        if entry == "raw-held":
            assert note.raw_element.get("Content") == "1"
        note.keyword = LEVEL_REFERENCE_KEY
    assert doc.objects.ids.document.is_reserved(1)
    assert doc.get(1) is None
    with pytest.raises(MutationError, match="reserved"):
        doc.rename_id(doc.get(13), 1)
    with pytest.raises(MutationError, match="reserved"):
        doc.pages[0].graphics.create(id=1)
    graphic = doc.pages[0].graphics.create()
    assert graphic.id == 2 and not doc.references_to(graphic)
    note.keyword = "other"
    doc.reindex()
    assert doc.objects.ids.document.is_reserved(1)


@pytest.mark.parametrize("keyword, content", [("vendor", "1"), ("cdxml-om.level", " 1")])
def test_opaque_annotation_does_not_block_an_unused_document_id(keyword, content):
    doc = CDXMLDocument.from_string(SOURCE)
    note = doc.get(12)
    note.content = content
    note.keyword = keyword
    doc.reindex()
    assert doc.pages[0].graphics.create().id == 1


def test_batch_append_preflights_all_caption_targets_including_later_rows():
    doc = CDXMLDocument.from_string(SOURCE)
    annotations = doc.get(15).annotations
    link = {"keyword": LEVEL_REFERENCE_KEY, "content": "1"}
    with pytest.raises(MutationError, match="reserved"):
        annotations.create_many([{"id": 1}, link])
    assert not doc.objects.ids.document.is_reserved(1)
    assert len(annotations) == 1
    rows = annotations.create_many([{"keyword": "vendor", "content": "2"}, link])
    assert [row.id for row in rows] == [2, 3]
    assert doc.objects.ids.document.is_reserved(1)
    assert doc.pages[0].graphics.create().id == 4


@pytest.mark.parametrize("operation", ["append", "keyword", "content"])
@pytest.mark.parametrize("raw", [True, False])
def test_failed_caption_reservation_restores_xml_cursor_and_raw_guard(monkeypatch, operation, raw):
    doc = CDXMLDocument.from_string(SOURCE)
    note = doc.get(12)
    if operation == "content":
        note.content = "unknown"
        note.keyword = LEVEL_REFERENCE_KEY
    if raw:
        assert note.raw_element is not None
    previous = doc.to_string()
    ids = doc.objects.ids
    commit = IdManager.commit

    def edit():
        if operation == "append":
            return doc.get(15).annotations.create(keyword=LEVEL_REFERENCE_KEY, content="1")
        if operation == "keyword":
            note.keyword = LEVEL_REFERENCE_KEY
        else:
            note.content = "1"
        return note

    def stop(manager, values, undo):
        commit(manager, values, undo)
        if manager is ids.document and 1 in values:
            raise RuntimeError("injected reservation failure")

    with monkeypatch.context() as patch:
        patch.setattr(IdManager, "commit", stop)
        with pytest.raises(MutationError, match="rolled back"):
            edit()
    assert doc.to_string() == previous and doc.objects.raw_exposed is raw
    assert not ids.document.is_reserved(1)
    assert ids.document.next_available() == 1
    updated = edit()
    assert updated.content == "1" and updated.id != 1
    assert ids.document.is_reserved(1)
    assert doc.pages[0].graphics.create().id == (3 if operation == "append" else 2)
