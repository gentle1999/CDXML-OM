"""One absolute baseline and its final run sizes per observed caption gesture."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from functools import wraps

import pytest
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om.canvas import Canvas, Group, Span, Text
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


def _warm(source):
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=490, height=320).group(at=(80, 72))
    label = group.text("abc", at=(24, 51), size=10)
    if source == "turned":
        group.rotate(23)
        group.scale(1.125)
        label.rotate(-19)
    if source != "warm":
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
        (group,) = canvas.find(Group)
        (label,) = canvas.find(Text)
    canvas.layout()
    return canvas, group, label


def _read(canvas, tx, mode):
    if mode == "flush":
        snapshot = tx.flush()
        assert snapshot is tx.flush()
    elif mode == "svg":
        canvas.to_svg()
    elif mode == "xml":
        canvas.to_cdxml()
    elif mode == "rollback":
        with canvas.begin_nested() as sub:
            (label,) = canvas.find(Text)
            label.translate(-5, 2)
            label.value = "aborted"
            sub.flush()
            sub.rollback()


@pytest.mark.parametrize("source", ["warm", "opened", "turned"])
@pytest.mark.parametrize("read", ["flush", "svg", "xml", "rollback"])
def test_text_rotation_size_and_position_do_not_depend_on_previews(source, read):
    def execute(mode):
        canvas, group, label = _warm(source)
        with canvas.begin() as tx:
            label.translate(4, 3)
            _read(canvas, tx, mode)
            label.size = 15
            _read(canvas, tx, mode)
            label.translate(8, -2)
            group.translate(5, 6)
            _read(canvas, tx, mode)
            label.size = 14
            _read(canvas, tx, mode)
            group.rotate(15)
        assert ink(canvas.to_svg()) == ink(canvas.rebuild().to_svg())
        return canvas.to_cdxml(), canvas.to_svg()

    assert execute(read) == execute(None)


def test_an_amended_font_size_uses_the_final_baseline_before_fitting_the_box():
    def execute(observe):
        canvas, group, label = _warm("turned")
        original = label.size
        with canvas.begin() as tx:
            label.translate(4, 3)
            label.size = 14
            label.size = 15
            label.translate(4, 3)
            if observe:
                draft = tx.flush()
                before = draft.to_cdxml()
            group.translate(-5, -6)
            if observe:
                canvas.to_svg()
            label.size = original
            label.translate(8, -2)
            group.translate(5, 6)
        if observe:
            assert draft.to_cdxml() == before
        return canvas.to_cdxml(), canvas.to_svg()

    assert execute(True) == execute(False)


@pytest.mark.parametrize("carried", [False, True])
def test_ordinary_text_and_font_size_share_one_native_publication(monkeypatch, carried):
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=490, height=320).group(at=(37, 23))
    parent = group.group(at=(53, 44)).group(at=(10, 10))
    label = parent.text("abc", at=(24, 51), size=12)
    group.rotate(23)
    canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    (label,) = canvas.find(Text)
    outer, middle, inner = canvas.find(Group)
    canvas.layout()
    calls = Counter()

    def count(cls, method, key):
        original = getattr(cls, method)

        @wraps(original)
        def record(*args, **kwargs):
            calls[key(*args)] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(cls, method, record)

    count(Solver, "_publish", lambda *_: "publish")
    count(Scene, "publish", lambda _, item, slot, *args: (item, slot))
    with canvas.begin() as tx:
        if carried:
            outer.translate(5, -2)
            middle.rotate(11)
            inner.rotate(15)
        label.translate(4, 3)
        label.size = 14
        first = tx.flush()
        assert first is tx.flush()
    assert calls["publish"] == 1
    assert set(calls.values()) == {1}


def _mixed():
    canvas = Canvas.from_string(
        '<CDXML CaptionFont="2"><fonttable><font id="2" name="Arial"/></fonttable>'
        '<page id="1" Width="500" Height="300"><group id="2">'
        '<t id="3" p="54.13 82.34" BoundingBox="42.52 73.11 102.12 94.89" '
        'Justification="Center"><s font="2" size="12">a</s>'
        '<s font="2" size="13">bcd</s></t></group></page></CDXML>',
        unit="pt",
    )
    return canvas, canvas.get(3)


@pytest.mark.parametrize("read", [None, "flush", "svg", "xml", "rollback"])
def test_replacing_spans_after_restoring_mixed_sizes_recomputes_every_run(read):
    canvas, label = _mixed()
    first = label.lettering
    with canvas.begin() as tx:
        label.size = 14
        _read(canvas, tx, read)
        label.lettering = first
        _read(canvas, tx, read)
        label.lettering = replace(first, spans=(Span("preview"), Span("testing", italic=True)))
    assert label.sizes == pytest.approx((12, 12))
    assert [run.size for run in canvas.to_document().get(3).runs] == [12, 12]
    assert ink(canvas.to_svg()) == ink(canvas.rebuild().to_svg())
    assert ink(canvas.to_svg()) == ink(Canvas.from_string(canvas.to_cdxml()).to_svg())
