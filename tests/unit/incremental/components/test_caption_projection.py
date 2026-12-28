"""One text frame and one controls pass for stable glyphs in a draft."""

from collections import Counter
from dataclasses import replace
from functools import wraps

import pytest
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om.canvas import Canvas, Group, Span, Text
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.text import metrics
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


def _source(kind):
    if kind == "manual":
        board = Canvas.from_string(
            '<CDXML CaptionFont="2"><fonttable><font id="2" name="Arial"/></fonttable>'
            '<page id="1" Width="420" Height="270"><group id="2"><group id="3">'
            '<t id="4" p="54.13 82.34" BoundingBox="42.52 73.11 102.12 94.89"'
            ' Justification="Center"><s font="2" size="12">abc</s>'
            '<s font="2" size="13">def</s></t></group></group></page></CDXML>',
            unit="pt",
        )
    else:
        board = Canvas(unit="pt")
        outer = board.add_page(width=420, height=270).group(at=(31, 23))
        inner = outer.group(at=(39, 50))
        label = inner.text("abc", at=(24, 51), size=12)
        if kind == "opened":
            outer.rotate(23)
            inner.scale(1.125)
            label.rotate(-19)
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    outer, inner = board.find(Group)
    (label,) = board.find(Text)
    return board, outer, inner, label


def _watch(hooks):
    counts = Counter()
    for target, name in ((metrics, "measure_frame"), (Solver, "_publish"), (Scene, "publish")):
        method = getattr(target, name)

        @wraps(method)
        def observe(*args, action=name, original=method, **kwargs):
            key = (args[1], args[2]) if action == "publish" else action
            counts[key] += 1
            return original(*args, **kwargs)

        hooks.setattr(target, name, observe)
    return counts


def _change(label):
    style = label.lettering
    spans = tuple(replace(span, text=f"changed{i}") for i, span in enumerate(style.spans))
    label.lettering = replace(style, spans=spans, bold=True)


def _roundtrip(board):
    expected = ink(board.to_svg())
    assert expected == ink(board.rebuild().to_svg())
    assert expected == ink(Canvas.from_string(board.to_cdxml(), unit="pt").to_svg())


@pytest.mark.parametrize("kind", ["warm", "opened", "manual"])
@pytest.mark.parametrize("motion", ["none", "shift", "resize", "parent", "nested"])
def test_retained_content_and_font_change_have_one_final_frame(kind, motion, monkeypatch):
    board, outer, inner, label = _source(kind)
    with board.begin() as tx:
        if motion != "none":
            label.translate(4, 3)
        if motion in ("parent", "nested"):
            outer.rotate(17)
        if motion == "nested":
            inner.rotate(24)
            outer.scale(1.25)
        if motion in ("resize", "nested"):
            label.size = 14
        _change(label)
        with monkeypatch.context() as hooks:
            counts = _watch(hooks)
            held = tx.flush()
            assert held is tx.flush()
            assert counts["_publish"] == counts["measure_frame"] == 1
            fields = {key: n for key, n in counts.items() if isinstance(key, tuple)}
            assert max(fields.values()) == 1
            assert sum(key is BOX for _, key in fields) == 1
    native = held.to_document().get(board.object_id(label))
    assert [row.content for row in native.runs] == [
        f"changed{i}" for i in range(2 if kind == "manual" else 1)
    ]
    assert all(row.face == 1 for row in native.runs)
    _roundtrip(board)


@pytest.mark.parametrize("kind", ["warm", "opened", "manual"])
def test_retained_caption_substitution_respects_savepoint_and_frozen_preview(kind):
    board, _, inner, label = _source(kind)
    with board.begin() as tx:
        inner.translate(4, 3)
        preview = tx.flush()
        xml = preview.to_cdxml()
        with board.begin_nested() as child:
            _change(label)
            label.size = 19
            inner.rotate(15)
            changed = child.flush()
            changed_xml = changed.to_cdxml()
            child.rollback()
        assert tx.flush().to_cdxml() == xml == preview.to_cdxml()
        assert "changed0" in changed_xml
        assert "changed0" not in xml
        _change(label)
        inner.rotate(-21)
    assert changed_xml == changed.to_cdxml()
    assert xml == preview.to_cdxml()
    _roundtrip(board)


@pytest.mark.parametrize("kind", ["warm", "opened"])
def test_run_partition_change_preserves_greek_font_and_typography(kind):
    board, outer, _, label = _source(kind)
    with board.begin() as tx:
        _change(label)
        initial = tx.flush()
        saved = initial.to_cdxml()
        label.set_text("alpha", Span("α", italic=True), "tail")
        outer.rotate(34)
        label.size = 14
        final = tx.flush()
    assert saved == initial.to_cdxml()
    native = final.to_document().get(board.object_id(label))
    assert [row.content for row in native.runs] == ["alpha", "a", "tail"]
    assert native.runs[1].font_resource.name == "Symbol"
    _roundtrip(board)
