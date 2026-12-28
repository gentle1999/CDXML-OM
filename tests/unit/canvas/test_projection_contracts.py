"""Dependencies select and order component work. Failed work cannot publish partial bindings."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cdxml_om import CDXMLDocument, Graphic, Node
from cdxml_om.canvas import Atom, Canvas, Rectangle
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.adapters.dependencies import NONE, SELF, Dependencies, Relation, ports
from cdxml_om.canvas.adapters.program import Update, derive, on
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.canvas.adapters.roles import Hint
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.solve import Delta
from cdxml_om.geometry.effects import Effect


def _board():
    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=150)
    item = page.rectangle(at=(2, 8), size=(50, 45))
    board.layout()
    ctx = board._session._ctx
    return board, item, ctx, ctx.native(item, Graphic)


@pytest.mark.parametrize(
    "fault", ["field", "member", "relation", "marker", "resource", "geometry", "move", "delegate"]
)
def test_undeclared_write_rolls_back_preceding_targets_and_permits_retry(fault):
    _, box, ctx, graphic = _board()
    doc = ctx.doc
    original = doc.to_string()
    color = graphic.color
    other = CDXMLDocument.new()
    other.pages.create()

    def broken(item, context, delta):
        graphic.color = 1
        assert graphic.color == 1
        other.root.line_width = 2  # The guard is local to a projection.
        match fault:
            case "field":
                graphic.bold_width = 5
            case "member":
                doc.pages[0].fragments.create()
            case "relation":
                context.track()
            case "marker":
                context.relations.remember(graphic, Hint.TURN, "60")
            case "resource":
                context.font("Courier")
            case "geometry":
                graphic.geometry.position = (3, 4)
            case "move":
                graphic.geometry.translate(3, 4)
            case "delegate":
                with context.projecting(None):
                    pytest.fail("unexpected delegation")

    depends = Dependencies(SELF, ports(Graphic.color), Effect.PAINT)
    update = Update.compile({Control.COLOR}, (on(broken, Control.COLOR, depends=depends),), ())
    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch():
        update(box, ctx, Delta(Change({Control.COLOR: color})))
    assert other.root.line_width == 2
    assert graphic.color == color and doc.to_string() == original
    with ctx.batch(), ctx.projecting(depends.writes):
        graphic.color = 1
    assert graphic.color == 1


@pytest.mark.parametrize("initial", [False, True])
def test_pure_field_calculation_cannot_publish_side_effects(initial):
    _, box, ctx, graphic = _board()
    before = ctx.doc.to_string()

    def impure(item, context, delta):
        graphic.line_width = 1
        return {"line_width": 1}

    rule = derive(impure, Control.STROKE_WIDTH, writes=(Graphic.line_width,))
    update = Update.compile({Control.STROKE_WIDTH}, (rule,), ())
    with pytest.raises(TypeError, match="undeclared projection output"), ctx.batch():
        if initial:
            update.initial(box, ctx)
        else:
            update(box, ctx, Delta(Change({Control.STROKE_WIDTH: 0.5})))
    assert ctx.doc.to_string() == before


def test_compiler_rejects_incomplete_dependencies():
    with pytest.raises(TypeError, match="output"):
        Dependencies(SELF, NONE, Effect.PAINT)
    with pytest.raises(TypeError, match="effects"):
        Dependencies(SELF, ports(Graphic.color), Effect.NONE)
    with pytest.raises(TypeError, match="topology"):
        Dependencies(SELF, ports(Relation.LINKS), Effect.PAINT)
    with pytest.raises(TypeError, match="triggering control"):
        Update.compile({Control.COLOR}, (definitions[Rectangle].update.rules[0],), ())


def test_native_fields_order_actions_without_activating_unrelated_controls():
    _, box, ctx, graphic = _board()
    seen = []

    def produce(item, context, delta):
        graphic.line_width = 1.25
        seen.append("pen")

    def consume(item, context, delta):
        graphic.bold_width = 2 * graphic.line_width
        seen.append("bold")

    inputs = {Control.SIZE, Control.STROKE_WIDTH}
    producer = on(
        produce,
        Control.STROKE_WIDTH,
        depends=Dependencies(SELF, ports(Graphic.line_width), Effect.DRAWING),
    )
    consumer = on(
        consume,
        *inputs,
        depends=Dependencies(ports(Graphic.line_width), ports(Graphic.bold_width), Effect.DRAWING),
    )
    update = Update.compile(inputs, (consumer, producer), ())
    with ctx.batch():
        update(box, ctx, Delta(Change({Control.SIZE: (0, 1), Control.STROKE_WIDTH: 1})))
    assert seen == ["pen", "bold"]
    assert graphic.bold_width == 2.5
    with ctx.batch():
        update(box, ctx, Delta(Change({Control.SIZE: (0, 2)})))
    assert seen == ["pen", "bold", "bold"]


def test_native_dependencies_disallow_nonlocal_cycles():
    def rule(a, b):
        return on(
            lambda *_: None,
            Control.SIZE,
            depends=Dependencies(ports(a), ports(b), Effect.DRAWING),
        )

    x, y, z = Graphic.line_width, Graphic.bold_width, Graphic.hash_spacing
    with pytest.raises(TypeError, match="cyclic"):
        Update.compile({Control.SIZE}, (rule(x, y), rule(y, z), rule(z, x)), ())


def test_link_and_frame_dependencies_come_from_the_registered_program(monkeypatch):
    board = Canvas(unit="pt")
    page = board.add_page(width=300, height=150)
    atom = page.molecule().atom("N", at=(15, 20))
    stroke = page.line((20, 20), (100, 80))
    board.layout()
    calls = []

    def count(solve):
        def visit(ctx, changes, *args):
            calls.append((solve.__name__, tuple(changes)))
            return solve(ctx, changes, *args)

        return visit

    monkeypatch.setattr(edits, "reconnect", count(edits.reconnect))
    monkeypatch.setattr(edits, "update_labels", count(edits.update_labels))
    atom.color = "red"
    stroke.translate(3, 5)
    board.layout()
    assert not calls
    atom.symbol = "O"
    board.layout()
    assert calls == [("reconnect", (atom,)), ("update_labels", (atom,))]
    program = definitions[Atom].update
    # This synthetic rule uses a different input to describe the same dependency.
    rule = next(rule for rule in program.rules if Control.ELEMENT in rule.inputs)
    remapped = replace(rule, inputs=frozenset({Control.COLOR}))
    program = Update.compile({Control.COLOR}, (remapped,), ())
    assert program.follows_links(Delta(Change({Control.COLOR: "black"})))
    assert program.frame_inputs == {Control.COLOR}


def test_rebuild_cannot_consume_pending_edits_or_replace_the_source_session():
    source = (
        '<CDXML><page id="9" BoundingBox="0 0 100 80"><fragment id="10">'
        '<n id="280" p="11 13" Vendor="preserved"/></fragment></page></CDXML>'
    )
    board = Canvas.from_string(source, unit="pt")
    previous = board.layout()
    stats = board.last_layout
    atom = board.get(280)
    atom.translate(3, 7)
    line = board.pages[0].line((1, 2), (70, 75))
    assert board.object_id(line) is None
    result = board.rebuild()
    assert result.to_document().find(Node)[0].position.x == 14
    assert board.last_layout == stats and board.get(280) is atom
    assert board.object_id(line) is None
    assert "Vendor" not in result.to_cdxml()
    retained = board.layout()
    assert board.last_layout.additions == 1 and board.last_layout.controls == 2
    assert board.object_id(line) is not None
    assert retained.to_document().get(280).position.x == 14
    assert previous.to_document().get(280).position.x == 11
    assert 'Vendor="preserved"' in retained.to_cdxml()
    assert not retained.to_document().validate().errors


def test_failed_caption_append_rolls_back_only_changed_stacks(monkeypatch):
    board = Canvas()
    page = board.add_page(width=20, height=20)
    first = page.equilibrium_arrow(at=(1, 2), length=4)
    second = page.equilibrium_arrow(at=(1, 5), length=5)
    first.label("A")
    second.label("B")
    saved = board.to_cdxml()
    ctx = board._session._ctx
    links = dict(ctx.logical)
    before = tuple(ctx.captions[first])
    intact = ctx.captions[second]
    first.label("C", side="below")

    class IndexedOnly(dict):
        def values(self):
            pytest.fail("a local rollback traversed every other arrow")

    monkeypatch.setattr(ctx, "captions", IndexedOnly(ctx.captions))
    with monkeypatch.context() as patch:

        def reject(*args):
            assert len(ctx.captions[first]) == 2
            raise RuntimeError("fail after append")

        patch.setattr("cdxml_om.canvas.adapters.session.accept_bindings", reject)
        with pytest.raises(RuntimeError, match="after append"):
            board.layout()
    assert ctx.captions[second] is intact
    assert tuple(ctx.captions[first]) == before and ctx.logical == links
    assert ctx.doc.to_string() == saved
    assert not ctx.added_on(page)
    assert not board.to_document().validate().errors
    assert len(ctx.captions[first]) == 2
    assert len(ctx.captions[second]) == 1
