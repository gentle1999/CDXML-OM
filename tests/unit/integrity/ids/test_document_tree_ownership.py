"""A retained XML tree and its global ID registry belong to exactly one writer."""

from copy import copy, deepcopy

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.core.registry import versions
from cdxml_om.io.cdxml import parse_cdxml_string

SOURCE = (
    '<!DOCTYPE CDXML [<!ENTITY saved "retained">]><!--before-->'
    '<CDXML><fonttable><font id="7" name="A"/></fonttable>'
    '<page id="10"><t id="14" p="10 20"><s font="7">a<![CDATA[β]]>&saved;</s></t></page>'
    "</CDXML><?extra value?><!--after-->"
)


def test_the_public_constructor_does_not_lend_the_callers_tree_to_another_registry():
    tree = parse_cdxml_string(SOURCE)
    doc = CDXMLDocument(tree)
    original = CDXMLDocument.from_string(SOURCE).to_string()
    assert doc.to_string() == original
    tree.find("page/t").set("id", "1")
    tree.find("fonttable/font").set("id", "1")
    tree.find("page/t").set("p", "40 50")
    tree.getroot().append(etree.Element("vendor", id="2"))
    assert doc.to_string() == original
    assert doc.get(14).position == Point2D(10, 20)
    assert doc.get(14).runs[0].font_resource.id == 7
    assert doc.pages[0].graphics.create().id == 1
    assert doc.font_table.fonts.create(name="B").id == 1
    assert len(tuple(tree.iter("font"))) == 1 and not tuple(tree.iter("graphic"))


@pytest.mark.parametrize("rollback", [False, True])
def test_two_documents_constructed_from_one_tree_do_not_share_changes(rollback):
    tree = parse_cdxml_string(SOURCE)
    first, second = CDXMLDocument(tree), CDXMLDocument(tree)
    original = second.to_string()
    with first.transaction() as tx:
        first.rename_id(first.get(14), 1)
        first.rename_font_id(first.fonts[0], 1)
        first.get(1).geometry.translate(1, 2)
        tx.flush()
        assert second.to_string() == original
        assert second.get(14).runs[0].font_resource.id == 7
        assert second.pages[0].graphics.create().id == 1
        if rollback:
            tx.rollback()
    assert (first.to_string() == original) is rollback
    assert second.get(1) is second.pages[0].graphics[0]
    assert second.get(14).position == Point2D(10, 20)
    assert CDXMLDocument(tree).to_string() == original


def test_private_factories_take_ownership_and_snapshot_restoration_uses_its_own_rows(
    tmp_path, monkeypatch
):
    source = tmp_path / "drawing.cdxml"
    source.write_text(SOURCE)
    original = versions.deepcopy
    copies = []

    def count(value):
        copies.append(value)
        return original(value)

    monkeypatch.setattr(versions, "deepcopy", count)
    CDXMLDocument.new()
    CDXMLDocument.from_file(source)
    doc = CDXMLDocument.from_string(SOURCE)
    assert not copies
    doc.get(14).geometry.translate(2, 3)
    restore = doc.__cdxml_snapshot__()
    assert not copies
    branch = restore()
    assert len(copies) == 1
    assert branch.get(14).position == Point2D(12, 23)
    branch.rename_id(branch.get(14), 1)
    assert doc.get(14).position == Point2D(12, 23)
    assert doc.get(1) is None


@pytest.mark.parametrize("reindex", [False, True])
def test_a_handle_retained_before_snapshot_cannot_change_a_pinned_revision(reindex):
    doc = CDXMLDocument.from_string(SOURCE)
    row = doc.get(14).raw_element
    if reindex:
        doc.reindex()
    expected = doc.to_string()
    restore = doc.__cdxml_snapshot__()
    row.set("id", "1")
    row.set("p", "23 40")
    row[0].set("font", "8")
    row.getparent().append(etree.Element("graphic", id="2"))
    doc.reindex()
    frozen = restore()
    assert frozen.to_string() == expected
    assert frozen.get(14).runs[0].font_resource.id == 7
    assert frozen.get(1) is None and frozen.get(2) is None
    assert doc.get(1).position == Point2D(23, 40) and doc.get(2) is not None


@pytest.mark.parametrize("copier", [copy, deepcopy, CDXMLDocument.copy])
@pytest.mark.parametrize("active", [False, True])
def test_standard_copying_branches_ids_geometry_and_resources(copier, active):
    doc = CDXMLDocument.from_string(SOURCE)
    if active:
        doc.begin()
    doc.get(14).geometry.translate(4, 5)
    original = doc.to_string()
    branch = copier(doc)
    assert branch.to_string() == original
    assert branch.get(14).document is branch
    assert doc.objects.ids is not branch.objects.ids
    with branch.transaction():
        branch.rename_id(branch.get(14), 1)
        branch.rename_font_id(branch.fonts[0], 1)
        branch.get(1).geometry.translate(3, 6)
    assert doc.to_string() == original
    if active:
        doc.rollback()
    assert branch.get(1).position == Point2D(17, 31)
    assert branch.get(1).runs[0].font_resource.id == 1
    assert doc.get(14).runs[0].font_resource.id == 7
    assert doc.pages[0].graphics.create().id == 1


def test_deepcopy_preserves_shared_document_references_in_the_copied_container():
    source = CDXMLDocument.from_string(SOURCE)
    first, second = deepcopy((source, source))
    assert first is second and first is not source
    assert first.get(14).document is first
