"""A private preview can be read forever but cannot supply inputs to a later edit."""

from __future__ import annotations

import pytest

from cdxml_om.canvas import Canvas, Group, Stroke, Text


def drawing(source):
    board = Canvas(unit="pt")
    group = board.add_page(width=240, height=140).group(at=(10, 10))
    group.text("caption", at=(19, 22), size=12)
    group.arrow((30, 40), (80, 40), sweep=24)
    group.rectangle(at=(95, 39), size=(29, 50), radius=2)
    if source == "import":
        return Canvas.from_string(board.to_cdxml(), unit="pt")
    if source == "materialized":
        board.layout()
    return board


def gesture(board, operation, second):
    line = board.find(Stroke)[0]
    text = board.find(Text)[0]
    group = board.find(Group)[0]
    if operation == "color":
        line.color = "black" if second else "#FF7733"
    elif operation == "scale":
        text.scale(0.5 if second else 2)
    elif operation == "translate":
        group.translate(-12, 2) if second else group.translate(12, -2)
    elif operation == "rescale":
        line.scale(0.76 if second else 1.82)
    elif operation == "rotate":
        group.rotate(26 if second else -80, origin=(90, 92))
    elif operation == "relabel":
        text.value = "final" if second else "intermediate"
    else:
        raise AssertionError(operation)


def exercise(source, operation, read):
    board = drawing(source)
    saved = []
    with board.transaction() as tx:
        gesture(board, operation, False)
        if read == "svg":
            board.to_svg()
        elif read == "xml":
            board.to_cdxml()
        elif read == "snapshot":
            preview = tx.flush()
            saved.append((preview, preview.to_cdxml(), preview.to_svg()))
            assert board.layout() is preview
        gesture(board, operation, True)
    result = board.layout()
    for preview, xml, image in saved:
        assert (preview.to_cdxml(), preview.to_svg()) == (xml, image)
    return result.to_cdxml(), result.to_svg(), board.rebuild().to_svg()


@pytest.mark.parametrize("source", ["new", "materialized", "import"])
@pytest.mark.parametrize("read", ["svg", "xml", "snapshot"])
@pytest.mark.parametrize(
    "operation", ["color", "scale", "translate", "rotate", "rescale", "relabel"]
)
def test_a_read_between_two_edits_does_not_change_the_committed_document(source, read, operation):
    assert exercise(source, operation, read) == exercise(source, operation, None)


@pytest.mark.parametrize("source", ["new", "materialized", "import"])
@pytest.mark.parametrize("rollback", [False, True])
def test_repeated_observation_of_a_changed_parent_keeps_sibling_writes(source, rollback):
    board = drawing(source)
    old = board.layout()
    before = old.to_cdxml()
    line = board.find(Stroke)[0]
    group = board.find(Group)[0]
    label = board.find(Text)[0]
    with board.transaction() as tx:
        group.scale(2)
        first = tx.flush()
        raw = first.to_cdxml()
        label.value = "second"
        group.scale(0.5)
        second = tx.flush()
        middle = second.to_cdxml()
        line.color = "red"
        third = tx.flush()
        changed = third.to_cdxml()
        line.color = "black"
        last = tx.flush()
        if rollback:
            tx.rollback()
    assert old.to_cdxml() == before
    assert first.to_cdxml() == raw
    assert second.to_cdxml() == middle
    assert third.to_cdxml() == changed
    assert middle == last.to_cdxml()
    assert middle != changed
    assert "second" in middle and "caption" not in middle
    assert board.to_cdxml() == (before if rollback else middle)


def test_disjoint_gestures_use_only_the_requested_controls(monkeypatch):
    from cdxml_om.canvas.adapters import edits

    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=320)
    lines = [page.line((10, 15 + i * 5), (65, 15 + i * 5)) for i in range(48)]
    board.layout()
    calls = []
    revise = edits.revise

    def traced(item, *args):
        calls.append(item)
        return revise(item, *args)

    monkeypatch.setattr(edits, "revise", traced)
    with board.transaction() as tx:
        for line in lines:
            line.end = (99, line.end[1])
            tx.flush()
            board.layout()
    assert calls == lines
    assert board.last_layout.controls == len(lines)


@pytest.mark.parametrize("cancel", [True, False])
@pytest.mark.parametrize("source", ["ready", "import"])
def test_revising_one_preview_keeps_previous_independent_solutions(monkeypatch, source, cancel):
    """Spy on actual adapter calls, including those hidden by a cumulative stats counter."""
    from cdxml_om.canvas.adapters import edits

    board = Canvas(unit="pt")
    page = board.add_page(width=250, height=720)
    for i in range(128):
        page.line((10, 15 + i * 5), (65, 15 + i * 5))
    if source == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    base = board.layout()
    original = base.to_cdxml()
    lines = list(board.find(Stroke))
    calls = []
    revise = edits.revise

    def traced(item, *args):
        calls.append(item)
        return revise(item, *args)

    monkeypatch.setattr(edits, "revise", traced)
    with board.transaction() as tx:
        for line in lines[:-1]:
            line.end = (77, line.end[1])
        first = tx.flush()
        before = first.to_cdxml()
        last = lines[-1]
        saved = []
        for x in [80, 112, 99]:
            last.end = (x, last.end[1])
            preview = tx.flush()
            saved.append((preview, preview.to_cdxml()))
            assert tx.flush() is preview
        if cancel:
            tx.rollback()
    assert calls == lines + [last, last]
    assert base.to_cdxml() == original
    assert first.to_cdxml() == before
    assert len({raw for _, raw in saved}) == 3
    assert all(drawing.to_cdxml() == raw for drawing, raw in saved)
    assert board.to_cdxml() == (original if cancel else saved[-1][1])


@pytest.mark.parametrize("source", ["ready", "import"])
@pytest.mark.parametrize("shape", ["line", "box", "atom"])
def test_new_paint_and_its_correction_do_not_resubmit_a_staged_motion(monkeypatch, source, shape):
    from cdxml_om.canvas import Atom, Rectangle
    from cdxml_om.canvas.adapters import edits
    from cdxml_om.canvas.changes import Control

    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=160)
    page.line((10, 15), (65, 15))
    page.rectangle(at=(40, 50), size=(15, 22))
    page.molecule().atom("O", at=(68, 38))
    if source == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    base = board.layout()
    original = base.to_cdxml()
    target = board.find({"line": Stroke, "box": Rectangle, "atom": Atom}[shape])[0]
    revise = edits.revise
    work = []

    def traced(item, ctx, delta):
        if item is target:
            work.append(set(delta.change.before))
        return revise(item, ctx, delta)

    monkeypatch.setattr(edits, "revise", traced)
    with board.transaction() as tx:
        target.translate(5, 3)
        moved = tx.flush()
        result = moved.to_cdxml()
        target.color = "red"
        temporary = tx.flush()
        changed = temporary.to_cdxml()
        target.color = "black"
    assert work == [{Control.POSE}, {Control.COLOR}]
    assert base.to_cdxml() == original
    assert moved.to_cdxml() == result == board.to_cdxml()
    assert temporary.to_cdxml() == changed != result
