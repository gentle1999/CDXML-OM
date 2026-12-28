"""Compatibility regressions against unchanged ChemDraw 25.5 molecule exports."""

from __future__ import annotations

from hashlib import sha256

import pytest
from tests.paths import ROOT

from cdxml_om import (
    Bond,
    CDXMLDocument,
    CodecError,
    EnhancedStereoGroup,
    LineHeightMode,
    MutationError,
    Node,
    ObjectDeletionError,
    OvalStyle,
    RectangleStyle,
    Represent,
    Text,
)
from cdxml_om._generated._metadata import DATATYPE_METADATA
from cdxml_om.core.codecs import decode_property_value

MOLECULES = ROOT / "tests/fixtures/chemdraw/manual/molecules"
STEREO = ROOT / "tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/stereo"
CHEMDRAW_25_FILES = (
    "mol-basic-branched.cdxml",
    "mol-basic-linear.cdxml",
    "mol-formal-charge-zwitterion.cdxml",
    "mol-hydrogen-modes.cdxml",
    "mol-isotope-13c.cdxml",
    "mol-nickname-ethyl.cdxml",
    "mol-organic-multi-fragment.cdxml",
    "mol-query-atom-element-list.cdxml",
    "mol-query-atom-wildcard.cdxml",
    "mol-radical-methyl.cdxml",
    "mol-salt-multi-fragment.cdxml",
)


def _serialized_bytes(document: CDXMLDocument) -> bytes:
    return document.to_string().encode("utf-8")


def test_unchanged_chemdraw_25_molecules_validate_and_round_trip() -> None:
    available = {path.name for path in MOLECULES.glob("mol-*.cdxml")}
    assert set(CHEMDRAW_25_FILES) <= available

    for filename in CHEMDRAW_25_FILES:
        source = MOLECULES / filename
        document = CDXMLDocument.from_file(source)
        assert not document.validate().issues, filename
        reloaded = CDXMLDocument.from_string(document.to_string())
        assert not reloaded.validate().issues, filename


def test_represent_attribute_preserves_symbolic_and_numeric_legacy_values() -> None:
    source = MOLECULES / "mol-formal-charge-zwitterion.cdxml"
    original_bytes = source.read_bytes()
    document = CDXMLDocument.from_file(source)
    charge_representations = [
        item for item in document.find(Represent) if item.attribute_id == "Charge"
    ]
    assert charge_representations
    assert b'attribute="Charge"' in _serialized_bytes(document)

    representation = charge_representations[0]
    before = representation.raw_element.get("attribute")
    with pytest.raises(MutationError):
        representation.attribute_id = ""
    with pytest.raises(MutationError):
        representation.attribute_id = "not a property name"
    with pytest.raises(MutationError):
        representation.attribute_id = "Charge\x00"
    with pytest.raises(MutationError):
        representation.attribute_id = True  # type: ignore[assignment]
    with pytest.raises(MutationError):
        representation.attribute_id = 1.5  # type: ignore[assignment]
    assert representation.raw_element.get("attribute") == before == "Charge"
    representation.attribute_id = "ΔCharge"
    assert representation.attribute_id == "ΔCharge"
    representation.attribute_id = "Charge"

    for lexical in ("0014", " +14 ", "-1"):
        numeric_source = original_bytes.replace(
            b'attribute="Charge"', f'attribute="{lexical}"'.encode("ascii"), 1
        )
        assert numeric_source != original_bytes
        numeric_document = CDXMLDocument.from_string(numeric_source)
        numeric_representation = numeric_document.find(Represent)[0]
        expected = int(lexical)
        assert numeric_representation.attribute_id == expected
        assert f'attribute="{lexical}"'.encode("ascii") in _serialized_bytes(numeric_document)
        numeric_representation.attribute_id = expected
        assert numeric_representation.raw_element.get("attribute") == str(expected)
        assert numeric_document.find(Represent)[0].attribute_id == expected


def test_auto_line_height_is_a_typed_lexical_value() -> None:
    document = CDXMLDocument.from_file(MOLECULES / "mol-salt-multi-fragment.cdxml")
    text_nodes = document.find(Text)
    assert len(text_nodes) == 2
    assert [text.line_height for text in text_nodes] == [LineHeightMode.AUTO, LineHeightMode.AUTO]
    assert [text.label_line_height for text in text_nodes] == [
        LineHeightMode.AUTO,
        LineHeightMode.AUTO,
    ]

    first = text_nodes[0]
    first.line_height = LineHeightMode.AUTO
    assert first.raw_element.get("LineHeight") == "auto"
    with pytest.raises(MutationError):
        first.line_height = "Auto"  # type: ignore[assignment]
    with pytest.raises(MutationError):
        first.line_height = True  # type: ignore[assignment]
    assert first.raw_element.get("LineHeight") == "auto"

    reloaded = CDXMLDocument.from_string(document.to_string())
    assert [text.line_height for text in reloaded.find(Text)] == [
        LineHeightMode.AUTO,
        LineHeightMode.AUTO,
    ]
    assert b'LineHeight="auto"' in _serialized_bytes(reloaded)

    root_document = CDXMLDocument.from_string('<CDXML LabelLineHeight="auto"/>')
    assert root_document.root.label_line_height is LineHeightMode.AUTO


def test_bond_circular_ordering_preserves_nullable_slots_and_positions() -> None:
    source = MOLECULES / "mol-organic-multi-fragment.cdxml"
    document = CDXMLDocument.from_file(source)
    bonds = document.find(Bond)
    circular_bonds = [bond for bond in bonds if bond.raw_element.get("BondCircularOrdering")]
    assert circular_bonds

    for bond in circular_bonds:
        raw_ids = bond.raw_reference_id("bond_circular_ordering")
        assert isinstance(raw_ids, tuple)
        resolved = bond.bond_circular_ordering
        assert len(resolved) == len(raw_ids)
        assert all(value is None or type(value) is Bond for value in resolved)
        assert tuple(0 if value is None else value.id for value in resolved) == raw_ids
        original_raw = bond.raw_element.get("BondCircularOrdering")
        bond.bond_circular_ordering = resolved
        assert bond.raw_element.get("BondCircularOrdering") == original_raw

    reloaded = CDXMLDocument.from_string(document.to_string())
    assert not reloaded.validate().issues
    assert [
        bond.raw_reference_id("bond_circular_ordering")
        for bond in reloaded.find(Bond)
        if bond.raw_element.get("BondCircularOrdering")
    ] == [bond.raw_reference_id("bond_circular_ordering") for bond in circular_bonds]


def test_null_slots_do_not_claim_id_zero_or_create_inbound_references() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4" Order="1" BondCircularOrdering="0 0"/>'
        "</fragment></page></CDXML>"
    )
    fragment = document.pages[0].fragments[0]
    circular_bond = fragment.bonds[0]
    node_zero = fragment.nodes.create(id=0, element=6)

    assert document.get(Node, 0) is node_zero
    assert circular_bond.bond_circular_ordering == (None, None)
    assert document.references_to(node_zero) == ()
    document.delete(node_zero)
    assert document.get(0) is None
    assert circular_bond.raw_element.get("BondCircularOrdering") == "0 0"


def test_real_id_zero_references_are_indexed_and_renamed_without_touching_slots() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="0"/><n id="3"/>'
        '<b id="4" B="0" E="3" Order="1" BondCircularOrdering="0 0"/>'
        "</fragment></page></CDXML>"
    )
    node_zero = document.get(Node, 0)
    assert type(node_zero) is Node
    assert node_zero is not None
    bond = document.find(Bond)[0]

    assert bond.begin is node_zero
    assert bond.bond_circular_ordering == (None, None)
    references = [
        (reference.property_id, reference.target_id)
        for reference in document.references_to(node_zero)
    ]
    assert references == [("bond.begin", 0)]
    document.rename_id(node_zero, 7)
    assert bond.raw_element.get("B") == "7"
    assert bond.raw_element.get("BondCircularOrdering") == "0 0"
    assert document.get(Node, 7) is node_zero


def test_nullable_reference_setter_rejects_a_real_bond_with_sentinel_id_atomically() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4" Order="1" BondCircularOrdering="0"/>'
        "</fragment></page></CDXML>"
    )
    fragment = document.pages[0].fragments[0]
    nodes = fragment.nodes.all()
    source = fragment.bonds[0]
    zero_bond = fragment.bonds.create(id=0, begin=nodes[0], end=nodes[1], order=1)
    before = source.raw_element.get("BondCircularOrdering")

    with pytest.raises(MutationError, match="null-slot sentinel"):
        source.bond_circular_ordering = (zero_bond, None)
    assert source.raw_element.get("BondCircularOrdering") == before == "0"
    assert document.references_to(zero_bond) == ()


def test_rename_to_null_sentinel_is_atomic_for_incoming_bond_ordering() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4" Order="1"/>'
        '<b id="6" B="3" E="4" Order="1"/></fragment></page></CDXML>'
    )
    first, target = document.find(Bond)
    first.bond_circular_ordering = (target, None)
    before = document.to_string()
    target_id = target.id
    references = document.references_to(target)

    with pytest.raises(MutationError, match="null-slot sentinel"):
        document.rename_id(target, 0)

    assert document.to_string() == before
    assert document.get(Bond, target_id) is target
    assert document.references_to(target) == references
    assert first.bond_circular_ordering == (target, None)


def test_safe_delete_sees_real_bond_ordering_refs_but_not_null_slots() -> None:
    document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><fragment id="2"><n id="3"/><n id="4"/>'
        '<b id="5" B="3" E="4" Order="1" BondCircularOrdering="0 6"/>'
        '<b id="6" B="3" E="4" Order="1"/></fragment></page></CDXML>'
    )
    first, target = document.find(Bond)
    assert first.bond_circular_ordering == (None, target)

    with pytest.raises(ObjectDeletionError) as exc_info:
        document.delete(target)
    incoming = [
        (reference.property_id, reference.target_id) for reference in exc_info.value.references
    ]
    assert incoming == [("dtd.b.bond_circular_ordering", 6)]
    assert document.get(Bond, 6) is target
    assert first.bond_circular_ordering == (None, target)


@pytest.mark.parametrize(
    ("file", "tag", "xml_name", "field", "member", "invalid"),
    (
        (
            "F01",
            "t",
            "CaptionLineHeight",
            "caption_line_height",
            LineHeightMode.VARIABLE,
            "Variable",
        ),
        ("F11", "graphic", "RectangleType", "rectangle_type", RectangleStyle.PLAIN, ""),
        ("F12", "graphic", "OvalType", "oval_type", OvalStyle.EMPTY, "Plain"),
    ),
)
def test_observed_xml_tokens_preserve_numeric_support_and_absence(
    file: str,
    tag: str,
    xml_name: str,
    field: str,
    member: LineHeightMode | RectangleStyle | OvalStyle,
    invalid: str,
) -> None:
    token = member.value
    source = ROOT / f"tests/fixtures/chemdraw/experiments/01/saved/{file}.cdxml"
    meta = DATATYPE_METADATA[field]
    assert "urn:sha256:" + sha256(source.read_bytes()).hexdigest() in {
        item.uri for item in meta.provenance
    }
    doc = CDXMLDocument.from_file(source)
    obj = doc.texts[0] if tag == "t" else doc.graphics[0]
    assert getattr(obj, field) is member
    assert obj.raw_element.get(xml_name) == token
    for bad in (token, invalid, True, "3", "other"):
        with pytest.raises(MutationError):
            setattr(obj, field, bad)
        assert obj.raw_element.get(xml_name) == token
    setattr(obj, field, 7)
    assert getattr(obj, field) == 7
    assert obj.raw_element.get(xml_name) == "7"
    setattr(obj, field, None)
    assert getattr(obj, field) is None
    assert xml_name not in obj.raw_element.attrib
    setattr(obj, field, member)
    reloaded = CDXMLDocument.from_string(doc.to_string())
    assert getattr(reloaded.texts[0] if tag == "t" else reloaded.graphics[0], field) is member
    prop_id = "dtd.CDXML.caption_line_height" if tag == "t" else f"dtd.graphic.{field}"
    with pytest.raises(CodecError):
        decode_property_value(prop_id, invalid)


def test_variable_caption_height_does_not_relax_line_or_label_heights() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML CaptionLineHeight="variable" LabelLineHeight="variable">'
        '<page><t LineHeight="variable"><s>Text</s></t></page></CDXML>'
    )
    assert doc.root.caption_line_height is LineHeightMode.VARIABLE
    assert {issue.property_id for issue in doc.validate().errors} == {
        "dtd.CDXML.label_line_height",
        "dtd.t.line_height",
    }


@pytest.mark.parametrize(
    ("stem", "empty_slot"), [("stereo-wedge-bond", 2), ("stereo-hash-bond", 3)]
)
def test_stereocenter_bond_ordering_retains_implicit_slot(stem: str, empty_slot: int) -> None:
    source = STEREO / f"{stem}.cdxml"
    doc = CDXMLDocument.from_file(source)
    (center,) = [n for n in doc.find(Node) if n.bond_ordering]
    slots = center.bond_ordering
    assert len(slots) == 4 and slots[empty_slot] is None
    assert {bond for bond in slots if bond is not None} == {
        bond for bond in doc.find(Bond) if center in (bond.begin, bond.end)
    }
    assert doc.validate().is_valid
    first = slots[0]
    assert first is not None
    before = doc.to_string()
    center.bond_ordering = slots
    assert doc.to_string() == before
    with pytest.raises(MutationError, match="null-slot sentinel"):
        doc.rename_id(first, 0)
    assert doc.to_string() == before
    doc.rename_id(first, 20000)
    assert center.raw_reference_ids("bond_ordering")[0] == 20000
    reloaded = CDXMLDocument.from_string(doc.to_string())
    (reloaded_center,) = [n for n in reloaded.find(Node) if n.bond_ordering]
    assert reloaded_center.bond_ordering[empty_slot] is None
    assert reloaded_center.bond_ordering[0] is reloaded.get(Bond, 20000)
    with pytest.raises(ObjectDeletionError):
        doc.delete(first)


@pytest.mark.parametrize(
    ("stem", "value", "count"), [("abs", "Absolute", 1), ("and", "And", 2), ("or", "Or", 2)]
)
def test_native_stereo_groups_preserve_exact_spelling_and_integers(
    stem: str, value: str, count: int
) -> None:
    source = STEREO / f"stereo-enhanced-{stem}.cdxml"
    assert "urn:sha256:" + sha256(source.read_bytes()).hexdigest() in {
        p.uri for p in DATATYPE_METADATA["enhanced_stereo_type"].provenance
    }
    doc = CDXMLDocument.from_file(source)
    members = [node for node in doc.find(Node) if node.enhanced_stereo_type is not None]
    assert len(members) == count and all(
        node.enhanced_stereo_type is EnhancedStereoGroup(value) for node in members
    )
    if count > 1:
        assert {node.enhanced_stereo_group_num for node in members} == {1}
    node = members[0]
    with pytest.raises(MutationError):
        node.enhanced_stereo_type = value.upper()
    assert node.raw_attributes["EnhancedStereoType"] == value
    node.enhanced_stereo_type = 3
    assert node.raw_attributes["EnhancedStereoType"] == "3"
    node.enhanced_stereo_type = EnhancedStereoGroup.ABSOLUTE
    reloaded = CDXMLDocument.from_string(doc.to_string())
    assert any(n.enhanced_stereo_type is EnhancedStereoGroup.ABSOLUTE for n in reloaded.find(Node))
    assert reloaded.validate().is_valid
