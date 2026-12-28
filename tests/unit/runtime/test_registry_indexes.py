"""Correctness tests for persistent document ID and reverse-reference indexes."""

from __future__ import annotations

import pytest
from lxml import etree

from cdxml_om import (
    CDXMLDocument,
    Fragment,
    MutationError,
    Node,
    ObjectRegistry,
    ReferenceResolutionError,
    UnknownElement,
)


def test_typed_id_lookups_and_reference_assignments_update_indexes() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    fragment = document.pages[0].fragments[0]
    first, second = fragment.nodes.all()
    bond = fragment.bonds[0]

    assert document.get(Node, 3) is first
    assert document.references_to(first)[0].source is bond
    assert document.objects.references_to(first) == document.references_to(first)

    bond.begin = second
    assert document.references_to(first) == ()
    assert [
        (item.source, item.property_id, item.target_id) for item in document.references_to(second)
    ] == [(bond, "bond.end", 4), (bond, "bond.begin", 4)]

    document.rename_id(first, 9)
    assert document.get(3) is None
    assert document.get(Node, 9) is first
    assert document.references_to(first) == ()
    assert {item.property_id for item in document.references_to(second)} == {
        "bond.begin",
        "bond.end",
    }


def test_duplicate_id_group_promotes_survivor_after_typed_removals() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="3"/><page id="1"><fragment id="2">'
        '<n id="3"/><n id="3"/><b id="4" B="3" E="3"/>'
        "</fragment></page></CDXML>"
    )
    duplicate_page = document.pages[0]
    fragment = document.pages[1].fragments[0]
    first, second = fragment.nodes.all()

    with pytest.raises(ReferenceResolutionError, match="ambiguous across 3"):
        document.get(3)
    assert len(document.objects.elements_by_id(3)) == 3

    fragment.nodes.remove(first)
    with pytest.raises(ReferenceResolutionError, match="ambiguous across 2"):
        document.get(3)
    fragment.nodes.remove(second)

    assert document.get(3) is duplicate_page
    assert document.get(Node, 3) is None
    assert len(document.objects.elements_by_id(3)) == 1


def test_created_and_removed_subtrees_synchronize_ids_and_outgoing_references() -> None:
    document = CDXMLDocument.from_string("<CDXML/>")
    fragment = document.pages.create().fragments.create()
    first = fragment.nodes.create(element=6)
    second = fragment.nodes.create(element=8)
    bond = fragment.bonds.create(begin=first, end=second, order=1)
    first_id = first.id
    second_id = second.id
    bond_id = bond.id
    assert first_id is not None and second_id is not None and bond_id is not None

    assert document.get(first_id) is first
    assert document.get(bond_id) is bond
    assert [item.property_id for item in document.references_to(first)] == ["bond.begin"]
    assert [item.property_id for item in document.references_to(second)] == ["bond.end"]

    fragment.bonds.remove(bond)
    assert document.get(bond_id) is None
    assert document.references_to(first) == ()
    assert document.references_to(second) == ()


def test_reference_list_indexes_each_target_once_per_property() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '</fragment><scheme id="5"><step id="6" ReactionStepReactants="3 3 4"/>'
        "</scheme></page></CDXML>"
    )
    step = document.pages[0].reaction_schemes[0].reaction_steps[0]
    first, second = document.pages[0].fragments[0].nodes.all()

    first_refs = document.references_to(first)
    second_refs = document.references_to(second)
    assert [(item.source, item.property_id, item.target_id) for item in first_refs] == [
        (step, "reaction_step.reactants", 3)
    ]
    assert [(item.source, item.property_id, item.target_id) for item in second_refs] == [
        (step, "reaction_step.reactants", 4)
    ]

    step.reactants = (second,)
    assert document.references_to(first) == ()
    assert document.references_to(second)[0].source is step


def test_reindex_repairs_raw_id_reference_and_structure_changes() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    fragment = document.pages[0].fragments[0]
    first, second = fragment.nodes.all()
    bond = fragment.bonds[0]

    first.raw_element.set("id", "30")
    bond.raw_element.set("B", "30")
    added = etree.Element("n", id="31")
    fragment.raw_element.append(added)
    assert document.get(30) is None
    assert document.get(31) is None

    document.reindex()

    assert document.get(3) is None
    assert document.get(30) is first
    assert document.get(31) is not None
    assert document.references_to(first)[0].source is bond
    assert document.references_to(second)[0].source is bond
    added_wrapper = document.get(Node, 31)
    assert added_wrapper is not None
    added.tag = "future"
    document.reindex()
    assert document.get(31) is None
    unknown_wrapper = document.wrap(added)
    assert isinstance(unknown_wrapper, UnknownElement)
    assert unknown_wrapper is not added_wrapper
    added.tag = "n"
    document.reindex()
    restored_wrapper = document.get(Node, 31)
    assert restored_wrapper is not None
    assert restored_wrapper is not unknown_wrapper
    fragment.raw_element.remove(added)
    document.reindex()
    assert document.get(31) is None


def test_retagged_wrapper_is_replaced_and_cannot_be_used_as_reference_target() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    fragment = document.pages[0].fragments[0]
    old_node = fragment.nodes[0]
    bond = fragment.bonds[0]
    original_reference = bond.raw_attributes["B"]

    old_node.raw_element.tag = "graphic"
    document.reindex()

    current_wrapper = document.wrap(old_node.raw_element)
    assert current_wrapper is not old_node
    with pytest.raises(MutationError, match="stale after a raw XML retag"):
        bond.begin = old_node
    assert bond.raw_attributes["B"] == original_reference
    with pytest.raises(MutationError, match="stale after a raw XML retag"):
        document.references_to(old_node)


def test_duplicate_dangling_and_local_resource_scopes_remain_separate() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="3" name="A"/></fonttable>'
        '<page id="1"><fragment id="2"><n id="3"/><b id="4" B="99" E="3"/>'
        "</fragment></page></CDXML>"
    )
    node = document.get(Node, 3)
    assert node is not None
    assert document.get(3) is node
    assert document.get(99) is None
    font_table = document.font_table
    assert font_table is not None
    assert document.get(3) is not font_table.fonts[0]
    assert [(item.property_id, item.target_id) for item in document.references_to(node)] == [
        ("bond.end", 3)
    ]


def test_normal_lookup_paths_do_not_iterate_the_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><b id="4" B="3" E="3"/>'
        "</fragment></page></CDXML>"
    )
    node = document.get(Node, 3)
    assert node is not None

    root = document.tree.getroot()

    class NoTreeScan:
        def getroot(self) -> etree.Element:
            # Ownership checks may inspect the root without traversing the tree.
            return root

        def iter(self) -> object:
            raise AssertionError("indexed lookup unexpectedly iterated the XML tree")

    monkeypatch.setattr(document.objects, "_tree", NoTreeScan())
    assert document.get(3) is node
    assert document.get(Node, 3) is node
    assert len(document.references_to(node)) == 2


def test_new_indexes_keep_document_scope_only() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/></fragment></page><future id="3"/></CDXML>'
    )
    assert document.get(3) is not None
    assert document.objects.elements_by_id(3) == (document.find(Node)[0].raw_element,)
    assert isinstance(document.find(Fragment)[0], Fragment)
    assert isinstance(document.objects, ObjectRegistry)
