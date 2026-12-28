"""Measure actual solves and page work with and without unrelated drawing content."""

from __future__ import annotations

from collections import Counter

import pytest

from cdxml_om.canvas import Canvas, EquilibriumArrow, Level, Rectangle, Stroke, Text, sub
from cdxml_om.core.editing.sources import _BranchIndex
from cdxml_om.geometry.page.resolve import PagePlan
from cdxml_om.layout.engine.solver import Solver


def scene(extra, source):
    board = Canvas(unit="pt")
    page = board.add_page(width=400, height=300)
    page.rectangle(at=(10, 10), size=(110, 21), radius=3)
    page.arrow((20, 70), (90, 70), sweep=40)
    page.equilibrium_arrow(at=(140, 70), length=38)
    page.text("H", sub("2"), "O", at=(80, 155))
    page.energy_profile(width=32).level(at=(90, 209))
    for i in range(extra):
        page.line((100 + i % 15, 100 + i // 15), (130 + i % 15, 100 + i // 15))
    other = board.add_page(width=240, height=120)
    for i in range(15):
        other.arrow((10, 2 + i * 6), (110, 2 + i * 6))
    if source == "reopen":
        return Canvas.from_string(board.to_cdxml(), unit="pt")
    if source == "branch":
        return Canvas.from_document(board.to_document(), unit="pt")
    return board


def instrument(hooks):
    work = Counter()
    for cls, method in ((PagePlan, "_compute"), (Solver, "_publish"), (_BranchIndex, "inspect")):
        original = getattr(cls, method)

        def call(*args, fn=original, key=method, **kwargs):
            work[type(args[1]).__name__ if key == "_compute" else key] += 1
            return fn(*args, **kwargs)

        hooks.setattr(cls, method, call)
    return work


@pytest.mark.parametrize("source", ["new", "reopen", "branch"])
@pytest.mark.parametrize("extra", [0, 128])
def test_one_component_target_has_one_solve_and_a_bounded_measurement_set(
    source, extra, monkeypatch
):
    board = scene(extra, source)
    page = board.pages[0]
    box, arrow = board.find(Rectangle)[0], board.find(Stroke)[0]
    (pair,) = board.find(EquilibriumArrow)
    (level,) = board.find(Level)
    (caption,) = board.find(Text)
    image = board.to_svg(page=1)
    other = board.to_svg(page=2)

    with monkeypatch.context() as hooks:
        work = instrument(hooks)

        def verify(*, inputs=1, publications=1, append=False, **measured):
            nonlocal image
            assert not work
            assert board.to_svg(page=2) == other
            assert not work
            board.layout()
            assert board.last_layout.controls == inputs
            if append:
                assert work.pop("inspect", 0) <= 2
            assert work == Counter(_publish=publications)
            work.clear()
            new = board.to_svg(page=1)
            assert new != image
            image = new
            assert work == Counter(measured)
            work.clear()
            assert board.to_svg(page=2) == other
            assert board.to_svg(page=1) == image
            assert not work

        box.size = (116, 35)
        verify(Graphic=1)
        box.scale(1.25)
        verify(Graphic=1)
        arrow.sweep = 90
        arrow.end = (150, 122)
        verify(inputs=2, Arrow=1)
        arrow.scale(0.85)
        verify(Arrow=1)
        level.width = 55
        verify(Node=3, Bond=2)
        level.scale(1.5)
        verify(Node=3, Bond=2)
        pair.length = 69
        verify(Arrow=1)
        pair.scale(1.3)
        verify(Arrow=1)
        for size in range(11, 111):
            caption.size = size
        verify(Text=1)
        for color in ("#163b52", "#628af1", "#163b52"):
            box.color = color
            verify(publications=0)
        for i in range(4):
            page.line((69, 35), (95, 59 + i))
            verify(append=True, Graphic=1)
        box.radius = 4.51
        box.dashed = True
        box.filled = True
        verify(inputs=3, Graphic=1)

    restored = Canvas.from_string(board.to_cdxml(), unit="pt")
    assert restored.to_svg(page=1) == image
    assert restored.to_svg(page=2) == other
    assert [r.size for r in restored.to_document().pages[0].texts[0].runs] == [110] * 3


@pytest.mark.parametrize("extra", [0, 128])
@pytest.mark.parametrize("reopen", [False, True])
def test_first_zoom_marker_does_not_rescan_the_profile(extra, reopen, monkeypatch):
    board = Canvas(unit="pt")
    profile = board.add_page(width=600, height=400).energy_profile(at=(10, 10), width=32)
    level = profile.level(at=(16, 160))
    level.text("note", at=(0, -11))
    for i in range(extra):
        profile.level(at=(70 + i // 24 * 50, 20 + i % 24 * 15))
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        level = board.find(Level)[0]
    previous = board.to_svg()
    with monkeypatch.context() as hooks:
        work = instrument(hooks)
        level.scale(1.5)
        image = board.to_svg()
        assert image != previous
        assert work == Counter(_publish=1, Node=3, Bond=2, Text=1)
    restored = Canvas.from_string(board.to_cdxml(), unit="pt")
    assert image == restored.to_svg()
    (caption,) = restored.find(Text)
    assert caption.parent is restored.find(Level)[0]
    assert caption.page_position == pytest.approx((26, 153.5))


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("sheets", [1, 32, 128])
def test_local_submission_does_not_probe_other_pages_or_copy_indexes(opened, sheets, monkeypatch):
    board = Canvas(unit="pt")
    for _ in range(sheets):
        board.add_page(width=120, height=80).text("A", at=(4, 18))
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    pages = board.pages
    target = pages[-1]
    frames = board._session._frames
    journal = target.units.__cdxml_changes__
    target.children[0].translate(1, 2)
    read = journal.pending
    seen = []

    def probe(sheet):
        seen.append(sheet)
        return read(sheet)

    with monkeypatch.context() as hooks:
        hooks.setattr(journal, "pending", probe)
        result = board.layout()
        assert board.last_layout.pages == (sheets,)
        assert board.last_layout.controls == 1
        assert seen == [target]
        assert board.pages is pages
        assert result._frames is frames
        seen.clear()
        assert board.layout() is result
        assert not seen
    assert result.to_document().pages[-1].texts[0].position.x == 5
