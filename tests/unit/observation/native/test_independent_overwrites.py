"""Independent anchor replacements retain observable spelling, order and undo."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.layout.engine import Solver


def parts(kind="plain"):
    def segment(start, x):
        spatial = ' xyz="14 43 6"' if kind == "spatial" else ""
        label = '<t p="4 43"><s>O</s></t>' if kind == "label" else ""
        frame = ' BoundingBox="0 0 120 90"' if kind == "frame" else ""
        return (
            f'<fragment{frame}><n id="{start}" p="{x}.000, 40"{spatial}>{label}</n>'
            f'<n id="{start + 1}" p="{x + 20} 40"/>'
            f'<b id="{start + 2}" B="{start}" E="{start + 1}"/></fragment>'
        )

    body = segment(1, 10) + segment(4, 60)
    if kind == "shared":
        body = body.replace("</fragment><fragment>", "")
    crop = ' BoundingBox="0 0 125 90"' if kind == "crop" else ""
    return CDXMLDocument.from_string(f"<CDXML{crop}><page><group>{body}</group></page></CDXML>")


def assign(doc, count, mode="position", *, stepped=False):
    for i in range(count):
        for key, x, y in [(1, 5, 10), (4, 55, 30)]:
            node = doc.get(key)
            point = (x, y + i / 4)
            if mode == "endpoint":
                doc.get(key + 2).geometry.tail = point
            elif mode == "absolute":
                node.geometry.absolute_position = point
            elif mode == "field" or (mode == "mixed" and i % 2):
                node.position = point
            else:
                node.geometry.position = point
            if stepped:
                doc.flush()


def result(doc):
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    assert not doc.validate().errors
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == svg
    return xml, svg


def test_continuing_an_independent_run_reuses_the_two_authored_inputs(monkeypatch):
    doc = parts()
    assign(doc, 2)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (GeometrySession, "read_input"), (Solver, "_publish"))
        assign(doc, 128)
        assert not calls
    assert doc.get(1).position == Point2D(5, 41.75)
    assert doc.get(4).position == Point2D(55, 61.75)


@pytest.mark.parametrize("mode", ["position", "field", "absolute", "mixed", "endpoint"])
@pytest.mark.parametrize("transaction", [False, True])
def test_interleaved_unobserved_anchors_retain_only_one_writer_each(mode, transaction, monkeypatch):
    doc, expected = parts(), parts()
    assign(expected, 15, mode, stepped=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        with doc.transaction() if transaction else nullcontext():
            assign(doc, 15, mode)
            assert not calls
            assert len(doc._fields.layout.model.schedule._requests) == 2
            assert doc.get(1).position == Point2D(5, 13.5)
            assert calls[Solver] == 1 and doc.layout_pending
        assert doc.get(4).position == Point2D(55, 33.5)
        assert calls[Solver] == 2 and not doc.layout_pending
    assert result(doc) == result(expected)


@pytest.mark.parametrize("kind", ["shared", "frame", "crop", "label", "spatial"])
def test_each_closed_anchor_run_uses_one_placement_with_manual_frames(kind, monkeypatch):
    doc, expected = parts(kind), parts(kind)
    assign(expected, 3, stepped=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        assign(doc, 3)
        doc.flush()
        assert calls[Solver] == 2
    assert result(doc) == result(expected)


@pytest.mark.parametrize("flush", [False, True])
def test_a_pending_writer_before_a_transaction_survives_discarded_overwrites(flush):
    doc, expected = parts(), parts()
    for drawing in (doc, expected):
        drawing.get(1).geometry.position = (22, 11)
    before = doc.geometry_version
    with doc.transaction() as tx:
        assign(doc, 6, "mixed")
        if flush:
            tx.flush()
        tx.rollback()
    assert doc.geometry_version == before and doc.layout_pending
    assert result(doc) == result(expected)


def test_rejecting_a_nonadjacent_overwrite_never_reuses_a_different_revision(monkeypatch):
    doc = parts()
    first, second = doc.get(1), doc.get(4)
    first.geometry.position = (8, 20)
    second.geometry.position = (60, 10)
    first.geometry.position = (15, 21)
    latest = doc.geometry_version

    def reject(*args, **kwargs):
        raise RuntimeError("reject projection")

    with monkeypatch.context() as hooks:
        hooks.setattr(Solver, "_publish", reject)
        with pytest.raises(MutationError, match="rolled back"):
            _ = first.position
    assert doc.geometry_version > latest and doc.layout_pending
    assert first.position == Point2D(10, 40)
    assert second.position == Point2D(60, 10)
    expected = parts()
    expected.get(4).geometry.position = (60, 10)
    assert result(doc) == result(expected)
