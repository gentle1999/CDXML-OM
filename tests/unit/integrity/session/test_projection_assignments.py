"""Measure actual adapter invocations, including the first item in a long draft."""

from __future__ import annotations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Rectangle, Stroke
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.changes import Control


def book(kind, shape="line", count=1):
    board = Canvas(unit="pt")
    page = board.add_page(width=205, height=60 + 7 * count)
    for i in range(count):
        y = 17 + 7 * i
        if shape == "line":
            page.line((10, y), (75, y))
        elif shape == "arrow":
            page.arrow((12, y), (70, y), sweep=30)
        else:
            page.rectangle(at=(10, y), size=(53, 4), radius=1)
    board.add_page(width=205, height=70).text("other", at=(14, 45))
    if kind == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    if kind != "new":
        board.layout()
    return board, board.find(Rectangle if shape == "box" else Stroke)


def resize(item, x):
    if isinstance(item, Stroke):
        item.end = (x, item.end[1])
    else:
        item.size = (x, item.size[1])


def image(drawing, page=1):
    return svg_without_cdxml_ids(drawing.to_svg(page=page))


def instrument(monkeypatch):
    events = []
    original = edits.revise

    def revise(item, ctx, delta):
        events.append((item, set(delta.change.before)))
        return original(item, ctx, delta)

    monkeypatch.setattr(edits, "revise", revise)
    return events


@pytest.mark.parametrize("kind", ["new", "ready", "import"])
@pytest.mark.parametrize("shape", ["line", "arrow", "box"])
@pytest.mark.parametrize("sequential", [False, True])
def test_first_correction_does_not_replay_the_rest(monkeypatch, kind, shape, sequential):
    board, items = book(kind, shape, 128 if shape == "line" else 12)
    key = Control.END if shape != "box" else Control.SIZE
    events = instrument(monkeypatch)
    with board.transaction() as tx:
        if kind == "new":
            tx.flush()
        for item in items:
            resize(item, 90)
            if sequential:
                tx.flush()
        first = tx.flush()
        original = first.to_cdxml()
        events.clear()
        resize(items[0], 97)
        resize(items[0], 105)
        # Reading another page must not consume even the single amendment.
        board.to_svg(page=2)
        assert events == []
        after = tx.flush()
        assert tx.flush() is after
        assert events == [(items[0], {key})]
    assert events == [(items[0], {key})]
    assert first.to_cdxml() == original
    assert after.to_cdxml() != original
    assert image(after) == image(board.rebuild())
    assert after.to_cdxml() == board.to_cdxml()


@pytest.mark.parametrize("kind", ["new", "ready", "import"])
@pytest.mark.parametrize("cancel", [True, False])
@pytest.mark.parametrize("timing", ["pending", "applied", "twice"])
def test_amendment_survives_a_later_reversal_but_not_rollback(kind, cancel, timing):
    board, (line, other) = book(kind, count=2)
    original = image(board.rebuild())
    saved = []
    with board.transaction() as tx:
        resize(line, 90)
        a = tx.flush()
        saved.append((a, a.to_cdxml()))
        other.color = "red"
        b = tx.flush()
        saved.append((b, b.to_cdxml()))
        resize(line, 107)
        if timing != "pending":
            c = tx.flush()
            saved.append((c, c.to_cdxml()))
            if timing == "twice":
                resize(line, 113)
                d = tx.flush()
                saved.append((d, d.to_cdxml()))
        # Reversing the paint must preserve both published and pending endpoints.
        other.color = "black"
        expected = image(board.rebuild())
        assert image(tx.flush()) == expected
        if cancel:
            tx.rollback()
    for view, raw in saved:
        assert view.to_cdxml() == raw
    assert image(board.layout()) == (original if cancel else expected)
    assert not board.to_document().validate().errors


@pytest.mark.parametrize("kind", ["ready", "import"])
def test_cancelling_a_staged_assignment_restores_the_original_lexical_value(kind):
    board, (line,) = book(kind)
    original = line.end
    raw = board.to_cdxml()
    with board.transaction() as tx:
        resize(line, 98)
        tx.flush()
        resize(line, 87)
        tx.flush()
        line.end = original
    assert board.to_cdxml() == raw


@pytest.mark.parametrize("origin", ["before", "during"])
@pytest.mark.parametrize("kind", ["ready", "import"])
def test_one_amendment_visits_one_pending_sheet(monkeypatch, origin, kind):
    from cdxml_om.canvas.changes import Journal

    board = Canvas(unit="pt")
    for _ in range(96):
        board.add_page(width=100, height=60).line((10, 25), (56, 25))
    if kind == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    board.layout()
    strokes = board.find(Stroke)
    for line in strokes:
        if origin == "before":
            resize(line, 68)
    calls = []
    pending = Journal.outstanding

    def visit(self, sheet):
        calls.append(sheet)
        return pending(self, sheet)

    monkeypatch.setattr(Journal, "outstanding", visit)
    with board.transaction() as tx:
        if origin == "during":
            for line in strokes:
                resize(line, 65)
        tx.flush()
        calls.clear()
        resize(strokes[0], 75)
        later = tx.flush()
        assert tx.flush() is later
        assert calls == [board.pages[0]]
    assert calls == [board.pages[0]]
    assert board.last_layout.pages == tuple(range(1, 97))
    assert board.last_layout.controls == 97
    assert image(board.layout()) == image(board.rebuild())


@pytest.mark.parametrize("kind", ["new", "ready", "import"])
@pytest.mark.parametrize("shape", ["arrow", "line"])
def test_changing_a_style_cannot_leave_a_hidden_width_from_a_preview(kind, shape):
    def exercise(preview):
        board, (shaft,) = book(kind, shape)
        with board.transaction() as tx:
            shaft.pattern = "bold"
            if preview:
                observed = tx.flush()
                assert "BoldWidth=" in observed.to_cdxml()
            shaft.pattern = "dashed"
        return board.to_document().get(board.object_id(shaft)).bold_width, image(board.layout())

    assert exercise(True) == exercise(False)


@pytest.mark.parametrize("kind", ["ready", "new", "import"])
@pytest.mark.parametrize("shape", ["line", "box", "arrow"])
@pytest.mark.parametrize("action", ["shift", "shift-and-resize"])
def test_rigid_shift_uses_the_staged_logical_pose(kind, shape, action, monkeypatch):
    board, items = book(kind, shape, count=16)
    calls = instrument(monkeypatch)
    first = items[0]
    with board.transaction() as tx:
        for item in items:
            item.translate(4, 1)
        a = tx.flush()
        saved = image(a)
        calls.clear()
        first.translate(5, 3)
        first.translate(-1, 1)
        keys = {Control.POSE}
        if action == "shift-and-resize":
            resize(first, 88)
            keys.add(Control.SIZE if shape == "box" else Control.END)
        new = tx.flush()
        assert calls == [(first, keys)]
    assert image(a) == saved
    assert image(new) == image(board.rebuild()) != saved


def test_hidden_width_or_member_edits_are_not_plain_assignments():
    from cdxml_om.canvas.adapters import INPUT_PLANS

    assert Control.PATTERN not in INPUT_PLANS[Stroke].assignments
    assert Control.END in INPUT_PLANS[Stroke].assignments
    assert Control.SIZE in INPUT_PLANS[Rectangle].assignments
    for plan in INPUT_PLANS.values():
        assert plan.assignments.isdisjoint(plan.contacts)
        assert plan.assignments.isdisjoint(
            {Control.ATTACH, Control.LINKS, Control.LABELS, Control.CHILDREN}
        )


@pytest.mark.parametrize("kind", ["ready", "import"])
@pytest.mark.parametrize("read", ["layout", "flush", "to_document", "to_svg", "to_cdxml"])
@pytest.mark.parametrize("control", ["end", "color", "pose"])
def test_net_zero_transaction_keeps_revision_and_published_view(kind, read, control):
    board, (line,) = book(kind)
    original = board.layout()
    before = board.last_layout
    old = line.end, line.color, line.position
    source = original.to_cdxml()
    with board.transaction() as tx:
        if control == "end":
            line.end = (98, 40)
        elif control == "pose":
            line.translate(11, 13)
        else:
            line.color = "red"
        getattr(board, read)()
        temporary = tx.flush()
        draft = temporary.to_cdxml()
        assert draft != source
        if control == "end":
            line.end = old[0]
        elif control == "pose":
            line.move_to(old[2])
        else:
            line.color = old[1]

    assert board.last_layout == before
    assert board.layout() is original
    assert board.to_cdxml() == source
    assert temporary.to_cdxml() == draft
    with board.transaction():
        line.translate(3, 5)
    assert board.last_layout.revision == original.revision + 1
    assert original.to_cdxml() == source
    assert image(board.layout()) == image(board.rebuild())


@pytest.mark.parametrize("cancel_first", [False, True])
def test_cancelled_sheet_is_not_in_the_published_revision(cancel_first):
    board, (line,) = book("import")
    page = board.pages[1]
    caption = page.children[0]
    saved = line.end
    with board.transaction() as tx:
        if cancel_first:
            line.end = (100, 17)
            tx.flush()
        caption.value = "survives"
        tx.flush()
        if not cancel_first:
            line.end = (100, 17)
            tx.flush()
        line.end = saved
    assert board.last_layout.pages == (2,)
    assert "survives" in board.to_cdxml()


@pytest.mark.parametrize("kind", ["ready", "import"])
@pytest.mark.parametrize("stage", ["none", "all", "first", "preexisting"])
def test_cancelled_sheets_are_removed_from_all_later_solver_queries(kind, stage, monkeypatch):
    from cdxml_om.canvas.changes import Journal

    board, lines = book(kind, count=3)
    changed = lines[0]
    original = changed.end
    view = changed.units.changes
    if stage == "preexisting":
        resize(changed, 96)
    with board.transaction() as tx:
        if stage != "preexisting":
            resize(changed, 96)
        if stage == "all":
            tx.flush()
        elif stage == "first":
            board.to_svg(page=1)
        changed.end = original
        tx.flush()
        assert view.outstanding_pages == view.edited_pages == ()
        assert not view.outstanding(board.pages[0])
        queries = []
        read = Journal.outstanding

        def observe(self, sheet):
            queries.append(sheet)
            return read(self, sheet)

        monkeypatch.setattr(Journal, "outstanding", observe)
        board.pages[1].children[0].translate(2, 3)
        tx.flush()
        tx.flush()
        assert queries == [board.pages[1]]
    assert board.last_layout.pages == (2,)


@pytest.mark.parametrize("number", [1, 2])
@pytest.mark.parametrize("pending", [False, True])
def test_lending_the_last_control_retires_the_remote_sheet(number, pending):
    from tests.unit.observation.canvas.test_linked_observations import REACTION

    board = Canvas.from_string(REACTION, unit="pt")
    board.layout()
    pages = board.pages
    remote = pages[2 - number]
    host = board.get(201 if number == 1 else 101)
    view = host.units.changes
    with board.transaction() as tx:
        if pending:
            host.color = "#912bcc"
        board.get(101).translate(3, -1)
        board.get(201).translate(6, 2)
        board.to_svg(page=number)
        assert set(view.edited_pages) == set(pages)
        assert view.outstanding_pages == ((remote,) if pending else ())
        assert bool(view.outstanding(remote)) is pending
        if pending:
            host.color = "black"
            assert view.outstanding_pages == ()
        tx.flush()
        assert view.outstanding_pages == ()
    assert image(board, 2) == image(board.rebuild(), 2)


@pytest.mark.parametrize("kind", ["ready", "import"])
@pytest.mark.parametrize("base", ["none", "earlier", "later"])
@pytest.mark.parametrize("cancel", [False, True])
def test_observing_repeated_edits_needs_no_native_rewind(kind, base, cancel, monkeypatch):
    board, (line,) = book(kind)
    left, right = board.pages
    label = right.children[0]
    original = board.layout()
    journal = left.units.changes
    with board.transaction() as tx:
        if base == "earlier":
            resize(line, 93)
            tx.flush()
        label.value = "preview"
        tx.flush()
        if base != "none":
            resize(line, 105)
        held = tx.flush()
        markup = held.to_cdxml()
        submitted = instrument(monkeypatch)
        label.value = "other" if cancel else "amended"
        # Returning a projected label to its original text is still a change
        # relative to the preview. A wholly cancelled root needs no solve.
        revise_label = not cancel or base != "none"
        assert set(journal.outstanding_pages) == ({right} if revise_label else set())
        assert set(journal.outstanding(right)) == ({label} if revise_label else set())
        assert not journal.outstanding(left)
        if base != "none":
            assert set(journal.pending(left)[line].before) == {Control.END}
        assert held.to_cdxml() == markup
        assert not submitted and board.last_layout.revision == original.revision
        result = tx.flush()
        assert submitted == ([(label, {Control.CONTENT})] if revise_label else [])
        assert journal.outstanding_pages == ()
        assert image(result, 1) == image(held, 1) == image(board.rebuild(), 1)
        assert image(result, 2) == image(board.rebuild(), 2)
    assert held.to_cdxml() == markup
    assert result.to_cdxml() == board.to_cdxml()
