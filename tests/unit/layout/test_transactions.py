"""Logical geometry and indexed edits publish or roll back together."""

from __future__ import annotations

import pytest
from tests.unit.layout.faults import observe_placements

from cdxml_om import (
    CDXMLDocument,
    CDXMLElement,
    Fragment,
    MutationError,
    Node,
    Point2D,
    Text,
    TextRun,
)

SOURCE = (
    '<CDXML LineWidth="1" BoundingBox="-3.50 -5 20 4"><page>'
    '<fragment id="2" BoundingBox="-3.50,-5  20,4">'
    '<n id="11" p="0 0" Element="7" Vendor="intact">'
    '<t p="-3.50, 3" BoundingBox="-3.50 -5 3.50 4"><s>N</s></t></n>'
    '<n id="12" p="20 0"/><b id="13" B="11" E="12"/>'
    '</fragment><!-- retained --><extra foo="bar"/></page></CDXML>'
)


def test_zero_edit_and_manual_mode_leave_every_unrelated_value_intact() -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    assert doc.auto_layout
    before = doc.to_string()
    doc.to_svg()
    doc.validate()
    assert doc.to_string() == before
    doc.auto_layout = False
    atom = doc.find(Node)[0]
    atom.position = (1, 0)
    assert doc.to_string() == before.replace('p="0 0"', 'p="1.0 0.0"')
    doc.auto_layout = True
    assert atom.texts[0].position == Point2D(-3.5, 3)
    atom.position = (2, 0)
    assert atom.texts[0].position == Point2D(-2.5, 3)
    with pytest.raises(TypeError):
        doc.auto_layout = "no"


def test_moving_an_atom_uses_only_typed_om_and_keeps_lexical_details(monkeypatch) -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.find(Node)[0]
    before = doc.to_string()

    def unexpected(*args, **kwargs):
        pytest.fail("layout must not use XML escape hatches or a renderer")

    with monkeypatch.context() as m:
        for name in ("to_svg", "to_string", "to_file", "from_file", "from_string"):
            m.setattr(CDXMLDocument, name, unexpected)
        m.setattr(CDXMLDocument, "tree", property(unexpected))
        for name in ("raw_element", "raw_attributes", "xml_tag"):
            m.setattr(CDXMLElement, name, property(unexpected))
        atom.position = (-0.125, 0)
        assert atom.texts[0].position == Point2D(-3.625, 3)
        assert doc.root.bounding_box.left == -3.625
        assert doc.find(Fragment)[0].bounding_box == doc.root.bounding_box
    assert doc.to_string() == (
        before.replace('p="0 0"', 'p="-0.125 0.0"')
        .replace("-3.50", "-3.625")
        .replace(" 3.50 4", " 3.375 4")
    )


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
def test_late_failure_restores_primary_write_every_placement_and_indexes(
    monkeypatch, failure
) -> None:
    doc = CDXMLDocument.from_string(SOURCE)
    initial = doc.to_string()
    fragment = doc.find(Fragment)[0]
    first = fragment.nodes[0]
    refs = doc.references_to(first)
    calls = []

    def fail_at_root(owner, property_id):
        calls.append(property_id)
        if owner is doc.root:
            raise failure("after last dependent write")

    with monkeypatch.context() as m:
        observe_placements(m, fail_at_root)
        first.position = (-10, 2)
        with pytest.raises(MutationError if failure is RuntimeError else failure):
            doc.to_string()
    assert (
        calls
        == [Node.position.property_id, Text.position.property_id]
        + [Text.bounding_box.property_id] * 3
    )
    assert doc.to_string() == initial
    # No failed transaction may pin transient wrappers or establish a new margin.
    assert not doc._fields.layout.model.origins
    assert not doc.layout_pending
    assert doc.references_to(first) == refs
    assert doc.get(Node, 11) is first
    assert fragment.bonds[0].begin is first
    first.position = (-3, 2)
    assert first.texts[0].position == Point2D(-6.5, 5)
    assert doc.root.bounding_box.left == -6.5


def test_failed_reflow_also_rolls_back_character_data_and_child_id_reservations(
    monkeypatch,
) -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 10 10"><page id="1">'
        '<t id="2" BoundingBox="0 0 10 10" p="0 8"><s>ab</s></t></page></CDXML>'
    )
    initial = doc.to_string()
    run = doc.find(TextRun)[0]
    with monkeypatch.context() as m:

        def fail(*args):
            raise RuntimeError("index failure")

        observe_placements(m, fail)
        with pytest.raises(MutationError):
            run.content = "fresh"
        assert doc.to_string() == initial
        with pytest.raises(MutationError):
            doc.pages[0].texts.create(position=(120, 120), bounding_box=(115, 112, 135, 122))
        assert doc.to_string() == initial
        assert run.content == "ab"
    added = doc.pages[0].texts.create(position=(20, 20), bounding_box=(20, 10, 35, 22))
    assert added.id == 3
    assert doc.root.bounding_box.right == 35


def test_repairing_legacy_coordinates_is_not_blocked_by_another_bad_reference() -> None:
    malformed = SOURCE.replace('p="0 0"', 'p="invalid"').replace('E="12"', 'E="99"')
    doc = CDXMLDocument.from_string(malformed)
    atom = doc.find(Node)[0]
    atom.position = (0, 0)
    assert atom.position == Point2D(0, 0)
    assert atom.texts[0].position == Point2D(-3.5, 3)
    doc.find(Fragment)[0].bonds[0].end = doc.find(Node)[1]
    atom.position = (1, 2)
    assert atom.texts[0].position == Point2D(-2.5, 5)


def test_committed_frame_history_lives_only_with_its_attached_owner():
    doc = CDXMLDocument.from_string(
        SOURCE.replace("-3.50", "-10.50", 1).replace("-3.50", "-7.50", 1)
    )
    fragment = doc.find(Fragment)[0]
    fragment.nodes[0].position = (-12, 0)
    assert fragment.bounding_box.left < -7.5
    history = doc._fields.layout.model.origins
    assert set(history) == {doc.root, fragment}
    doc.delete(fragment)
    assert set(history) == {doc.root}
    doc.reindex()
    assert not history
