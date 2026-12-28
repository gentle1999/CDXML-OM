"""Document identity, live views, and lifetime of edited XML subtrees."""

from __future__ import annotations

import gc
from weakref import ref

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument, MutationError, Node, ObjectRegistry


def test_deleted_subtrees_do_not_accumulate_in_a_long_lived_document() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    page = doc.pages[0]
    fragments = page.fragments
    released = []
    for _ in range(100):
        fragment = fragments.create()
        node = fragment.nodes.create()
        assert node.id is not None
        assert doc.get(node.id) is node
        released.extend([ref(fragment), ref(node)])
        doc.delete(fragment)
        assert doc.get(node.id) is None
        del node, fragment

    gc.collect()
    assert not fragments
    assert all(weak() is None for weak in released)
    assert doc.get(1) is page
    assert fragments.create().id == 202


def test_reindex_after_raw_removal_releases_old_views_and_keeps_live_identity() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/></fragment></page></CDXML>'
    )
    fragment = doc.pages[0].fragments[0]
    nodes = fragment.nodes
    first, other = nodes
    gone = ref(first)
    fragment.raw_element.remove(first.raw_element)
    fragment.raw_element.append(etree.Element("n", id="8"))
    doc.reindex()
    del first
    gc.collect()
    assert gone() is None
    assert nodes[0] is other is doc.get(4)
    assert nodes[-1] is doc.get(8)
    assert doc.get(3) is None
    with pytest.raises(MutationError, match="reserved"):
        nodes.create(id=3)


def test_collection_indexing_wraps_only_requested_members(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2">'
        + "".join(f'<n id="{i}"/>' for i in range(3, 103))
        + "</fragment></page></CDXML>"
    )
    fragment = doc.pages[0].fragments[0]
    calls = 0
    wrap = ObjectRegistry.wrap

    def counted(self: ObjectRegistry, element: etree.Element):
        nonlocal calls
        if element.tag == "n":
            calls += 1
        return wrap(self, element)

    monkeypatch.setattr(ObjectRegistry, "wrap", counted)
    assert len(fragment.nodes) == 100
    assert calls == 0
    assert fragment.nodes[-1].id == 102
    assert [n.id for n in fragment.nodes[3:0:-1]] == [6, 5, 4]
    assert calls == 4
    assert [fragment.nodes[i].id for i in range(100)] == list(range(3, 103))
    assert calls == 104


def test_parent_and_global_views_refresh_on_typed_edits_and_reindex() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"><group id="2"/></page></CDXML>')
    groups = doc.groups
    page = doc.pages[0]
    children = page.groups
    first = children[0]
    assert groups.all() == [first]
    second = page.groups.create()
    assert groups[:] == children.all() == [first, second]
    nested = second.groups.create()
    assert groups[-1] is nested
    assert children[1:] == [second]
    doc.delete(second)
    assert groups.all() == children[:] == [first]
    with pytest.raises(MutationError, match="detached"):
        second.groups.create()
    first.raw_element.tag = "n"
    doc.reindex()
    assert not children and not groups
    assert isinstance(doc.get(2), Node)


def test_raw_retag_must_not_allow_stale_collection_removal() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"><group id="2"/></page></CDXML>')
    children = doc.pages[0].groups
    old = children[0]
    old.raw_element.tag = "graphic"
    doc.reindex()
    before = doc.to_string()
    with pytest.raises(MutationError, match="stale"):
        children.remove(old)
    assert doc.to_string() == before


def test_stale_wrapper_cannot_write_fields_shared_with_the_new_tag() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"><graphic id="2"/></page></CDXML>')
    old = doc.graphics[0]
    old.raw_element.tag = "n"
    doc.reindex()
    current = doc.get(Node, 2)
    assert current is not None
    before = doc.to_string()
    with pytest.raises(MutationError, match="stale"):
        old.visible = False
    with pytest.raises(MutationError, match="stale"):
        old.color_resource = None
    assert doc.to_string() == before
    current.visible = False
    assert current.visible is False


def test_failed_subtree_index_commit_does_not_consume_an_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"><fragment id="2"/></page></CDXML>')
    nodes = doc.pages[0].fragments[0].nodes
    before = doc.to_string()
    original = ObjectRegistry.index_subtree

    def fail_after_indexing(self: ObjectRegistry, element: etree.Element) -> None:
        original(self, element)
        raise RuntimeError("injected index failure")

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "index_subtree", fail_after_indexing)
        with pytest.raises(MutationError, match="rolled back"):
            nodes.create()
    assert doc.to_string() == before and len(nodes) == 0
    assert doc.get(3) is None
    assert nodes.create().id == 3


def test_failed_reference_assignment_restores_both_directions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    fragment = doc.pages[0].fragments[0]
    first, second = fragment.nodes
    bond = fragment.bonds[0]
    before = doc.to_string()
    original = ObjectRegistry.update_property

    def fail_after_indexing(self: ObjectRegistry, element: etree.Element, key: str) -> None:
        original(self, element, key)
        raise RuntimeError("injected reference update failure")

    monkeypatch.setattr(ObjectRegistry, "update_property", fail_after_indexing)
    with pytest.raises(MutationError, match="rolled back"):
        bond.begin = second
    assert doc.to_string() == before
    assert bond.begin is first
    assert [link.property_id for link in doc.references_to(first)] == ["bond.begin"]
    assert [link.property_id for link in doc.references_to(second)] == ["bond.end"]


def test_resource_validation_reads_current_xml_independently_of_live_views(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="0" g="0" b="0"/></colortable>'
        '<fonttable><font id="6" name="A"/></fonttable>'
        '<page id="1"><t id="2"><s font="6" color="2">one</s>'
        '<s font="6" color="2">two</s></t></page></CDXML>'
    )
    color = doc.colors[0]
    font = doc.fonts[0]

    def unexpected_wrap(*args):
        pytest.fail("valid resource links should not construct model instances")

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "wrap", unexpected_wrap)
        assert not doc.validate().issues

    table = doc.color_table
    assert table is not None
    table.raw_element.remove(color.raw_element)
    font.raw_element.set("id", "8")
    assert [issue.code for issue in doc.validate().errors].count("dangling-resource-reference") == 4
    doc.reindex()
    assert not doc.colors and doc.fonts == (font,)


def test_id_probes_do_not_consume_or_permanently_exclude_ids() -> None:
    from cdxml_om.core.ids import IdManager

    ids = IdManager(list(range(1000, 0, -1)))
    assert ids.next_available([1001]) == 1002
    assert ids.next_available() == ids.next_available() == 1001
    ids.reserve(1001)
    assert ids.allocate() == 1002


def test_clean_validation_uses_the_current_tree_without_materializing_graph_wrappers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )

    def unexpected_wrap(*args):
        pytest.fail("clean graph validation should not construct model instances")

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "wrap", unexpected_wrap)
        assert not doc.validate().issues

    old = doc.get(3)
    assert old is not None
    old.raw_element.set("id", "8")
    assert [issue.code for issue in doc.validate().errors] == ["dangling-reference"]
    assert doc.get(3) is old  # validation did not silently edit the live indexes
    doc.reindex()
    assert doc.get(8) is old and doc.get(3) is None


def test_foreign_xml_cannot_resolve_a_bond_against_an_unrelated_document() -> None:
    source = (
        '<CDXML><page id="1"><fragment id="2"><n id="3" Element="6"/>'
        '<n id="4"/><b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    doc = CDXMLDocument.from_string(source)
    other = CDXMLDocument.from_string(source.replace('Element="6"', 'Element="8"'))
    bond = other.pages[0].fragments[0].bonds[0]
    assert bond.begin.element == 8
    for wrap in (doc.wrap, doc.objects.wrap):
        with pytest.raises(MutationError, match="different document"):
            wrap(bond.raw_element)
    with pytest.raises(MutationError, match="different document"):
        doc.read_field(bond.raw_element, "bond.begin")
    assert doc.get(5).begin.element == 6
    assert other.get(5) is bond


def test_detached_subtree_remains_readable_until_moved_to_another_document() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/>'
        '<b id="4" B="3" E="3"/></fragment></page></CDXML>'
    )
    frag = doc.pages[0].fragments[0]
    bond = frag.bonds[0]
    doc.delete(frag)
    assert frag.nodes[0].parent is frag
    assert frag.children[-1] is bond
    with pytest.raises(MutationError, match="detached"):
        frag.nodes.create()
    other = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    other.pages[0].raw_element.append(frag.raw_element)
    other.reindex()
    with pytest.raises(MutationError, match="different document"):
        _ = bond.begin
    assert other.get(4).begin is other.get(3)


@pytest.mark.parametrize("tag", ["example", "page", "{urn:extension}CDXML"])
def test_validation_and_parse_share_the_document_root_constraint(tag: str) -> None:
    from cdxml_om import ParseError

    doc = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    root = doc.tree.getroot()
    root.tag = tag
    doc.reindex()
    report = doc.validate()
    assert not report.is_valid
    assert any(i.category == "document" and i.code == "invalid-root" for i in report.errors)
    with pytest.raises(ParseError):
        CDXMLDocument.from_string(doc.to_string())
    root.tag = "CDXML"
    doc.reindex()
    assert doc.validate().is_valid
