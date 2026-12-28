"""User-managed transactions keep typed edits, references and layout in one commit."""

import gc
import sys
from weakref import ref

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D


def _document():
    return CDXMLDocument.from_string(
        '<CDXML><page><fragment id="7"><n id="1" p="60 50"/><n id="2" p="60 90"/>'
        '<b id="3" B="1" E="2" Z="3"/><n id="4" p="40 70"/><n id="5" p="40 90"/>'
        '<b id="6" B="4" E="5" Z="4"/></fragment>'
        '<arrow id="8" Head3D="10 15 0" Tail3D="20 35 0"/></page>'
        '<page><group id="9"><arrow Visible="no" Head3D="0 0 0" Tail3D="0 40 0"/>'
        "</group></page></CDXML>"
    )


def _cross(doc):
    doc.get(1).geometry.translate(-40, 20)
    doc.rename_id(doc.get(6), 16)


def _check_cross(doc):
    assert doc.get(1).position == Point2D(20, 70)
    assert tuple(doc.get(3).crossing_bonds) == (doc.get(16),)
    assert tuple(doc.get(16).crossing_bonds) == (doc.get(3),)
    assert not doc.validate().errors


@pytest.mark.parametrize("close", ["exit", "handle", "document"])
def test_transactions_publish_native_references_and_solve_on_commit(close):
    expected = _document()
    _cross(expected)
    doc = _document()
    assert not doc.in_transaction
    with doc.transaction() as tx:
        assert tx.active and doc.in_transaction
        _cross(doc)
        doc.get(8).geometry.translate(5, 1)
        if close != "exit":
            (tx if close == "handle" else doc).commit()
            assert not tx.active and not doc.in_transaction
    expected.get(8).geometry.translate(5, 1)
    assert not tx.active and not doc.in_transaction
    assert not doc.layout_pending
    _check_cross(doc)
    assert doc.to_string() == expected.to_string()


@pytest.mark.parametrize("control", ["handle", "document"])
def test_flush_and_export_show_pending_geometry_without_losing_rollback(control):
    doc = _document()
    original = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    old = doc.get(6)
    tx = doc.begin()
    owner = doc if control == "document" else tx
    assert tx.active and doc.in_transaction
    _cross(doc)
    owner.flush()
    _check_cross(doc)
    doc.get(8).geometry.translate(2, 3)
    owner.flush()
    assert tx.active and doc.in_transaction and not doc.layout_pending
    preview = CDXMLDocument.from_string(doc.to_string())
    assert preview.to_svg(strict=True) == doc.to_svg(strict=True)
    _check_cross(preview)
    doc.get(8).geometry.translate(4, 5)
    owner.rollback()
    assert doc.get(6) is old and doc.get(16) is None
    assert not tx.active and not doc.in_transaction and not doc.layout_pending
    assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == original
    doc.commit()
    doc.rollback()
    assert doc.to_string() == original[0]


@pytest.mark.parametrize("failure", ["exit", "flush", "commit", "user", "rollback"])
def test_abort_retains_original_pending_order_across_earlier_reads(failure):
    doc = _document()
    doc.get(1).geometry.translate(3, 1)
    doc.get(8).geometry.translate(4, 2)
    doc.get(2).geometry.translate(5, -2)
    pending = tuple(doc._fields.layout.model.schedule._requests)
    before = doc.geometry_version
    old = doc.get(6)

    def edit(tx):
        doc.get(1).geometry.translate(-43, 19)
        assert doc.get(1).position == Point2D(20, 70)
        doc.rename_id(old, 16)
        if failure == "user":
            raise ValueError("cancel")
        if failure == "rollback":
            tx.rollback()
            return
        doc.get(9).geometry.rotate(23)
        if failure == "flush":
            tx.flush()
        if failure == "commit":
            doc.commit()

    if failure == "rollback":
        with doc.transaction() as tx:
            edit(tx)
    else:
        error, reason = (ValueError, "cancel") if failure == "user" else (MutationError, "origin")
        with pytest.raises(error, match=reason), doc.transaction() as tx:
            edit(tx)
    assert not tx.active and not doc.in_transaction
    assert doc.get(6) is old and doc.get(16) is None
    assert doc.geometry_version == before and doc.layout_pending
    assert tuple(doc._fields.layout.model.schedule._requests) == pending
    assert doc.get(8).geometry.head == Point2D(14, 17)
    assert doc.get(1).position == Point2D(63, 51)
    assert doc.get(2).position == Point2D(65, 88)
    assert not doc.layout_pending


def test_failed_flush_rolls_back_even_if_caught_by_a_manual_caller():
    doc = _document()
    original = doc.to_string()
    tx = doc.begin()
    _cross(doc)
    doc.flush()
    doc.get(9).geometry.rotate(23)
    with pytest.raises(MutationError, match="origin"):
        doc.flush()
    assert not tx.active and not doc.in_transaction
    assert doc.to_string() == original


def test_nested_transaction_is_rejected_without_ending_its_parent():
    doc = _document()
    with doc.transaction() as tx:
        doc.get(8).geometry.translate(4, 2)
        with pytest.raises(RuntimeError):
            doc.begin()
        with pytest.raises(RuntimeError), doc.transaction():
            pytest.fail("an inner transaction started")
        assert tx.active and doc.in_transaction
    assert doc.get(8).geometry.head == Point2D(14, 17)
    doc.get(8).geometry.translate(2, 3)
    doc.flush()
    assert not doc.layout_pending and doc.get(8).geometry.head == Point2D(16, 20)


def test_implicit_failure_requeues_independent_steps_on_both_sides_in_order():
    doc = _document()
    doc.get(8).geometry.translate(4, 2)
    doc.get(9).geometry.rotate(23)
    doc.get(8).geometry.rotate(90, origin=(0, 0))
    doc.get(1).geometry.translate(-40, 20)
    with pytest.raises(MutationError, match="origin"):
        doc.to_string()
    assert doc.layout_pending
    assert doc.get(8).geometry.head == Point2D(-17, 14)
    assert doc.layout_pending
    doc.rename_id(doc.get(6), 16)
    _check_cross(doc)
    assert not doc.layout_pending


def test_a_caught_read_error_prevents_partial_commit_of_an_earlier_flush():
    doc = _document()
    original = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    tx = doc.begin()
    _cross(doc)
    tx.flush()
    doc.get(9).geometry.rotate(23)
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    with pytest.raises(MutationError, match="transform origin"):
        tx.commit()
    assert not tx.active and not doc.in_transaction
    assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == original


def test_native_tag_normalization_preserves_both_identity_and_spelling_on_abort():
    from tests.unit.runtime.test_colored_molecular_area import MIXED

    doc = CDXMLDocument.from_string(MIXED)
    original = doc.to_string(), doc.geometry_version
    area = doc.get(8)
    with doc.transaction() as tx:
        assert doc.normalize_chemdraw_tags() == 1
        assert area.xml_tag == "ColoredMolecularArea"
        tx.flush()
        assert doc.get(8) is area
        tx.rollback()
    assert doc.get(8) is area and area.xml_tag == "coloredmoleculararea"
    assert (doc.to_string(), doc.geometry_version) == original


def test_a_closed_handle_cannot_control_the_next_unit_of_work():
    doc = _document()
    first = doc.begin()
    doc.get(8).geometry.translate(5, 2)
    doc.commit()
    with doc.begin() as current:
        doc.get(8).geometry.translate(4, 2)
        first.rollback()
        first.commit()
        with pytest.raises(RuntimeError):
            first.flush()
        assert current.active and doc.in_transaction
    assert doc.get(8).geometry.head == Point2D(19, 19)


def test_a_manual_transaction_outlives_its_local_handle_until_document_rollback():
    doc = _document()
    before = doc.to_string()
    doc.begin()
    doc.get(1).geometry.translate(3, 4)
    gc.collect()
    assert doc.in_transaction and doc.get(1).position == Point2D(63, 54)
    doc.rollback()
    assert not doc.in_transaction and doc.to_string() == before


@pytest.mark.parametrize("flush", [False, True])
def test_abandoned_manual_transactions_are_collectible_without_cleanup_errors(monkeypatch, flush):
    def abandon():
        doc = _document()
        transaction = doc.begin()
        if flush:
            _cross(doc)
            transaction.flush()
        doc.get(1).geometry.translate(2, 1)
        return ref(transaction)

    gc.collect()
    errors = []
    monkeypatch.setattr(sys, "unraisablehook", errors.append)
    handle = abandon()
    gc.collect()
    assert handle() is None
    assert not errors


def test_an_outer_projection_rejection_preserves_preexisting_request_order():
    from cdxml_om.layout.scene import savepoint

    doc = _document()
    session = doc._fields.layout
    doc.get(1).geometry.translate(3, 4)
    doc.get(8).geometry.translate(4, 2)
    doc.get(2).geometry.translate(5, 2)
    pending = tuple(session.model.schedule._requests)
    revision = doc.geometry_version
    with (
        pytest.raises(RuntimeError, match="outer abort"),
        savepoint() as undo,
        session.recording(undo),
    ):
        with doc.__cdxml_batch__():
            doc.get(1).geometry.translate(2, 1)
            assert doc.get(1).position == Point2D(65, 55)
        assert doc.layout_pending
        raise RuntimeError("outer abort")
    assert tuple(session.model.schedule.take(None).requests) == pending
    assert doc.geometry_version == revision
    assert doc.get(1).position == Point2D(63, 54)
    assert doc.get(2).position == Point2D(65, 92)
    assert doc.get(8).geometry.head == Point2D(14, 17)


@pytest.mark.parametrize("mode", ["begin", "context"])
def test_finish_raw_access_and_reindex_before_transaction(mode):
    doc = _document()
    raw = doc.get(1).raw_element
    raw.set("p", "42 61")
    with pytest.raises(RuntimeError, match="reindex"):
        if mode == "begin":
            doc.begin()
        else:
            with doc.transaction():
                pytest.fail("entered a transaction with writable XML")
    assert not doc.in_transaction
    doc.reindex()
    with doc.transaction() as tx:
        doc.get(1).geometry.translate(5, 3)
        tx.flush()
        with pytest.raises(MutationError, match="writable XML"):
            _ = doc.get(1).raw_element
        tx.rollback()
    assert doc.get(1).position == Point2D(42, 61)
