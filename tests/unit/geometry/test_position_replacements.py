"""Absolute geometry edits share a publication when one anchor owns the full change."""

from contextlib import nullcontext
from math import copysign

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_text_write_order import document

from cdxml_om import CDXMLDocument, CodecError, MutationError, Point2D
from cdxml_om.geometry.page import PagePlan
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.logical import LogicalGeometry


def _document(kind):
    if kind == "text":
        contents = '<t id="1" p="30.000, 20"><s>label</s></t>'
    else:
        spatial = ' xyz="31.1234567891 17 6.5"' if kind == "spatial" else ""
        bond = '<n id="2" p="20 50"/><b id="3" B="1" E="2"/>' if kind == "bonded" else ""
        contents = f'<fragment><n id="1" p="30.000, 20"{spatial}/>{bond}</fragment>'
        if kind == "group":
            contents = f"<group>{contents}</group>"
    return CDXMLDocument.from_string(f"<CDXML><page>{contents}</page></CDXML>")


def _set(doc, mode, i):
    obj = doc.get(1)
    position = (35 + i, 20)
    if mode == "endpoint":
        doc.get(3).geometry.tail = position
    elif mode == "space":
        obj.geometry.set_position_in(obj.geometry.page_space, position)
    elif mode == "absolute":
        obj.geometry.absolute_position = position
    elif mode == "mixed" and i % 2:
        obj.position = position
    else:
        obj.geometry.position = position


@pytest.mark.parametrize("kind", ["atom", "group", "text", "bonded"])
@pytest.mark.parametrize("mode", ["position", "absolute", "space", "mixed"])
@pytest.mark.parametrize("transaction", [True, False])
def test_repeated_anchor_writes_have_one_lazy_publication(monkeypatch, kind, mode, transaction):
    doc = _document(kind)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks, (LogicalGeometry, "apply"), (Solver, "_publish"), (PagePlan, "_compute")
        )
        with doc.transaction() if transaction else nullcontext():
            for i in range(100):
                _set(doc, mode, i)
            assert not calls
            doc.clear_geometry_cache()
        doc.flush()
        assert doc.get(1).position == Point2D(134, 20)
        assert calls[LogicalGeometry] == calls[Solver] == 1
    expected = _document(kind)
    _set(expected, mode, 99)
    assert doc.to_string() == expected.to_string()
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)


@pytest.mark.parametrize("mode", ["position", "absolute", "mixed", "endpoint"])
def test_reading_a_replacement_ends_the_run(monkeypatch, mode):
    doc = _document("bonded")
    doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"), (Solver, "_publish"))
        for i in range(12):
            _set(doc, mode, i)
            if i == 5:
                assert doc.get(1).geometry.position == Point2D(40, 20)
        assert doc.get(1).position == Point2D(46, 20)
        assert calls[LogicalGeometry] == calls[Solver] == 2


def test_exact_drags_of_a_bonded_anchor_share_one_publication(monkeypatch):
    doc = _document("bonded")
    atom = doc.get(1)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"), (Solver, "_publish"))
        for _ in range(100):
            atom.geometry.translate(1, 0)
        assert not calls
        assert doc.get(3).geometry.tail == Point2D(130, 20)
        assert calls[LogicalGeometry] == calls[Solver] == 1
    expected = _document("bonded")
    expected.get(1).geometry.translate(100, 0)
    assert doc.to_string() == expected.to_string()
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)


@pytest.mark.parametrize("flush", [True, False])
def test_an_earlier_move_survives_rollback_of_a_mixed_replacement_run(flush):
    doc, expected = _document("atom"), _document("atom")
    for drawing in doc, expected:
        drawing.get(1).geometry.position = (4, 12)
    revision = doc.geometry_version
    tx = doc.begin()
    doc.get(1).position = (10, 13)
    doc.get(1).geometry.position = (11, 14)
    if flush:
        tx.flush()
        assert doc.get(1).position == Point2D(11, 14)
    tx.rollback()
    assert doc.layout_pending and doc.geometry_version == revision
    assert doc.get(1).position == Point2D(4, 12)
    assert doc.to_string() == expected.to_string()


@pytest.mark.parametrize("kind", ["atom", "text", "bonded"])
@pytest.mark.parametrize("write_first", [False, True])
def test_typed_and_geometric_writes_preserve_the_explicit_spelling_and_undo(
    monkeypatch, kind, write_first
):
    def write(doc, flush):
        obj = doc.get(1)
        for i in range(11):
            target = obj if bool(i % 2) != write_first else obj.geometry
            target.position = (i + 41 / 7, 20)
            if flush:
                doc.flush()

    expected, doc = _document(kind), _document(kind)
    write(expected, True)
    initial = doc.to_string(), doc.geometry_version
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"), (Solver, "_publish"))
        transaction = doc.begin()
        write(doc, False)
        transaction.rollback()
        assert not calls
        assert (doc.to_string(), doc.geometry_version) == initial
        transaction = doc.begin()
        write(doc, False)
        assert doc.to_string() == expected.to_string()
        assert calls[LogicalGeometry] == calls[Solver] == 1
        transaction.rollback()
        assert (doc.to_string(), doc.geometry_version) == initial


@pytest.mark.parametrize("kind", ["atom", "text", "spatial"])
def test_quantization_and_signed_zero_match_individual_publications(kind):
    def write(flush):
        doc = _document(kind)
        obj = doc.get(1)
        for point in ((30.33333333333, 20), (0.0, 20), (-0.0, 20)):
            obj.geometry.position = point
            if flush:
                doc.flush()
        doc.clear_geometry_cache()
        return doc.to_string(), copysign(1.0, obj.position.x), getattr(obj, "xyz", None)

    assert write(False) == write(True)


@pytest.mark.parametrize("context", ["frame", "crop", "tag", "group", "replacement"])
def test_handled_text_with_followers_preserves_intermediate_layout(monkeypatch, context):
    def write(flush):
        doc = document(context)
        for value in (151.3456789, 12.1234567891):
            doc.get(1).geometry.position = (value, 20)
            if flush:
                doc.flush()
        return doc.to_string(), doc.to_svg(strict=True)

    expected = write(True)
    calls = track(monkeypatch, (Solver, "_publish"))
    assert write(False) == expected
    assert calls[Solver] == 2


def test_a_later_handle_write_cannot_hide_an_invalid_local_projection():
    doc = _document("bonded")
    doc.pages[0].geometry.scale(1e-200, origin=(0, 0))
    initial = doc.to_string()
    doc.get(1).geometry.position = (1e150, 20)
    doc.get(1).geometry.position = (10, 20)
    with pytest.raises(MutationError, match="finite"):
        doc.flush()
    assert doc.to_string() == initial


@pytest.mark.parametrize("initial", ['p="30.000, 20"', ""])
def test_text_anchor_changes_ignore_unneeded_styles_but_scaling_still_rejects_them(initial):
    def edit(flush):
        doc = CDXMLDocument.from_string(
            f'<CDXML><page><t id="1" {initial}><s size="bad">label</s></t></page></CDXML>'
        )
        item = doc.get(1)
        item.geometry.position = (12, 24)
        if flush:
            doc.flush()
        item.position = (21, 37)
        assert item.geometry.position == Point2D(21, 37)
        saved = doc.to_string()
        assert 'size="bad"' in saved
        with pytest.raises(CodecError):
            _ = item.runs[0].size
        item.geometry.scale(2, origin=(0, 0))
        with pytest.raises(MutationError):
            doc.flush()
        assert doc.to_string() == saved
        return saved

    assert edit(False) == edit(True)


def test_a_box_only_text_keeps_its_placement_and_requires_the_font_size():
    def edit(size, flush):
        doc = CDXMLDocument.from_string(
            '<CDXML><page><t id="1" BoundingBox="10 12 40 24">'
            f'<s size="{size}">label</s></t></page></CDXML>'
        )
        item = doc.get(1)
        for position in ((61, 24), (24, 17)):
            item.geometry.position = position
            if flush:
                doc.flush()
        doc.flush()
        assert item.position is None and item.bounding_box is not None
        return doc.to_string(), doc.to_svg(strict=True)

    assert edit(12, True) == edit(12, False)
    with pytest.raises(MutationError):
        edit("bad", False)
