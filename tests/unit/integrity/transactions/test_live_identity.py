"""Copied handles must never create a second identity for a live XML row or edit."""

from __future__ import annotations

import pickle
from concurrent.futures import ThreadPoolExecutor
from copy import copy, deepcopy
from itertools import tee
from threading import Event, current_thread

import pytest
from lxml import etree
from tests.unit.integrity.transactions.interruption import foreign

from cdxml_om import (
    BoundingBox,
    CDXMLDocument,
    CDXMLElement,
    Graphic,
    MutationError,
    Point2D,
    Point3D,
    Text,
    UnknownElement,
)
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry import wrappers

SOURCE = (
    '<CDXML><page id="1"><t id="2" p="3 4"><s>A</s></t>'
    '<t id="3" p="7 8"><s>B</s></t><vendor/></page></CDXML>'
)


@pytest.mark.parametrize("copier", [copy, deepcopy])
@pytest.mark.parametrize(
    "kind",
    [
        "element",
        "unknown",
        "geometry",
        "global",
        "child",
        "iterator",
        "children",
        "xml",
        "registry",
        "members",
        "resources",
        "transaction",
        "status",
        "prepared",
    ],
)
def test_copying_live_handles_fails_before_accessing_or_advancing_the_source(copier, kind):
    doc = CDXMLDocument.from_string(SOURCE)
    registry = doc.objects
    xml = registry.candidates(CDXMLElement)
    doc.reindex()
    page = doc.pages[0]
    text, rows = doc.get(2), page.texts
    iterator = iter(rows)
    original = doc.to_string()
    tx = doc.begin()
    handles = {
        "element": text,
        "unknown": page.children[-1],
        "geometry": text.geometry,
        "global": doc.texts,
        "child": rows,
        "iterator": iterator,
        "children": page.iter_children(),
        "xml": xml,
        "registry": registry,
        "members": registry.collections,
        "resources": registry.resources,
        "transaction": tx,
        "status": registry.transaction,
        "prepared": doc.transaction(),
    }
    handle = handles[kind]
    text.geometry.translate(2, 3)
    assert doc.layout_pending
    with pytest.raises(TypeError, match=f"cannot copy live {type(handle).__name__}"):
        copier(handle)
    assert tx.active and doc.layout_pending and registry.transaction is handles["status"]
    assert next(iterator) is text and rows[1] is doc.get(3)
    tx.flush()
    assert text.position == Point2D(5, 7)
    tx.rollback()
    assert doc.to_string() == original and rows[0] is doc.get(2) is text
    with handles["prepared"]:
        text.geometry.translate(1, 2)
    assert text.position == Point2D(4, 6)


@pytest.mark.parametrize("copier", [copy, deepcopy])
def test_document_branches_and_geometry_space_selection_remain_supported(copier):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(2)
    geometry = text.geometry
    frame = geometry.in_space(geometry.page_space)
    frame.translate(2, 3)
    branch = copier(doc)
    cloned = branch.get(2)
    assert Text(branch, unwrap(cloned)) is cloned and cloned is not text
    assert copier(cloned.position) == Point2D(5, 7)
    cloned.position = (50, 60)
    assert text.position == frame.position == Point2D(5, 7)


def test_tee_buffers_a_single_live_cursor_without_copying_its_editor():
    doc = CDXMLDocument.from_string(SOURCE)
    first, second = tee(iter(doc.pages[0].texts))
    text = next(first)
    assert next(first) is doc.get(3)
    assert next(second) is text is doc.get(2) and next(second) is doc.get(3)
    assert list(first) == list(second) == []


def test_immutable_values_keep_standard_copy_and_serialization():
    doc = CDXMLDocument.from_string(SOURCE)
    values = (doc.get(2).position, Point3D(1, 2, 3), BoundingBox(1, 2, 3, 4))
    for value in values:
        assert copy(value) == deepcopy(value) == pickle.loads(pickle.dumps(value)) == value


def test_direct_construction_reuses_the_same_registered_logical_component():
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(2)
    row = unwrap(text)
    vendor = doc.pages[0].children[-1]
    with doc.transaction() as tx:
        text.geometry.translate(2, 3)
        assert Text(doc, row) is CDXMLElement(doc, row) is text
        assert UnknownElement(doc, unwrap(vendor)) is vendor
        assert Text(doc, row).position == Point2D(5, 7)
        Text(doc, row).position = (8, 9)
        assert doc.get(2).position == Point2D(8, 9)
        tx.rollback()
    assert Text(doc, row) is text and text.position == Point2D(3, 4)


@pytest.mark.parametrize("source", ["wrong_type", "foreign", "unowned"])
def test_construction_rejects_mismatches_without_displacing_the_live_owner(source):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(2)
    cls = Graphic if source == "wrong_type" else Text
    other = CDXMLDocument.from_string(SOURCE)
    raw = {
        "wrong_type": unwrap(text),
        "foreign": unwrap(other.get(2)),
        "unowned": etree.Element("t"),
    }[source]
    with pytest.raises(MutationError, match="expected a Graphic|different document"):
        cls(doc, raw)
    assert doc.get(2) is text and doc.wrap(unwrap(text)) is text


def test_constructor_cannot_reattach_a_deleted_row_and_rollback_restores_its_identity():
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(2)
    row = unwrap(text)
    with doc.transaction() as tx:
        doc.delete(text)
        assert Text(doc, row) is text and text.parent is None and doc.get(2) is None
        with pytest.raises(MutationError, match="detached"):
            Text(doc, row).position = (1, 2)
        tx.rollback()
    assert doc.get(2) is Text(doc, row) is text
    assert doc.pages[0].texts[0] is text and text.position == Point2D(3, 4)


def test_constructor_preserves_raw_exposure_pinned_versions_and_retag_invalidation():
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(2)
    raw = text.raw_element
    frozen = doc.__cdxml_snapshot__()
    assert Text(doc, raw) is text and doc.objects.raw_exposed
    with pytest.raises(RuntimeError, match="reindex"):
        doc.begin()
    raw.set("p", "10 20")
    doc.reindex()
    assert Text(doc, raw) is text and text.position == Point2D(10, 20)
    second = doc.__cdxml_snapshot__()
    raw.tag = "graphic"
    doc.reindex()
    assert Graphic(doc, raw) is doc.get(2)
    with pytest.raises(MutationError, match="expected a Text"):
        Text(doc, raw)
    with pytest.raises(MutationError, match="stale"):
        text.position = (9, 4)
    assert frozen().get(2).position == Point2D(3, 4)
    assert second().get(2).position == Point2D(10, 20)


@pytest.mark.parametrize("visitor", ["thread", "task"])
def test_constructor_and_retained_wrappers_respect_the_active_writer(visitor):
    doc = CDXMLDocument.from_string(SOURCE)
    text = doc.get(2)
    raw = unwrap(text)

    def attempt():
        with pytest.raises(RuntimeError, match="thread or task"):
            Text(doc, raw)
        with pytest.raises(TypeError, match="cannot copy live"):
            deepcopy(text)

    with doc.transaction():
        text.geometry.translate(2, 3)
        foreign(visitor, attempt)
    assert Text(doc, raw) is text and text.position == Point2D(5, 7)


def test_first_wrapper_claim_cannot_be_displaced_by_a_concurrent_constructor(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    raw = doc.tree.find("page/t")
    doc.reindex()
    main = current_thread()
    miss, resume = Event(), Event()
    model = wrappers._model

    def dispatch(element):
        if element is raw and current_thread() is not main:
            miss.set()
            assert resume.wait(timeout=4)
        return model(element)

    monkeypatch.setattr(wrappers, "_model", dispatch)
    with ThreadPoolExecutor(1) as pool:
        result = pool.submit(doc.wrap, raw)
        try:
            assert miss.wait(timeout=3)
            with pytest.raises(RuntimeError, match="thread or task"):
                Text(doc, raw)
        finally:
            resume.set()
        winner = result.result(timeout=3)
    assert Text(doc, raw) is doc.get(2) is winner
