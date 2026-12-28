"""Numeric caption ownership participates in OM identity operations, never pen geometry."""

from __future__ import annotations

import pytest

from cdxml_om import Annotation, CDXMLDocument, MutationError, ObjectDeletionError, Point2D, Text
from cdxml_om.core.registry import ObjectRegistry

KEY = Annotation.content.property_id
SOURCE = (
    '<CDXML><page id="1"><fragment id="2"><n id="3" p="0 30"/><n id="4" p="30 50"/>'
    '<annotation Keyword="cdxml-om.level" Content="3"/></fragment>'
    '<t id="5" p="10 20"><s>Note</s><annotation id="6" Keyword="cdxml-om.level" Content="3"/>'
    '<annotation id="7" Keyword="vendor" Content="3"/></t></page></CDXML>'
)


def test_retargeting_a_text_link_recovers_its_index_and_protects_only_the_new_owner():
    d = CDXMLDocument.from_string(SOURCE)
    a, b, note = (d.get(i) for i in (3, 4, 6))
    assert d.references_to(a)[0].source is note
    assert note.raw_reference_id(KEY) == 3
    note.content = "4"
    assert not d.references_to(a)
    assert [r.source for r in d.references_to(b)] == [note]
    d.delete(a)
    with pytest.raises(ObjectDeletionError):
        d.delete(b)
    d.rename_id(b, 400)
    assert note.content == "400"
    assert d.get(7).content == "3"
    assert d.get(2).annotations[0].content == "3"
    assert d.references_to(b)[0].target_id == 400
    note.keyword = "vendor"
    assert not d.references_to(b)
    d.delete(b)


@pytest.mark.parametrize("content", ["wrong", " 3", "-1", "0.3", "4294967296", None])
def test_opaque_annotation_keeps_its_lexical_value(content):
    d = CDXMLDocument.from_string(SOURCE)
    note = d.get(6)
    note.content = content
    assert note.raw_reference_id(KEY) is None
    d.rename_id(d.get(3), 100)
    assert note.content == content
    assert d.get(7).content == "3"


def test_keyword_change_and_opt_out_reindex():
    d = CDXMLDocument.from_string(SOURCE)
    d.get(6).keyword = "other"
    d.get(7).keyword = "cdxml-om.level"
    a = d.get(3)
    assert [r.source for r in d.references_to(a)] == [d.get(7)]
    d.rename_id(a, 12, update_references=False)
    assert not d.references_to(a)
    assert d.get(7).content == "3"
    d.get(7).content = "12"
    d.reindex()
    assert len(d.references_to(d.get(12))) == 1
    d.delete(d.get(5))
    assert not d.references_to(d.get(12))


def test_annotation_index_write_failure_rolls_back_both_id_and_value(monkeypatch):
    d = CDXMLDocument.from_string(SOURCE)
    before = d.to_string()
    update = ObjectRegistry.update_property

    def fail(registry, element, key):
        update(registry, element, key)
        if key == KEY:
            raise RuntimeError("post-write failure")

    with monkeypatch.context() as hooks:
        hooks.setattr(ObjectRegistry, "update_property", fail)
        with pytest.raises(MutationError, match="rolled back") as error:
            d.rename_id(d.get(3), 300)
        assert str(error.value.__cause__) == "post-write failure"
    assert d.to_string() == before and d.get(300) is None
    assert [r.source for r in d.references_to(d.get(3))] == [d.get(6)]
    d.rename_id(d.get(3), 300)
    assert d.get(6).content == "300"


@pytest.mark.parametrize("method", ["candidates", "elements_by_id", "raw_element", "tree"])
def test_public_raw_handles_synchronize_only_at_exposure(method):
    d = CDXMLDocument.from_string(SOURCE)
    text = d.get(5)
    text.geometry.translate(5, 0)
    assert d.find(Text) == [text]
    assert d.layout_pending and not d._objects.raw_exposed
    if method == "candidates":
        node = next(iter(d.objects.candidates(Text)))
    elif method == "elements_by_id":
        node = d.objects.elements_by_id(5)[0]
    elif method == "raw_element":
        node = text.raw_element
    else:
        node = d.tree.getroot().find("page/t")
    assert node.get("p") == "15 20"
    node.set("p", "77 44")
    d.reindex()
    assert d.get(5).position == Point2D(77, 44)
    assert CDXMLDocument.from_string(d.to_string()).get(5).position == Point2D(77, 44)
