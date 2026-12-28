"""Only typed editors can change a retained document's live binding indexes."""

from contextlib import ExitStack, nullcontext

import pytest

from cdxml_om import Bond, CDXMLDocument, MutationError, Node

XML = (
    '<CDXML><page id="10"><fragment id="11">'
    '<n id="12" p="1 1"/><n id="13" p="20 20"/><b id="14" B="12" E="13"/>'
    "</fragment></page></CDXML>"
)


@pytest.mark.parametrize("transactional", (False, True))
@pytest.mark.parametrize(
    "method",
    (
        "index_subtree",
        "unindex_subtree",
        "update_property",
        "update_input",
        "preserve_property",
        "preserve_input",
        "preserve_subtree",
        "project_references",
    ),
)
def test_registry_methods_cannot_bypass_the_editor_or_export_undo(method, transactional):
    doc = CDXMLDocument.from_string(XML)
    foreign = CDXMLDocument.from_string(XML)
    node, bond = doc.get(12), doc.get(14)
    raw, link = node.raw_element, bond.raw_element
    doc.reindex()
    registry = doc.objects
    alien = foreign.get(12).raw_element
    alien.set("id", "1")
    original = doc.to_string()
    with ExitStack() as borrowed:
        params = {
            "index_subtree": (alien,),
            "unindex_subtree": (raw,),
            "update_property": (alien, Node.id.property_id),
            "update_input": (alien, Node.position.property_id),
            "preserve_property": (raw, Node.id.property_id, borrowed),
            "preserve_input": (raw, Node.position.property_id, borrowed),
            "preserve_subtree": (raw, borrowed),
            "project_references": (link, Bond.begin.property_id, ()),
        }
        kwargs = {"inserting": True} if method == "preserve_subtree" else {}
        with doc.transaction() if transactional else nullcontext():
            with pytest.raises(RuntimeError, match="active document mutation"):
                getattr(registry, method)(*params[method], **kwargs)
            assert doc.to_string() == original
            assert doc.get(1) is None
            assert doc.get(12) is bond.begin is node
            assert doc.references_to(node)[0].source is bond
            doc.rename_id(node, 9)
            added = doc.get(11).nodes.create(position=(30, 20))
    assert doc.get(12) is None
    assert doc.get(9) is bond.begin is node
    assert doc.get(1) is added
    assert doc.references_to(node)[0].source is bond
    assert CDXMLDocument.from_string(doc.to_string()).get(14).begin.id == 9


@pytest.mark.parametrize(
    "misuse", ("attached", "alien attached", "alien detached", "alien parent", "kind", "repeat")
)
def test_numbering_rejects_a_whole_batch_before_writing_any_row(misuse):
    doc, other = CDXMLDocument.from_string(XML), CDXMLDocument.from_string(XML)
    parent = doc.get(11).raw_element
    foreign = other.get(11).raw_element
    first = parent.makeelement("n")
    bad = {
        "attached": parent[0],
        "alien attached": foreign[0],
        "alien detached": foreign.makeelement("n"),
        "alien parent": parent.makeelement("n"),
        "kind": parent.makeelement("b"),
        "repeat": first,
    }[misuse]
    saved = bad.get("id"), doc.to_string(), other.to_string()
    batch = doc.objects.ids.batch()
    with pytest.raises(MutationError):
        batch.assign(
            foreign if misuse == "alien parent" else parent, "node", [(first, None), (bad, None)]
        )
    assert first.get("id") is None
    assert (bad.get("id"), doc.to_string(), other.to_string()) == saved
    assert doc.objects.ids.document.next_available() == 1
    batch.assign(parent, "node", [(first, None)])
    assert first.get("id") == "1"
