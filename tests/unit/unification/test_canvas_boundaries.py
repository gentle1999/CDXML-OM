"""Public effects of layout boundaries, controlled faults and positive comparisons."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Text
from cdxml_om.canvas.adapters.context import Projection
from cdxml_om.canvas.adapters.session import Session
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.logical import LogicalGeometry


def _drawing():
    board = Canvas(unit="pt")
    for i in range(2):
        board.add_page(width=300, height=200).text(f"A{i}", at=(10, 20))
    return Canvas.from_string(board.to_cdxml(), unit="pt")


def _state(result):
    doc = result.to_document()
    assert not doc.validate().errors
    return [(page.texts[0].position.x, len(page.graphics)) for page in doc.pages]


@pytest.mark.parametrize("timing", ["before", "after"])
def test_interrupted_batch_is_retryable_exactly_once(monkeypatch, timing):
    # Interrupt just before the native batch exits, or at its first following line.
    # Whether the requested edit rolls back or stays published, retry must be idempotent.
    board = _drawing()
    old = board.layout()
    a, b = board.find(Text)
    a.translate(5, 0)
    b.translate(9, 0)
    board.pages[0].line((35, 20), (90, 20))
    batch = CDXMLDocument.__cdxml_batch__

    @contextmanager
    def cancellation(doc):
        with batch(doc):
            yield
            if timing == "before":
                raise KeyboardInterrupt(timing)
        raise KeyboardInterrupt(timing)

    with monkeypatch.context() as temp:
        temp.setattr(CDXMLDocument, "__cdxml_batch__", cancellation)
        with pytest.raises(KeyboardInterrupt, match=timing):
            board.layout()

    assert _state(old) == [(10, 0), (10, 0)]
    expected = [(15, 1), (19, 0)]
    assert _state(board.rebuild()) == expected
    assert _state(board.layout()) == expected
    assert _state(board.layout()) == expected


@pytest.mark.parametrize("retain", [False, True], ids=["released", "retained"])
def test_completed_commit_cannot_serve_a_detached_revision(monkeypatch, retain):
    board = _drawing()
    original = board.layout()
    if not retain:
        del original
    item = board.find(Text)[0]
    item.translate(5, 0)
    commit = Session._commit

    def cancellation(*args, **kwargs):
        commit(*args, **kwargs)
        raise KeyboardInterrupt("after accepting the journal")

    with monkeypatch.context() as temp:
        temp.setattr(Session, "_commit", cancellation)
        with pytest.raises(KeyboardInterrupt, match="journal"):
            board.layout()

    if retain:
        assert _state(original) == [(10, 0), (10, 0)]
    assert item.page_position == pytest.approx((15, 20))
    assert _state(board.layout()) == [(15, 0), (10, 0)]
    assert _state(board.layout()) == _state(board.rebuild())


def test_public_id_lookups_do_not_publish_a_rolled_back_binding(monkeypatch):
    board = _drawing()
    old = board.layout()
    line = board.pages[0].line((35, 20), (90, 20))
    seen = []

    def cancel(projection, *, watch):
        # Intentionally re-enter via public methods at the same boundary guarded
        # against recursive layout. Either a clear rejection or a committed view is safe.
        try:
            key = board.object_id(line)
            if key is not None and board.get(key) is line:
                seen.append(key)
        except RuntimeError:
            pass
        raise RuntimeError("controlled failure")

    with monkeypatch.context() as temp:
        temp.setattr(Projection, "publish", cancel)
        with pytest.raises(RuntimeError, match="controlled failure"):
            board.layout()
    assert _state(old) == [(10, 0), (10, 0)]
    assert board.object_id(line) is None
    assert not seen


def test_unrelated_invalid_sheet_can_be_repaired_after_a_page_preview():
    board = _drawing()
    before = board.layout()
    a, b = board.find(Text)
    a.translate(5, 0)
    b.translate(9, 0)
    inner = board.pages[1].molecule().condensed("R", at=(72, 95))
    with pytest.raises(ValueError, match="inner graph"):
        board.layout()
    assert _state(before) == [(10, 0), (10, 0)]
    assert board.to_svg(page=1) != before.to_svg(page=1)
    assert board.last_layout.pages == (1,)
    assert _state(before) == [(10, 0), (10, 0)]
    inner.atom("C", at=(0, 0))
    result = board.layout()
    assert board.last_layout.pages == (2,)
    assert _state(result) == [(15, 0), (19, 0)]
    assert _state(board.rebuild()) == _state(result)


@pytest.mark.parametrize("retain", [False, True], ids=["released", "retained"])
def test_repeated_drag_is_one_native_operation_even_when_the_previous_drawing_survives(
    monkeypatch, retain
):
    c = Canvas(unit="pt")
    page = c.add_page(width=300, height=200)
    arrow = page.arrow((10, 20), (40, 20))
    for i in range(128):
        page.line((120, 5 + i), (170, 5 + i))
    first = c.layout()
    before = first.to_svg()
    if not retain:
        del first
    calls = Counter()
    original = LogicalGeometry.apply
    project = Solver.project

    def record(model, operation, *args, **kwargs):
        calls[type(operation).__name__] += 1
        return original(model, operation, *args, **kwargs)

    def submit(solver, target, parameters, *args, **kwargs):
        keys = tuple(change.name for change in target) + tuple(p.property_id for p in parameters)
        calls[keys] += 1
        return project(solver, target, parameters, *args, **kwargs)

    with monkeypatch.context() as temp:
        temp.setattr(LogicalGeometry, "apply", record)
        temp.setattr(Solver, "project", submit)
        for j in range(100):
            arrow.end = (50 + j, 40)
        result = c.layout()
        assert c.last_layout.controls == 1
        assert result.to_svg() != before
    if retain:
        assert first.to_svg() == before
    assert calls == {("head_3d",): 1}
    assert arrow.end == pytest.approx((149, 40))


def _image(result):
    return svg_without_cdxml_ids(result.to_svg(frame="page", strict=True))


@pytest.mark.parametrize("number,level_id,caption_id", [(27, 48252, 49566), (31, 49930, 51010)])
def test_edit_attached_caption_on_a_literature_page_is_independent_of_preview(
    number, level_id, caption_id
):
    path = FIXTURES / f"literature/feng-2026/FigS{number}.cdxml"

    def edited(preview):
        board = Canvas.from_file(path, unit="pt")
        level = board.get(level_id)
        caption = board.get(caption_id)
        x, y = caption.page_position
        level.attach(caption)
        if preview:
            board.to_svg()
        level.translate(9, 3)
        caption.value = "18.9"
        assert caption.page_position == pytest.approx((x + 9, y + 3))
        fresh = board.rebuild()
        result = board.layout()
        assert _image(result) == _image(fresh)
        return _image(result)

    assert edited(True) == edited(False)
