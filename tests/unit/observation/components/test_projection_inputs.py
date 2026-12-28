"""Fault injection for the selected program. Registered adapters remain unchanged."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cdxml_om import Bond, CDXMLRoot, Fragment, Graphic, TextRun
from cdxml_om.canvas import Atom, Canvas, EnergyProfile, EquilibriumArrow, Molecule, Text
from cdxml_om.canvas.adapters.dependencies import NONE, SELF, Dependencies, Relation, ports
from cdxml_om.canvas.adapters.program import Update, derive, on
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.solve import Delta
from cdxml_om.geometry.effects import Effect


def _exercise(kind, name):
    board = Canvas(unit="pt")
    page = board.add_page(width=350, height=250)
    if kind is Text:
        title = page.text("Hello", at=(40, 60))
        board.layout()
        if name == "apply":
            title.size = 16
        else:
            title.lettering = replace(title.lettering, bold=True)
    elif kind is EquilibriumArrow:
        pair = page.equilibrium_arrow(at=(70, 100), length=60)
        board.layout()
        pair.label("Hello", gap=5)
    elif kind is EnergyProfile:
        energy = page.energy_profile(width=25)
        a, b = energy.level(at=(45, 65)), energy.level(at=(90, 55))
        energy.scale(1.5)
        board.layout()
        energy.path(a, b)
    else:
        graph = page.molecule()
        a, b = graph.atom("Ph", at=(35, 65)), graph.atom("C", at=(75, 65))
        if kind is Atom:
            graph.bond(a, b)
        graph.scale(1.5)
        board.layout()
        if kind is Atom:
            a.symbol = "C"
        else:
            graph.bond(a, b)
    return board


@pytest.mark.parametrize(
    "kind,name,missing",
    [
        (Atom, "update_atom", ports(Relation.LINKS)),
        (Atom, "update_atom", ports(CDXMLRoot.show_terminal_carbon_labels)),
        (Atom, "update_atom", ports(members=(Fragment,))),
        (Molecule, "update_molecule", ports(CDXMLRoot.line_width)),
        (EnergyProfile, "update_profile", ports(CDXMLRoot.margin_width)),
        (EquilibriumArrow, "_labels", ports(CDXMLRoot.caption_font)),
        (Text, "apply", ports(CDXMLRoot.caption_size)),
        (Text, "apply", ports(members=(TextRun,))),
        (Text, "apply", ports(Relation.LABELS)),
        (Text, "update_lettering", ports(CDXMLRoot.caption_face)),
    ],
    ids=[
        "logical-contacts",
        "carbon",
        "abbreviation",
        "molecule",
        "energy",
        "stack",
        "caption-size",
        "runs",
        "label-path",
        "caption-face",
    ],
)
def test_removed_helper_input_rejects_partial_edit_and_allows_retry(
    monkeypatch, kind, name, missing
):
    board = _exercise(kind, name)
    registered = definitions[kind].update
    rules = list(registered.rules)
    index = next(i for i, rule in enumerate(rules) if rule.handler.__name__ == name)
    rule = rules[index]
    d = rule.dependencies
    assert d.reads.includes(missing)
    contract = replace(d, reads=d.reads - missing, prior=d.prior - missing)
    rules[index] = replace(rule, dependencies=contract)
    changed = Update.compile(set(registered.controls), tuple(rules), registered.owned)
    original = Update.__call__

    def project(program, *args):
        return original(changed if program is registered else program, *args)

    ctx = board._session._ctx
    before = ctx.doc.to_string()
    with monkeypatch.context() as patch:
        patch.setattr(Update, "__call__", project)
        with pytest.raises(TypeError, match="undeclared projection input"):
            board.layout()
    assert ctx.doc.to_string() == before
    assert not board.to_document().validate().errors


def _rectangle():
    board = Canvas(unit="pt")
    box = board.add_page(width=240, height=180).rectangle(at=(20, 30), size=(50, 40))
    board.layout()
    ctx = board._session._ctx
    return box, ctx, ctx.native(box, Graphic)


@pytest.mark.parametrize("prior", [False, True], ids=["live", "retained"])
@pytest.mark.parametrize("writer_first", [False, True])
def test_action_sees_requested_revision_independently_of_registration_order(prior, writer_first):
    box, ctx, graphic = _rectangle()
    old = graphic.line_width
    seen = []
    field = ports(Graphic.line_width)

    def set_width(item, projection, delta):
        graphic.line_width = 2

    def read_width(item, projection, delta):
        seen.append(graphic.line_width)
        graphic.bold_width = 2 * graphic.line_width

    producer = on(set_width, Control.SIZE, depends=Dependencies(SELF, field, Effect.DRAWING))
    consumer = on(
        read_width,
        Control.SIZE,
        depends=Dependencies(
            field, ports(Graphic.bold_width), Effect.DRAWING, prior=field if prior else NONE
        ),
    )
    rules = (producer, consumer) if writer_first else (consumer, producer)
    program = Update.compile({Control.SIZE}, rules, ())
    with ctx.batch():
        program(box, ctx, Delta(Change({Control.SIZE: box.size})))
    assert graphic.line_width == 2
    assert seen == [old if prior else 2]
    assert graphic.bold_width == 2 * seen[0]


@pytest.mark.parametrize("input_kind", ["field", "member", "relation"])
def test_prior_orders_a_consumer_before_a_later_replacement(input_kind):
    output = {
        "field": ports(Graphic.line_width),
        "member": ports(members=(TextRun,)),
        "relation": ports(Relation.LABELS),
    }[input_kind]
    writer = on(lambda *_: None, Control.SIZE, depends=Dependencies(SELF, output, Effect.DRAWING))
    prior = on(
        lambda *_: None,
        Control.SIZE,
        depends=Dependencies(output, ports(Graphic.bold_width), Effect.DRAWING, prior=output),
    )
    program = Update.compile({Control.SIZE}, (writer, prior), ())
    assert program.rules == (prior, writer)


def test_impossible_prior_is_rejected_before_the_joint_target_is_published():
    field = ports(Graphic.line_width)
    target = derive(lambda *_: {"line_width": 2}, Control.SIZE, writes=(Graphic.line_width,))
    reader = on(
        lambda *_: None,
        Control.SIZE,
        depends=Dependencies(field, ports(Graphic.bold_width), Effect.DRAWING, prior=field),
    )
    with pytest.raises(TypeError, match="prior"):
        Update.compile({Control.SIZE}, (target, reader), ())


@pytest.mark.parametrize("initial", [True, False])
def test_derive_cannot_request_an_input_excluded_from_its_rule(initial):
    box, ctx, graphic = _rectangle()
    previous = graphic.line_width

    def calculate(item, context, delta):
        context.require_inputs(ports(CDXMLRoot.line_width))
        return {"line_width": context.doc.root.line_width or 1.5}

    expression = derive(calculate, Control.SIZE, writes=(Graphic.line_width,))
    program = Update.compile({Control.SIZE}, (expression,), ())
    with pytest.raises(TypeError, match="undeclared projection input"), ctx.batch():
        if initial:
            program.initial(box, ctx)
        else:
            program(box, ctx, Delta(Change({Control.SIZE: box.size})))
    assert graphic.line_width == previous


@pytest.mark.parametrize("how", ["index", "native", "walk", "derive"])
@pytest.mark.parametrize("other_page", [False, True], ids=["sibling", "other-sheet"])
def test_declaring_a_field_does_not_authorize_reading_a_different_instance(how, other_page):
    board = Canvas(unit="pt")
    first = board.add_page(width=240, height=180)
    second = board.add_page(width=240, height=180) if other_page else first
    box = first.rectangle(at=(10, 10), size=(30, 35))
    other = second.rectangle(at=(80, 20), size=(50, 35))
    other.stroke_width = 4
    board.layout()
    ctx = board._session._ctx
    before = ctx.doc.to_string()

    def read(context):
        if how == "native":
            return context.native(other, Graphic).line_width
        if how == "walk":
            return len(context.objects)
        return context.objects[other].line_width

    def assign(item, context, delta):
        graphic = context.native(item, Graphic)
        graphic.bold_width = 3
        graphic.bold_width = read(context)

    inputs = ports(Graphic.line_width, Relation.MEMBERS, Relation.PARENT)
    if how == "derive":
        rule = derive(
            lambda item, context, delta: {"bold_width": read(context)},
            Control.SIZE,
            reads=inputs,
            writes=(Graphic.bold_width,),
        )
    else:
        contract = Dependencies(inputs, ports(Graphic.bold_width), Effect.DRAWING)
        rule = on(assign, Control.SIZE, depends=contract)
    program = Update.compile({Control.SIZE}, (rule,), ())
    with pytest.raises(TypeError, match="undeclared projection input"), ctx.batch():
        program(box, ctx, Delta(Change({Control.SIZE: box.size})))
    assert ctx.doc.to_string() == before
    assert ctx.native(other, Graphic).line_width == 4


@pytest.mark.parametrize("access", ["parent", "bond", "member", "rail"])
@pytest.mark.parametrize("permitted", [False, True], ids=["missing-path", "allowed-path"])
def test_binding_reads_require_the_correct_relation(access, permitted):
    board = Canvas(unit="pt")
    page = board.add_page(width=350, height=220)
    graph = page.molecule()
    a = graph.atom("O", at=(20, 35))
    edge = graph.bond(a, graph.atom("C", at=(55, 35)))
    level = page.energy_profile(width=20).level(at=(120, 45))
    board.layout()
    ctx = board._session._ctx
    owner, path, get = {
        "parent": (a, Relation.PARENT, lambda: ctx.native(graph, Fragment)),
        "bond": (a, Relation.LINKS, lambda: ctx.native(edge, Bond)),
        "member": (graph, Relation.MEMBERS, lambda: ctx.objects[a]),
        "rail": (level, Relation.RAILS, lambda: ctx.read_rail(level).middle),
    }[access]
    expected = get()
    seen = []

    def use_source(item, context, delta):
        seen.append(get())

    contract = Dependencies(
        ports(path) if permitted else SELF, ports(Relation.RESOURCES), Effect.PAINT
    )
    program = Update.compile({Control.SIZE}, (on(use_source, Control.SIZE, depends=contract),), ())
    if permitted:
        with ctx.batch():
            program(owner, ctx, Delta(Change({Control.SIZE: 1})))
        assert seen == [expected]
    else:
        with pytest.raises(TypeError, match="undeclared projection input"), ctx.batch():
            program(owner, ctx, Delta(Change({Control.SIZE: 1})))
        assert not seen
