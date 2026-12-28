"""Observing XML or a typed collection must not choose an identity policy."""

import pytest
from lxml import etree

from cdxml_om import (
    CDXMLDocument,
    MutationError,
    ReferenceResolutionError,
    ResourceResolutionError,
)

SOURCE = (
    '<CDXML><fonttable><font id="7" name="First"/><font id="8" name="Second"/></fonttable>'
    '<colortable><color r="1" g="0" b="0"/><color r="0" g="1" b="0"/></colortable>'
    '<page id="10"><t id="14"><s color="2" font="7">a</s></t>'
    '<graphic id="15"/></page></CDXML>'
)


@pytest.mark.parametrize("opaque", ['<vendor id="14"/>', '<s id="014"/>', '<t id="14 x"/>'])
@pytest.mark.parametrize("observed", [False, True])
def test_opaque_numbers_block_unsafe_writes_without_becoming_lookup_targets(opaque, observed):
    doc = CDXMLDocument.from_string(SOURCE.replace("</page>", f"{opaque}</page>"))
    original = doc.to_string()
    text = doc.get(14)
    if observed:
        assert doc.tree.find("page/t").get("id") == "14"
    assert doc.get(14) is text
    with pytest.raises(MutationError, match="ambiguous"):
        doc.rename_id(text, 16)
    with pytest.raises(MutationError, match="ambiguous"):
        doc.get(15).superseded_by = text
    with pytest.raises(MutationError, match="ambiguous"):
        doc.delete(text)
    assert doc.to_string() == original
    assert not doc.objects.ids.document.is_reserved(16)


def test_departure_and_rollback_of_an_opaque_owner_track_the_live_tree():
    doc = CDXMLDocument.from_string(
        SOURCE.replace('<graphic id="15"/>', '<group id="15"><vendor id="14"/></group>')
    )
    group, text = doc.get(15), doc.get(14)
    with doc.transaction() as tx:
        doc.delete(group)
        doc.rename_id(text, 16)
        tx.rollback()
    with pytest.raises(MutationError, match="ambiguous"):
        doc.rename_id(text, 16)
    doc.delete(group)
    doc.rename_id(text, 16)
    assert doc.get(16) is text


@pytest.mark.parametrize("remove_first", [False, True])
def test_a_detached_or_ambiguous_row_never_inherits_the_other_rows_inbound_edges(remove_first):
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="3"/><n id="6"/>'
        '<b id="4" B="3" E="6"/></fragment></page></CDXML>'
    )
    nodes = doc.get(2).nodes
    old, current = (nodes[0], nodes[1]) if remove_first else (nodes[1], nodes[0])
    bond = doc.get(4)
    with pytest.raises(ReferenceResolutionError):
        _ = bond.begin
    assert not doc.references_to(old) and not doc.references_to(current)
    with doc.transaction() as tx:
        nodes.remove(old)
        assert bond.begin is current and not doc.references_to(old)
        assert doc.references_to(current)[0].source is bond
        tx.rollback()
    assert not doc.references_to(old) and not doc.references_to(current)
    nodes.remove(old)
    assert not doc.references_to(old)
    current.raw_element.set("id", "6")
    assert not doc.references_to(current)
    doc.reindex()
    assert not doc.references_to(current) and not doc.references_to(nodes[-1])


@pytest.mark.parametrize("observed", [False, True])
def test_malformed_numeric_tokens_hold_slots_but_do_not_count_as_typed_edges(observed):
    doc = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="2 ?" name="A"/></fonttable>'
        '<page id="10"><t id="14"><s font="1 ?" color="2 ?">a</s></t>'
        '<fragment><n id="15"/><b id="16" B="15 x 1"/></fragment></page></CDXML>'
    )
    if observed:
        assert doc.tree.find(".//b").get("B") == "15 x 1"
    node = doc.get(15)
    assert not doc.references_to(node)
    doc.rename_id(node, 20)
    assert doc.get(16).raw_attributes["B"] == "15 x 1"
    assert doc.pages[0].graphics.create().id == 2
    assert doc.font_table.fonts.create(name="B").id == 3
    assert len(doc.create_color_table().colors) == 2


def test_retained_handles_cannot_bypass_number_protection_after_reindex():
    doc = CDXMLDocument.from_string(SOURCE)
    root = doc.root.raw_element
    doc.reindex()
    root.find("page/t").set("id", "1")
    root.find("page/graphic").set("SupersededBy", "2")
    root.find("fonttable/font").set("id", "1")
    manager = doc.objects.ids.document
    assert manager.next_available() == 3
    assert doc.pages[0].graphics.create().id == 3
    assert doc.font_table.fonts.create(name="C").id == 2
    doc.reindex()
    assert doc.get(1) is doc.pages[0].texts[0] and doc.get(2) is None


def test_table_scope_requires_the_declared_parent_and_expires_after_retagging():
    doc = CDXMLDocument.from_string(SOURCE)
    ids = doc.objects.ids
    with pytest.raises(MutationError, match="table"):
        ids.batch().local(doc.pages[0].raw_element)
    table = doc.font_table.raw_element
    manager = ids.for_edit(table)
    table.tag = "vendor"
    doc.reindex()
    assert ids.current(table) is None
    with pytest.raises(RuntimeError, match="attached"):
        manager.allocate()


@pytest.mark.parametrize("delete", [False, True])
def test_unindexed_font_rename_cannot_orphan_an_existing_user(delete):
    doc = CDXMLDocument.from_string(SOURCE)
    first, _ = doc.fonts
    first.raw_element.set("id", "9")
    before = doc.to_string()
    with pytest.raises(MutationError, match="reindex"):
        if delete:
            doc.delete_resource(first)
        else:
            doc.rename_font_id(first, 12)
    assert doc.to_string() == before
    run = doc.get(14).runs[0]
    with pytest.raises(ResourceResolutionError, match="no Font"):
        _ = run.font_resource
    run.font_resource = first
    assert run.font_id == 9 and run.font_resource is first
    doc.rename_font_id(first, 12)
    assert run.font_id == 12 and run.font_resource is first


@pytest.mark.parametrize("primed", [False, True])
def test_live_color_append_cannot_capture_a_dangling_link_after_raw_insert(primed):
    doc = CDXMLDocument.from_string(SOURCE.replace('color="2"', 'color="5"'))
    if primed:
        assert len(doc.colors) == 2
    table = doc.color_table
    table.raw_element.insert(0, etree.Element("color", r="0", g="0", b="1"))
    before = doc.to_string()
    with pytest.raises(MutationError, match="dangling"):
        table.colors.create(r=0.3, g=0.3, b=0.3)
    assert doc.to_string() == before


def test_raw_reorder_and_delete_keep_positional_resource_writes_consistent():
    doc = CDXMLDocument.from_string(SOURCE)
    red, green = doc.colors
    run = doc.get(14).runs[0]
    run.color_resource = green
    assert run.color == 3
    table = doc.color_table.raw_element
    table.append(table[0])
    assert doc.colors == (green, red)
    run.color_resource = red
    assert run.color == 3 and run.color_resource is red
    doc.delete_resource(green)
    assert run.color == 2 and run.color_resource is red
    assert doc.colors == (red,)


@pytest.mark.parametrize("index", [2, 3])
def test_first_color_table_preserves_default_colors_for_new_raw_users(index):
    doc = CDXMLDocument.from_string('<CDXML><page id="1"><t id="2"><s>x</s></t></page></CDXML>')
    run = doc.get(2).runs[0]
    run.raw_element.set("color", str(index))
    doc.create_color_table()
    assert run.color_resource is doc.colors[index - 2]
    assert run.color_resource.r == (1 if index == 2 else 0)
