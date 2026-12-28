"""Motion selectors have read-only inputs, bound returns and direct logical followers."""

from dataclasses import replace

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Graphic
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.adapters.dependencies import NONE, SELF, Relation, ports
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.geometry.operations.pens import PenTarget


def _board(reopen):
    board = Canvas(unit="pt")
    page = board.add_page(width=350, height=260)
    frame = page.group(at=(25, 10))
    first = frame.rectangle(at=(10, 15), size=(60, 35))
    other = page.rectangle(at=(155, 65), size=(70, 45))
    arrow = page.equilibrium_arrow(at=(85, 140), length=50)
    arrow.label("R")
    board.layout()
    if reopen:
        keys = tuple(board.object_id(x) for x in (frame, first, other, arrow))
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        frame, first, other, arrow = (board.get(key) for key in keys)
    return board, frame, first, other, arrow


def _check_retry(board, before):
    assert board._session._ctx.doc.to_string() == before
    current = svg_without_cdxml_ids(board.layout().to_svg())
    assert current == svg_without_cdxml_ids(board.rebuild().to_svg())


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("selector", ["pens", "drivers"])
@pytest.mark.parametrize("attempt", ["read", "write", "handle", "lookup"])
def test_motion_selectors_cannot_consume_or_project_a_sibling(
    monkeypatch, reopen, selector, attempt
):
    board, frame, first, other, _ = _board(reopen)
    ctx = board._session._ctx
    before = ctx.doc.to_string()
    native = ctx.native(other, Graphic)
    own = ctx.native(first, Graphic)
    # An isolated rectangle publishes its axes directly. Scale its frame so the
    # enclosing motion selects both a driver and the child pen.
    frame.scale(1.3)

    def probe(item, context):
        # Generator bodies must finish within the selection contract.
        if attempt == "read":
            _ = own.bold_width
        if attempt == "write":
            native.bold_width = 1.7
        if attempt == "lookup":
            _ = context.objects[other]
        target = native if attempt == "handle" else own
        yield target if selector == "drivers" else PenTarget(target, 1.3, None)

    with monkeypatch.context() as patch:
        if selector == "drivers":
            patch.setattr(edits, "drivers", probe)
        else:
            cls = type(first)
            spec = replace(definitions[cls], pens=probe)
            patch.setattr(edits, "definitions", {**definitions, cls: spec})
        with pytest.raises(TypeError, match="undeclared projection"):
            board.layout()
    _check_retry(board, before)


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("attempt", ["sibling", "skip-frame"])
def test_follower_edges_cannot_cross_or_skip_a_frame(monkeypatch, reopen, attempt):
    board, frame, first, other, _ = _board(reopen)
    if attempt == "skip-frame":
        nested = frame.group(at=(30, 20))
        other = nested.rectangle(at=(0, 0), size=(20, 30))
        board.layout()
    before = board._session._ctx.doc.to_string()
    frame.scale(1.15)
    original = edits.followers
    with monkeypatch.context() as patch:
        patch.setattr(
            edits, "followers", lambda item: (first, other) if item is frame else original(item)
        )
        with pytest.raises(ValueError, match="immediate parent"):
            board.layout()
    _check_retry(board, before)


@pytest.mark.parametrize("attempt", ["index", "iter", "len", "slice"])
def test_retained_caption_views_use_the_live_rule_without_list_mutation(attempt):
    board, _, _, _, arrow = _board(False)
    ctx = board._session._ctx
    stack = ctx.read_captions(arrow)
    cursor = iter(stack)
    caption = stack[0]
    read = {
        "index": lambda: stack[0],
        "iter": lambda: next(cursor),
        "len": lambda: len(stack),
        "slice": lambda: stack[:],
    }[attempt]
    with ctx.batch(), ctx.projecting(NONE, item=arrow, reads=SELF):
        with pytest.raises(TypeError, match="undeclared projection input relation"):
            read()
    with ctx.batch(), ctx.projecting(NONE, item=arrow, reads=ports(Relation.LABELS)):
        assert stack[0] is caption
        with pytest.raises(TypeError):
            del stack[:]
    assert next(cursor) is caption
    arrow.label("B")
    board.layout()
    assert len(stack) == 2 and stack[0] is caption
    assert svg_without_cdxml_ids(board.layout().to_svg()) == svg_without_cdxml_ids(
        board.rebuild().to_svg()
    )
