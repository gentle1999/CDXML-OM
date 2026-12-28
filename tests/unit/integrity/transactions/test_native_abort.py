"""Interrupt a native rollback with flushed edits and pre-existing pending work."""

from __future__ import annotations

from tests.unit.integrity.transactions.interruption import each_interruption, interrupt

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.layout.scene import savepoint


def interrupt_abort(stop=None):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="3 4"/><n id="2" p="10 10"/>'
        '<b id="3" B="1" E="2"/></fragment></page></CDXML>'
    )
    atom = doc.get(1)
    other = doc.get(2)
    atom.geometry.translate(2, 1)
    assert doc.layout_pending
    baseline = doc.geometry_version
    tx = doc.begin()
    atom.geometry.translate(4, 2)
    tx.flush()
    doc.rename_id(other, 8)
    atom.geometry.translate(5, 1)
    tx.flush()
    assert atom.position == Point2D(14, 8)
    visits = interrupt(tx.rollback, savepoint.__module__, stop)
    assert not doc.in_transaction and not tx.active
    assert doc.geometry_version == baseline and doc.layout_pending
    assert doc.get(2) is other and doc.get(8) is None
    assert doc.get(3).end is other
    assert atom.position == Point2D(5, 5)
    with doc.transaction():
        atom.geometry.translate(1, 0)
        doc.rename_id(other, 8)
    assert atom.position == Point2D(6, 5)
    assert doc.get(8) is other and doc.get(3).end is other
    assert not doc.validate().errors
    return visits


def test_cancellation_of_each_savepoint_abort_line_restores_native_editor():
    each_interruption(interrupt_abort)
