"""Safe document-scoped ID rename and reference-aware deletion semantics."""

from __future__ import annotations

import pytest

from cdxml_om import (
    Bond,
    CDXMLDocument,
    CodecError,
    Font,
    Graphic,
    MutationError,
    Node,
    ObjectDeletionError,
    ReferenceResolutionError,
)
from cdxml_om.core.editing import references as reference_editor

_REFERENCE_GRAPH = (
    '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
    '<b id="5" B="3" E="4"/></fragment>'
    '<scheme id="6"><step id="7" ReactionStepReactants="3 3 4"/>'
    "</scheme></page></CDXML>"
)


def test_rename_id_updates_all_scalar_and_list_references_and_round_trips() -> None:
    document = CDXMLDocument.from_string(_REFERENCE_GRAPH)
    fragment = document.pages[0].fragments[0]
    first, second = fragment.nodes.all()
    bond = fragment.bonds[0]
    step = document.pages[0].reaction_schemes[0].reaction_steps[0]
    old_id = first.id
    assert old_id == 3

    document.rename_id(first, 9)

    assert first.id == 9
    assert document.get(Node, 3) is None
    assert document.get(Node, 9) is first
    assert bond.raw_attributes["B"] == "9"
    assert bond.begin is first
    assert step.raw_attributes["ReactionStepReactants"] == "9 9 4"
    assert step.reactants == (first, first, second)
    assert {item.property_id for item in document.references_to(first)} == {
        "bond.begin",
        "reaction_step.reactants",
    }

    reloaded = CDXMLDocument.from_string(document.to_string())
    restored_first = reloaded.get(Node, 9)
    assert restored_first is not None
    restored_bond = reloaded.pages[0].fragments[0].bonds[0]
    restored_step = reloaded.pages[0].reaction_schemes[0].reaction_steps[0]
    assert restored_bond.begin is restored_first
    assert restored_step.reactants == (restored_first, restored_first, reloaded.get(Node, 4))


def test_rename_id_can_explicitly_leave_inbound_references_dangling() -> None:
    document = CDXMLDocument.from_string(_REFERENCE_GRAPH)
    node = document.get(Node, 3)
    assert node is not None

    document.rename_id(node, 9, update_references=False)

    assert node.id == 9
    assert document.get(Node, 3) is None
    bond = document.find(Bond)[0]
    assert bond.raw_attributes["B"] == "3"
    with pytest.raises(ReferenceResolutionError):
        _ = bond.begin
    assert any(
        issue.code == "dangling-reference" and issue.property_id == "bond.begin"
        for issue in document.validate().errors
    )


def test_rename_rejects_non_boolean_reference_policy_without_mutation() -> None:
    document = CDXMLDocument.from_string(_REFERENCE_GRAPH)
    node = document.get(Node, 3)
    assert node is not None
    before = document.to_string()

    with pytest.raises(TypeError, match="must be bool"):
        document.rename_id(node, 9, update_references="false")  # type: ignore[arg-type]

    assert document.to_string() == before
    assert document.get(Node, 3) is node


def test_rename_preparation_failure_leaves_dom_indexes_and_allocator_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = CDXMLDocument.from_string(_REFERENCE_GRAPH)
    node = document.get(Node, 3)
    assert node is not None
    before = document.to_string()
    original_encoder = reference_editor.encode_property_value

    def fail_on_reaction_list(
        property_id: str,
        value: object,
        *,
        context_attributes: object = None,
    ) -> str:
        if property_id == "reaction_step.reactants":
            raise CodecError("injected pre-encoding failure", property_id=property_id)
        return original_encoder(
            property_id,
            value,
            context_attributes=context_attributes,  # type: ignore[arg-type]
        )

    monkeypatch.setattr(reference_editor, "encode_property_value", fail_on_reaction_list)
    with pytest.raises(MutationError, match="cannot safely update reaction_step.reactants"):
        document.rename_id(node, 9)

    assert document.to_string() == before
    assert document.get(Node, 3) is node
    assert document.get(Node, 9) is None
    assert document.references_to(node)
    created_nine = document.pages[0].fragments[0].nodes.create(id=9)
    assert created_nine.id == 9
    created = document.pages[0].fragments[0].nodes.create(element=8)
    assert created.id == 8


def test_rename_index_update_failure_rolls_back_dom_indexes_and_allocator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cdxml_om.core.registry import ObjectRegistry

    document = CDXMLDocument.from_string(_REFERENCE_GRAPH)
    node = document.get(Node, 3)
    assert node is not None
    before = document.to_string()
    original_update = ObjectRegistry.update_property
    update_count = 0

    def fail_after_index_update(self: ObjectRegistry, element: object, property_id: str) -> None:
        nonlocal update_count
        original_update(self, element, property_id)  # type: ignore[arg-type]
        update_count += 1
        if update_count == 3:
            raise RuntimeError("injected index-commit failure")

    monkeypatch.setattr(ObjectRegistry, "update_property", fail_after_index_update)
    with pytest.raises(MutationError, match="index update failed"):
        document.rename_id(node, 9)

    assert update_count == 3
    assert document.to_string() == before
    assert node.id == 3
    assert document.get(Node, 3) is node
    assert document.get(Node, 9) is None
    assert {item.property_id for item in document.references_to(node)} == {
        "bond.begin",
        "reaction_step.reactants",
    }
    created_nine = document.pages[0].fragments[0].nodes.create(id=9)
    assert created_nine.id == 9


@pytest.mark.parametrize("new_id", [-1, 2, 429, True])
def test_invalid_duplicate_or_reserved_rename_id_is_atomic(new_id: int) -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><b id="4" B="3" E="429"/>'
        "</fragment></page></CDXML>"
    )
    node = document.get(Node, 3)
    assert node is not None
    before = document.to_string()

    with pytest.raises(MutationError):
        document.rename_id(node, new_id)

    assert document.to_string() == before
    assert document.get(Node, 3) is node
    assert document.references_to(node)[0].property_id == "bond.begin"


def test_rename_rejects_cross_document_local_duplicate_and_stale_targets_atomically() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="1" name="A"/></fonttable>'
        '<page id="1"><fragment id="2"><n id="3"/><n id="3"/></fragment></page>'
        "</CDXML>"
    )
    node = document.find(Node)[0]
    font_table = document.font_table
    assert font_table is not None
    font: Font = font_table.fonts[0]
    foreign = CDXMLDocument.from_string("<CDXML><page id='1'/></CDXML>").pages[0]
    before = document.to_string()

    with pytest.raises(MutationError, match="different document"):
        document.rename_id(foreign, 10)
    with pytest.raises(MutationError, match="document-scoped"):
        document.rename_id(font, 10)
    with pytest.raises(MutationError, match="ambiguous or unindexed"):
        document.rename_id(node, 10)

    assert document.to_string() == before


def test_safe_rename_rejects_stale_and_detached_wrappers() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/></fragment></page></CDXML>'
    )
    stale = document.get(Node, 3)
    assert stale is not None
    stale.raw_element.tag = "graphic"
    document.reindex()
    with pytest.raises(MutationError, match="wrapper is stale"):
        document.rename_id(stale, 4)
    current = document.find(Graphic)[0]
    parent = current.raw_element.getparent()
    assert parent is not None
    parent.remove(current.raw_element)
    with pytest.raises(MutationError, match="detached"):
        document.rename_id(current, 4)


def test_safe_delete_reports_external_references_and_leaves_everything_unchanged() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML xmlns:x="urn:preserve"><page id="1"><fragment id="2">'
        '<n id="3"/><n id="4"/><b id="5" B="3" E="4"/>'
        '<x:extension marker="keep"/>opaque-tail<!--keep-comment-->'
        '</fragment><scheme id="6"><step id="7" ReactionStepReactants="3 3 4"/>'
        "</scheme></page></CDXML>"
    )
    node = document.get(Node, 3)
    assert node is not None
    before = document.to_string()

    with pytest.raises(ObjectDeletionError) as captured:
        document.delete(node)

    error = captured.value
    assert error.target_id == 3
    assert {
        (item.source.xml_tag, item.property_id, item.target_id) for item in error.references
    } == {
        ("b", "bond.begin", 3),
        ("step", "reaction_step.reactants", 3),
    }
    assert document.to_string() == before
    assert document.get(Node, 3) is node
    assert document.references_to(node)


def test_safe_delete_allows_self_reference_and_internal_subtree_references() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3" SupersededBy="3"/>'
        "</fragment></page></CDXML>"
    )
    fragment = document.pages[0].fragments[0]
    self_referencing_node = fragment.nodes[0]

    document.delete(self_referencing_node)
    assert document.get(Node, 3) is None
    assert len(fragment.nodes) == 0

    internal_references = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    fragment = internal_references.pages[0].fragments[0]

    internal_references.delete(fragment)
    for object_id in (2, 3, 4, 5):
        assert internal_references.get(object_id) is None
    assert len(internal_references.pages[0].fragments) == 0


def test_safe_delete_detects_references_to_descendants_and_keeps_subtree_atomic() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/></fragment>'
        '<scheme id="5"><step id="6" ReactionStepReactants="3"/></scheme>'
        "</page></CDXML>"
    )
    page = document.pages[0]
    fragment = page.fragments[0]
    node = fragment.nodes[0]
    before = document.to_string()

    with pytest.raises(ObjectDeletionError) as captured:
        document.delete(fragment)

    assert captured.value.target_id == 2
    assert [(item.property_id, item.target_id) for item in captured.value.references] == [
        ("reaction_step.reactants", 3)
    ]
    assert document.to_string() == before
    assert document.get(Node, 3) is node
    assert page.fragments[0] is fragment


def test_safe_delete_ignores_unparseable_references_and_empty_reference_lists() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="not-an-id" E="4"/></fragment>'
        '<scheme id="6"><step id="7" ReactionStepReactants="3"/></scheme>'
        "</page></CDXML>"
    )
    fragment = document.pages[0].fragments[0]
    node = fragment.nodes[0]
    step = document.pages[0].reaction_schemes[0].reaction_steps[0]

    with pytest.raises(ObjectDeletionError):
        document.delete(node)
    step.reactants = ()
    assert document.references_to(node) == ()
    document.delete(node)
    assert document.get(Node, 3) is None

    malformed = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/>'
        '<b id="4" B="3 broken"/></fragment></page></CDXML>'
    )
    malformed_node = malformed.get(Node, 3)
    assert malformed_node is not None
    malformed_document_xml = malformed.to_string()
    malformed.delete(malformed_node)
    assert malformed.to_string() != malformed_document_xml


@pytest.mark.parametrize(
    "xml, xml_tag",
    [
        ('<CDXML><fonttable><font id="1" name="A"/></fonttable></CDXML>', "font"),
        ('<CDXML><fonttable><font id="1" name="A"/></fonttable></CDXML>', "fonttable"),
        ('<CDXML><colortable><color r="0" g="0" b="0"/></colortable></CDXML>', "color"),
        ('<CDXML><colortable><color r="0" g="0" b="0"/></colortable></CDXML>', "colortable"),
    ],
)
def test_safe_delete_rejects_resource_scope_until_resource_references_are_indexed(
    xml: str, xml_tag: str
) -> None:
    document = CDXMLDocument.from_string(xml)
    target_element = next(
        element
        for element in document.tree.iter()
        if isinstance(element.tag, str) and element.tag == xml_tag
    )
    target = document.wrap(target_element)
    before = document.to_string()

    with pytest.raises(MutationError, match="resource-aware deletion"):
        document.delete(target)

    assert document.to_string() == before


def test_safe_delete_rejects_foreign_stale_and_detached_targets() -> None:
    source = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/></fragment></page></CDXML>'
    )
    foreign = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/></fragment></page></CDXML>'
    )
    foreign_node = foreign.get(Node, 3)
    assert foreign_node is not None
    with pytest.raises(MutationError, match="different document"):
        source.delete(foreign_node)

    stale = source.get(Node, 3)
    assert stale is not None
    stale.raw_element.tag = "graphic"
    source.reindex()
    with pytest.raises(MutationError, match="wrapper is stale"):
        source.delete(stale)

    current = source.find(Graphic)[0]
    parent = current.raw_element.getparent()
    assert parent is not None
    parent.remove(current.raw_element)
    before = source.to_string()
    with pytest.raises(MutationError, match="detached"):
        source.delete(current)
    assert source.to_string() == before
