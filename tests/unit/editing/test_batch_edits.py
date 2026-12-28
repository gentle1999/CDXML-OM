"""Observable batch edit, index and rollback contracts."""

from __future__ import annotations

from collections import UserList
from collections.abc import Iterator

import pytest
from lxml import etree

from cdxml_om import Arrow, CDXMLDocument, MutationError, Node, ObjectRegistry
from cdxml_om.core.ids import IdManager

BASE = '<CDXML><page id="1"><fragment id="2"/></page></CDXML>'


def test_assignment_and_creation_share_ordered_inputs_and_decoded_outputs() -> None:
    doc = CDXMLDocument.from_string(BASE)
    fragment = doc.pages[0].fragments[0]
    one, two = fragment.nodes.create_many([{}, {}])
    bond = fragment.bonds.create(begin=one, end=two)
    one.position = (12.5, 8.0)
    assert one.position.x == 12.5
    one.element = 8
    one.element = None
    assert one.element == 6
    bond.order = 1.5
    assert bond.order == fragment.bonds.create(begin=two, end=one, order=1.5).order
    bonds = UserList([bond, None])
    one.bond_ordering = bonds
    third = fragment.nodes.create(bond_ordering=bonds)
    bonds.clear()
    assert one.bond_ordering == third.bond_ordering == (bond, None)
    one.bond_ordering = None
    assert one.bond_ordering == ()
    assert doc.validate().is_valid


@pytest.mark.parametrize("value", ["", b"", bytearray(), set(), iter(())])
def test_non_reference_sequences_are_not_treated_as_empty_lists(value: object) -> None:
    doc = CDXMLDocument.from_string(BASE)
    nodes = doc.pages[0].fragments[0].nodes
    node = nodes.create()
    original = doc.to_string()
    with pytest.raises(MutationError, match="sequence"):
        node.bond_ordering = value
    with pytest.raises(MutationError, match="sequence"):
        nodes.create(bond_ordering=value)
    assert doc.to_string() == original


def test_batch_reserves_explicit_ids_first_and_preserves_order_and_references() -> None:
    doc = CDXMLDocument.from_string(BASE)
    frag = doc.pages[0].fragments[0]
    items = [{"position": (0, 0)}, {"id": 3, "element": 8}, {"element": 7}]
    first, second, third = frag.nodes.create_many(iter(items))
    assert [node.id for node in frag.nodes] == [4, 3, 5]
    assert first is doc.get(Node, 4) and second is doc.get(Node, 3)
    bonds = frag.bonds.create_many(
        [{"begin": first, "end": second}, {"begin": second, "end": third}]
    )
    assert [bond.id for bond in bonds] == [6, 7]
    assert [ref.source for ref in doc.references_to(second)] == bonds
    assert doc.validate().is_valid
    again = CDXMLDocument.from_string(doc.to_string())
    fragment = again.pages[0].fragments[0]
    assert fragment.bonds[0].end is fragment.nodes[1] is fragment.bonds[1].begin


def test_batch_checks_cardinality_and_places_the_group_at_a_legal_gap() -> None:
    doc = CDXMLDocument.from_string('<CDXML><!--keep--><page id="1"/><templategrid/></CDXML>')
    doc.pages.create_many([{}, {}])
    assert [child.xml_tag for child in doc.root.children] == ["page"] * 3 + ["templategrid"]
    assert doc.tree.xpath("count(//comment())") == 1
    before = doc.to_string()
    with pytest.raises(MutationError, match="maximum cardinality"):
        doc.root.font_tables.create_many([{}, {}])
    assert doc.to_string() == before
    assert doc.validate().is_valid


def test_bad_record_duplicate_id_or_failing_input_never_applies_a_prefix() -> None:
    doc = CDXMLDocument.from_string(BASE)
    nodes = doc.pages[0].fragments[0].nodes
    before = doc.to_string()

    def broken() -> Iterator[dict[str, object]]:
        yield {"id": 4}
        raise ValueError("input failed")

    assert nodes.create_many([]) == []
    for records in ([{}, {"invalid": 0}], [{"id": 8}, {"id": 8}], [{}, {"id": 1}]):
        with pytest.raises(MutationError):
            nodes.create_many(records)
    with pytest.raises(ValueError, match="input failed"):
        nodes.create_many(broken())
    with pytest.raises(TypeError, match="mapping"):
        nodes.create_many([{}, None])
    assert doc.to_string() == before and not nodes
    assert nodes.create().id == 3


@pytest.mark.parametrize("failure", ["index", "reserve"])
def test_injected_failure_in_middle_of_batch_restores_tree_identity_and_ids(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    doc = CDXMLDocument.from_string(BASE)
    fragment = doc.pages[0].fragments[0]
    nodes = fragment.nodes
    before = doc.to_string()
    index = ObjectRegistry.index_subtree
    reserve = IdManager.reserve

    def fail_index(self, child):
        index(self, child)
        if child.get("id") == "4":
            raise RuntimeError("second index write failed")

    def fail_reserve(self, value):
        reserve(self, value)
        if value == 4:
            raise RuntimeError("second reservation failed")

    with monkeypatch.context() as patch:
        if failure == "index":
            patch.setattr(ObjectRegistry, "index_subtree", fail_index)
        else:
            patch.setattr(IdManager, "reserve", fail_reserve)
        with pytest.raises(MutationError, match="rolled back"):
            nodes.create_many([{}, {}, {}])
    assert doc.to_string() == before and not nodes
    assert doc.get(2) is fragment and doc.get(3) is doc.get(4) is doc.get(5) is None
    assert [x.id for x in nodes.create_many([{}, {}, {}])] == [3, 4, 5]


def test_repeated_appends_reuse_valid_prefix_and_reindex_discards_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cdxml_om.core.editing import placement as tree_editor

    doc = CDXMLDocument.from_string(BASE)
    page = doc.pages[0]
    frag = page.fragments[0]
    original = tree_editor.content_tokens
    scans = 0

    def count(element, model):
        nonlocal scans
        if element is frag.raw_element:
            scans += 1
        return original(element, model)

    monkeypatch.setattr(tree_editor, "content_tokens", count)
    for _ in range(200):
        frag.nodes.create()
    page.groups.create()
    frag.nodes.create_many([{}, {}])
    assert scans == 1
    doc.delete(frag.nodes[-1])
    frag.nodes.create()
    assert scans == 2
    frag.raw_element.append(etree.Element("page", id="500"))
    doc.reindex()
    with pytest.raises(MutationError):
        frag.nodes.create()
    assert scans == 3


def test_find_and_unrelated_edits_preserve_selective_memberships(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1"><arrow id="2"/><fragment id="3"><n id="4"/></fragment></page></CDXML>'
    )
    page = doc.pages[0]
    frag = page.fragments[0]
    members = doc.objects.collections
    nodes = members.members(frag.raw_element, "node")
    arrows = members.members(None, "arrow")
    calls = []
    original = ObjectRegistry.wrap

    def track(self, element):
        calls.append(element.tag)
        return original(self, element)

    with monkeypatch.context() as patch:
        patch.setattr(ObjectRegistry, "wrap", track)
        (arrow,) = doc.find(Arrow)
    assert calls == ["arrow"]
    group = page.groups.create()
    assert nodes is members.members(frag.raw_element, "node")
    assert arrows is members.members(None, "arrow")
    nested = group.arrows.create()
    assert doc.find(Arrow) == [arrow, nested]
    doc.delete(group)
    assert doc.find(Arrow) == [arrow]
    assert nodes is members.members(frag.raw_element, "node")


def test_batch_resource_rows_skip_missing_font_ids_and_check_color_range() -> None:
    doc = CDXMLDocument.from_string('<CDXML LabelFont="2" LabelColor="5"><page id="1"/></CDXML>')
    fonts = doc.create_font_table().fonts
    with pytest.raises(MutationError):
        fonts.create_many([{"name": "A"}, {"name": "B", "id": 2}])
    assert not fonts
    assert [f.id for f in fonts.create_many([{"name": "A"}, {"name": "B"}])] == [1, 3]
    colors = doc.create_color_table().colors
    row = {"r": 0.0, "g": 0.0, "b": 0.0}
    before = doc.to_string()
    with pytest.raises(MutationError, match="5"):
        colors.create_many([row] * 4)
    assert doc.to_string() == before and not colors
    assert len(colors.create_many([row] * 3)) == 3


def test_font_assignment_and_typed_resource_changes_update_both_indexes() -> None:
    doc = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    font = doc.get_or_create_font("Original")
    run = doc.pages[0].texts.create().runs.create(content="label")
    run.font_resource = font
    doc.root.label_font_resource = font
    font.id = 21
    assert doc.root.label_font == run.font_id == 21
    assert run.font_resource is doc.root.label_font_resource is font
    run.font_id = 25
    before = doc.to_string()
    with pytest.raises(MutationError):
        font.id = 25
    assert before == doc.to_string()
    run.font_id = None
    font.id = 25
    assert doc.root.label_font_resource is font
    assert doc.validate().is_valid


def test_generator_may_reuse_a_row_but_not_a_stale_collection() -> None:
    doc = CDXMLDocument.from_string(BASE)

    def elements() -> Iterator[dict[str, int]]:
        row = {}
        for number in (6, 7, 8):
            row["element"] = number
            yield row

    fragment = doc.pages[0].fragments[0]
    assert [node.element for node in fragment.nodes.create_many(elements())] == [6, 7, 8]

    group = doc.pages[0].groups.create()
    saved = group.texts

    def retag() -> Iterator[dict[str, int]]:
        yield {}
        group.raw_element.tag = "fragment"
        doc.reindex()

    with pytest.raises(MutationError, match="stale"):
        saved.create_many(retag())
    assert not doc.texts


def test_generator_freezes_mutable_values_at_each_yield_and_keeps_model_identity() -> None:
    doc = CDXMLDocument.from_string(BASE)
    page = doc.pages[0]
    frag = page.fragments[0]
    other = page.fragments.create()
    scheme = page.reaction_schemes.create()

    def coordinates():
        xy = [0.0, 0.0]
        row = {"position": xy}
        for x in range(3):
            xy[0] = float(x)
            yield row
        xy.clear()

    def reactants():
        items = []
        for fragment in (frag, other):
            items[:] = [fragment]
            yield {"reactants": items}
        items.clear()

    nodes = frag.nodes.create_many(coordinates())
    first, second = scheme.reaction_steps.create_many(reactants())
    assert [n.position.x for n in nodes] == [0.0, 1.0, 2.0]
    assert first.reactants == (frag,) and second.reactants == (other,)
    assert doc.references_to(frag)[0].source is first
    doc.rename_id(other, 42)
    assert second.reactants == (other,)
    assert doc.validate().is_valid


def test_invalid_mutable_row_cannot_be_repaired_by_a_later_yield() -> None:
    doc = CDXMLDocument.from_string(BASE)
    nodes = doc.pages[0].fragments[0].nodes

    def rows():
        xy = [1.0]
        yield {"position": xy}
        xy.append(2.0)
        yield {"position": xy}

    with pytest.raises(MutationError):
        nodes.create_many(rows())
    assert not nodes and nodes.create().id == 3
