"""Typed drawing inputs are independent of the lexical source and the solve cache."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Node, Point2D
from cdxml_om.core.errors import CodecError
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.geometry.coordinates.inputs import (
    ComponentKey,
    Initial,
    InitialParameter,
    Unreadable,
)

XML = (
    '<CDXML LineWidth=".3"><page><fragment>'
    '<n id="81" p="015.0, 16" Element="8"/><n id="82" p="22 16"/>'
    "</fragment></page></CDXML>"
)


def test_reading_or_editing_one_point_never_decodes_the_source_again(monkeypatch):
    doc = CDXMLDocument.from_string(XML)
    model = doc._fields.layout.model
    inputs = model.inputs
    # No demand-driven solve, scene placements or OM-keyed input cache at import.
    assert not model.state and not inputs._values and not model.drawing._plans
    assert len(inputs.basis.rows) == 3
    assert all(type(key) is ComponentKey for key in inputs.basis.rows)
    assert list(inputs.basis.rows.values())[1] == {
        Node.position.property_id: Initial(Point2D(15, 16), True),
        Node.element.property_id: InitialParameter(8, True),
    }
    first, second = doc.get(Node, 81), doc.get(Node, 82)
    read = FieldReader.read_field
    controls = {Node.position.property_id, Node.element.property_id, Node.charge.property_id}

    def watch(reader, element, key, **kwargs):
        assert key not in controls
        return read(reader, element, key, **kwargs)

    monkeypatch.setattr(FieldReader, "read_field", watch)
    for _ in range(2):
        assert first.position == Point2D(15, 16)
        assert first.element == 8
        assert not first.is_explicit(Node.charge) and first.charge == 0
        assert second.element == 6 and not second.is_explicit(Node.element)
        doc.clear_geometry_cache()
    assert 'p="015.0, 16"' in doc.to_string()
    second.geometry.translate(1, 2)
    assert second.position == Point2D(23, 18)
    assert first.position == Point2D(15, 16)
    doc.clear_geometry_cache()
    assert second.geometry.position == Point2D(23, 18)
    assert 'p="015.0, 16"' in doc.to_string()


def test_unreadable_inputs_remain_lossless_diagnosable_and_repairable():
    doc = CDXMLDocument.from_string(XML.replace('p="22 16"', 'p="no 16"'))
    rows = doc._fields.layout.model.inputs.basis.rows.values()
    assert any(isinstance(row.get(Node.position.property_id), Unreadable) for row in rows)
    assert 'p="no 16"' in doc.to_string()
    bad = doc.get(Node, 82)
    assert doc.get(Node, 81).position == Point2D(15, 16)
    with pytest.raises(CodecError):
        _ = bad.position
    bad.position = (25, 12)
    assert bad.position == Point2D(25, 12)
    assert CDXMLDocument.from_string(doc.to_string()).get(82).position == bad.position


def test_untracked_raw_access_and_typed_patches_refresh_the_basis_on_return():
    doc = CDXMLDocument.from_string(XML)
    node = doc.get(Node, 81)
    node.geometry.translate(4, -4)
    assert node.position == Point2D(19, 12)
    doc.auto_layout = False
    node.position = (26, 1)
    node.element = 16
    doc.auto_layout = True
    assert node.geometry.position == Point2D(26, 1)
    assert node.element == 16
    raw = node.raw_element
    raw.set("p", "83 0")
    raw.set("Element", "7")
    assert node.position == Point2D(83, 0)
    assert node.element == 7
    doc.reindex()
    assert doc.get(81).position == Point2D(83, 0)
    doc.get(81).geometry.translate(0, 2)
    assert doc.get(81).position == Point2D(83, 2)
    assert doc.get(81).element == 7


def test_inserting_and_retiring_a_component_cannot_reuse_a_stale_input():
    doc = CDXMLDocument.from_string(XML)
    rows = doc._fields.layout.model.inputs.basis.rows
    graph = doc.get(Node, 81).parent
    start = set(rows)
    first = graph.nodes.create(id=102, position=(101, 42))
    assert len(set(rows) - start) == 1
    assert first.geometry.position == Point2D(101, 42)
    doc.delete(first)
    assert set(rows) == start
    another = graph.nodes.create(position=(3, 9))
    assert doc.get(another.id) is another
    assert another.id != 102  # Retired IDs stay reserved.
    assert another.geometry.position == Point2D(3, 9)
    assert doc.get(81).position == Point2D(15, 16)
