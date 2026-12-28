"""A new request must never resubmit independent controls seen in earlier previews."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Atom, Canvas, Group, Level, Molecule, Rectangle, Stroke, Text
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.adapters.context import Projection
from cdxml_om.canvas.changes import Control
from cdxml_om.geometry.page.resolve import PagePlan
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


def scene(source, count):
    board = Canvas(unit="pt")
    page = board.add_page(width=340, height=320)
    group = page.group(at=(10, 12))
    group.arrow((10, 20), (80, 40), sweep=25)
    group.line((20, 70), (80, 70))
    group.text("HELLO", at=(25, 45))
    group.rectangle(at=(80, 90), size=(72, 19), radius=2)
    graph = group.molecule()
    graph.bond(graph.atom("C", at=(86, 58)), graph.atom("N", at=(100, 60)))
    profile = group.energy_profile(width=22)
    low = profile.level(at=(25, 85))
    high = profile.level(at=(110, 30))
    high.text("TS", at=(-5, -10))
    profile.path(low, high)
    for index in range(count):
        page.arrow((200, 20 + index), (235, 40 + index), sweep=30)
    board.add_page(width=210, height=140).line((14, 34), (75, 34))
    if source == "import":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    if source != "new":
        board.layout()
    return board


def image(view, page=1):
    return svg_without_cdxml_ids(view.to_svg(page=page))


@contextmanager
def audit(monkeypatch):
    """Count the real adapters and native writes, independently of LayoutStats."""
    work = Counter()
    inputs = []
    owners = set()

    with monkeypatch.context() as controls:

        def record(module, method, capture):
            original = getattr(module, method)

            def watch(*args, **kwargs):
                work[method] += 1
                capture(*args, **kwargs)
                return original(*args, **kwargs)

            controls.setattr(module, method, watch)

        def submit(item, ctx, delta):
            inputs.append((item, frozenset(delta.change.before)))

        def native(self, owner, *args, **kwargs):
            owners.add(owner)

        record(edits, "revise", submit)
        record(Projection, "bind", lambda *a, **k: None)
        record(Solver, "_publish", lambda *a, **k: None)
        record(PagePlan, "_compute", native)
        record(Scene, "publish", native)
        yield work, inputs, owners


def amend(board, op, first):
    group = board.find(Group)[0]
    arrow = board.find(Stroke)[0]
    if op == "append":
        group.line((10, 10 if first else 14), (62, 16))
        return group, Control.CHILDREN
    if op == "atom":
        atom = board.find(Atom)[0]
        atom.translate(-5, -3)
        return atom, Control.POSE
    if op == "element":
        atom = board.find(Atom)[0]
        atom.symbol = "O" if first else "F"
        return atom, Control.ELEMENT
    if op == "level":
        level = board.find(Level)[0]
        level.translate(5, 5)
        return level, Control.POSE
    if op == "width":
        level = board.find(Level)[0]
        level.width = 25 if first else 20
        return level, Control.LENGTH
    if op == "molecule":
        graph = board.find(Molecule)[0]
        graph.rotate(25)
        return graph, Control.POSE
    if op == "label":
        text = board.find(Text)[0]
        text.value = "preview" if first else "committed"
        return text, Control.CONTENT
    if op == "box":
        box = board.find(Rectangle)[0]
        box.rotate(-12.5)
        return box, Control.POSE
    if op == "pattern":
        arrow.pattern = "bold" if first else "dashed"
        return arrow, Control.PATTERN
    if op == "arc":
        arrow.sweep = 0 if first else 20
        return arrow, Control.SWEEP
    if op == "color":
        arrow.color = "red" if first else "blue"
        return arrow, Control.COLOR
    if op == "arrow":
        arrow.rotate(25)
        return arrow, Control.POSE
    if op == "zoom":
        group.scale(1.25 if first else 1.5)
    elif op == "rotate":
        group.rotate(25 if first else 35)
    elif op == "move":
        group.translate(5, 3)
    else:
        raise AssertionError(op)
    return group, Control.POSE


@pytest.mark.parametrize("source", ["new", "warm", "import"])
@pytest.mark.parametrize(
    "op",
    [
        "move",
        "zoom",
        "rotate",
        "arrow",
        "pattern",
        "arc",
        "color",
        "box",
        "label",
        "atom",
        "molecule",
        "element",
        "level",
        "width",
        "append",
    ],
)
def test_interleaved_previews_preserve_other_shapes(monkeypatch, source, op):
    count = 5
    board = scene(source, count)
    others = board.find(Stroke)[2 : 2 + count]
    with board.transaction() as tx:
        tx.flush()
        other_page = image(board, 2)
        amend(board, op, True)
        first = tx.flush()
        original = first.to_cdxml()
        for mark in others:
            mark.end = (241, mark.end[1])
            tx.flush()
        stable = tx.flush()
        before = stable.to_cdxml()
        # Native object identity and cached geometry must both survive.
        ctx = board._session._ctx
        unaffected = {ctx.objects[other] for other in others}
        target, key = amend(board, op, False)
        changes = target.units.changes
        assert changes.outstanding_pages == (board.pages[0],)
        assert set(changes.outstanding(board.pages[0])) == {target}
        with audit(monkeypatch) as (work, inputs, owners):
            assert image(board, 2) == other_page
            assert not work
            result = tx.flush()
            counted = work.copy()
            assert tx.flush() is result
            assert board.layout() is result
            assert work == counted
        assert [(item, keys) for item, keys in inputs if keys] == [(target, {key})]
        assert len({item for item, _ in inputs}) == len(inputs)
        assert unaffected.isdisjoint(owners)
        assert unaffected == {ctx.objects[other] for other in others}
        assert work["bind"] == int(op == "append")
        assert work["_publish"] <= 1
        assert not changes.outstanding_pages

    assert stable.to_cdxml() == before
    assert first.to_cdxml() == original
    assert board.to_cdxml() == result.to_cdxml()
    assert not board.to_document().validate().errors
    assert image(result) == image(board.rebuild())
    assert image(board, 2) == other_page
