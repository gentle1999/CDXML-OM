"""Exercise the compiled callback with pre-bound native objects and live collections."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cdxml_om import Bond, CDXMLRoot, Graphic, Text, TextRun
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.dependencies import NONE, SELF, Dependencies, Relation, ports
from cdxml_om.canvas.adapters.program import Update, derive, on
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.chemistry import BondSpec, ProfileStroke, TypeStyle
from cdxml_om.canvas.pens import DEFAULT_PEN
from cdxml_om.canvas.solve import Delta
from cdxml_om.canvas.style import RGB
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.effects import Effect


def _board():
    board = Canvas(unit="pt")
    page = board.add_page(width=360, height=280)
    a = page.rectangle(at=(10, 10), size=(60, 30))
    b = page.rectangle(at=(25, 45), size=(35, 45))
    label = page.text("A", at=(45, 75))
    label2 = page.text("B", at=(135, 35))
    board.layout()
    return board._session._ctx, a, b, label, label2


def _update(ctx, item, handler, reads):
    d = Dependencies(reads, ports(Graphic.bold_width), Effect.DRAWING)
    program = Update.compile({Control.SIZE}, (on(handler, Control.SIZE, depends=d),), ())
    with ctx.batch():
        program(item, ctx, Delta(Change({Control.SIZE: item.size})))


@pytest.mark.parametrize(
    "channel",
    ["captured", "get", "context", "explicit", "default", "geometry", "geometry-owner"],
)
@pytest.mark.parametrize("phase", ["initial", "calculate", "action"])
def test_typed_native_inputs_reject_a_missing_field_or_wrong_owner(channel, phase):
    ctx, first, second, _, _ = _board()
    own = ctx.native(first, Graphic)
    other = ctx.native(second, Graphic)
    other_id = other.id
    saved = ctx.doc.to_string()
    reads = SELF
    if channel in ("captured", "get"):
        reads = ports(Graphic.line_width)
    elif channel == "geometry-owner":
        reads = ports(Relation.GEOMETRY)

    def apply(item, context, delta):
        if phase == "action":
            own.bold_width = 3.1
            # The write and its own readback do not authorize another field.
            assert own.bold_width == 3.1
        if channel == "captured":
            _ = other.line_width
        if channel == "get":
            _ = context.doc.get(other_id).line_width
        if channel == "context":
            _ = context.native(item, Graphic).line_width
        if channel == "explicit":
            _ = own.is_explicit(Graphic.line_width)
        if channel == "default":
            _ = context.doc.root.line_width
        if channel == "geometry":
            _ = own.geometry.bounds
        if channel == "geometry-owner":
            _ = other.geometry.position
        return {"bold_width": 3.5}

    with pytest.raises(TypeError, match="undeclared projection input"):
        if phase == "action":
            _update(ctx, first, apply, reads)
        else:
            rule = derive(apply, Control.SIZE, reads=reads, writes=(Graphic.bold_width,))
            program = Update.compile({Control.SIZE}, (rule,), ())
            with ctx.batch():
                if phase == "initial":
                    program.initial(first, ctx)
                else:
                    program(first, ctx, Delta(Change({Control.SIZE: first.size})))
    assert ctx.doc.to_string() == saved
    assert own.line_width == other.line_width


@pytest.mark.parametrize("channel", ["cached", "run", "family", "geometry"])
@pytest.mark.parametrize("owner", ["own", "other", "missing"])
def test_input_checks_follow_the_actual_member_and_resource(channel, owner):
    ctx, _, _, first, second = _board()
    label = ctx.native(second if owner == "other" else first, Text)
    rows, run = label.runs, label.runs[0]
    fields = ports(
        Relation.LABELS,
        Relation.GEOMETRY,
        TextRun.content,
        TextRun.font_id,
        members=(TextRun,),
    )
    seen = []

    def consume(item, context, delta):
        if channel == "cached":
            seen.append(len(rows))
        elif channel == "run":
            seen.append(run.content)
        elif channel == "family":
            seen.append(run.font_resource)
        else:
            seen.append(label.geometry.bounds)

    if owner == "own":
        _update(ctx, first, consume, fields)
        assert len(seen) == 1 and seen[0] is not None
    else:
        with pytest.raises(TypeError, match="undeclared projection input"):
            _update(ctx, first, consume, SELF if owner == "missing" else fields)
        assert not seen


def test_success_failure_and_nested_construction_restore_the_callers_read_scope():
    ctx, first, second, _, _ = _board()
    own = ctx.native(first, Graphic)
    foreign = ctx.native(second, Graphic)
    saved = ctx.doc.to_string()
    seen = []

    def apply(item, context, delta):
        own.bold_width = 2.5
        seen.append(own.geometry.bounds)
        with pytest.raises(TypeError, match="undeclared projection input"):
            _ = foreign.geometry.bounds
        with context.doc.__cdxml_constructing__():
            with pytest.raises(TypeError, match="undeclared projection input"):
                _ = context.doc.root.bold_width
        _ = context.doc.root.bold_width

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, first, apply, ports(Relation.GEOMETRY))
    assert seen == [own.geometry.bounds]
    assert ctx.doc.to_string() == saved

    def retry(item, context, delta):
        own.bold_width = context.doc.root.bold_width or 1.5

    _update(ctx, first, retry, ports(CDXMLRoot.bold_width))
    assert own.bold_width == (ctx.doc.root.bold_width or 1.5)


@pytest.mark.parametrize(
    "channel",
    [
        "element",
        "attributes",
        "mixed",
        "text",
        "children",
        "find",
        "document",
        "svg",
        "file",
        "control",
        "nested",
    ],
)
def test_raw_and_nested_access_cannot_expand_a_rule_scope(channel, tmp_path):
    ctx, first, second, label, _ = _board()
    own = ctx.native(first, Graphic)
    foreign = ctx.native(label, Text)
    saved = ctx.doc.to_string()
    dest = tmp_path / "leak.cdxml"

    def apply(item, context, delta):
        if channel == "element":
            _ = own.raw_element
        elif channel == "attributes":
            _ = own.raw_attributes
        elif channel == "text":
            _ = foreign.plain_text
        elif channel == "mixed":
            own.has_extra_data()
        elif channel == "children":
            tuple(own.iter_children())
        elif channel == "find":
            context.doc.find(Graphic)
        elif channel == "document":
            context.doc.to_string()
        elif channel == "svg":
            context.doc.to_svg()
        elif channel == "file":
            context.doc.to_file(dest)
        elif channel == "control":
            context.doc.__cdxml_input__(own, BOX.property_id)
        else:
            with context.projecting(NONE, item=second, reads=ports(Graphic.line_width)):
                _ = context.native(second, Graphic).line_width

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, first, apply, SELF)
    assert ctx.doc.to_string() == saved
    assert not dest.exists()


@pytest.mark.parametrize("kind", ["bond", "path", "caption"])
@pytest.mark.parametrize("imported", [False, True])
def test_real_composite_validation_needs_its_declared_inputs(kind, imported):
    board = Canvas(unit="pt")
    page = board.add_page(width=360, height=280)
    if kind == "bond":
        item = page.molecule(at=(30, 30))
        item.bond(item.atom("N", at=(0, 0)), item.atom("C", at=(20, 5)))
        missing = ports(Bond.begin)
    elif kind == "path":
        item = page.energy_profile(width=30, at=(75, 55))
        item.path(item.level(at=(0, 0)), item.level(at=(45, 0)))
        missing = ports(Relation.RAILS)
    else:
        item = page.equilibrium_arrow(at=(180, 110), length=45)
        item.label("aq.")
        missing = ports(Relation.LABELS)
    if imported:
        data = board.to_cdxml()
        address = board.object_id(item)
        board = Canvas.from_string(data, unit="pt")
        item = board.get(address)
    board.layout()
    ctx = board._session._ctx
    program = definitions[type(item)].update
    (owned,) = program.owned
    incomplete = replace(program, owned=(replace(owned, reads=owned.reads - missing),))
    saved = ctx.doc.to_string()

    with pytest.raises(TypeError, match="undeclared projection input"):
        incomplete.verify(item, ctx)
    program.verify(item, ctx)
    assert saved == ctx.doc.to_string()


@pytest.mark.parametrize("resource", ["font", "color", "font table", "color table"])
@pytest.mark.parametrize("warm", [False, True])
def test_projection_resource_reads_do_not_depend_on_the_cache(resource, warm):
    ctx, first, _, _, _ = _board()
    ink = RGB(52, 126, 149)
    if warm:
        ctx.font("Courier")
        ctx.color(ink)
    saved = ctx.doc.to_string()
    with pytest.raises(TypeError, match="undeclared projection input"):
        with ctx.batch(), ctx.projecting(ports(Relation.RESOURCES), item=first, reads=SELF):
            if resource == "font":
                ctx.font("Courier")
            elif resource == "color":
                ctx.color(ink)
            elif resource == "font table":
                _ = ctx.doc.font_table
            else:
                _ = ctx.doc.color_table
    assert ctx.doc.to_string() == saved


@pytest.mark.parametrize(
    "owner,missing",
    [
        (20, ports(Relation.RAILS)),
        (20, ports(Relation.MEMBERS)),
        (30, ports(Relation.MARKERS)),
    ],
)
def test_preserving_an_inferred_origin_needs_its_own_input_contract(owner, missing):
    board = Canvas.from_string(
        '<CDXML><page id="90" Width="600" Height="450"><group id="30"><fragment id="20">'
        '<n id="1" p="20 40"/><n id="2" p="40 40"/><n id="3" p="60 40"/>'
        '<n id="4" p="150 100"/><n id="5" p="170 100"/><n id="6" p="190 100"/>'
        '<b id="12" B="3" E="2" Display="Bold"/><b id="11" B="2" E="1" Display="Bold"/>'
        '<b id="15" B="4" E="3"/><b id="14" B="6" E="5" Display="Bold"/>'
        '<b id="13" B="5" E="4" Display="Bold"/></fragment></group></page></CDXML>',
        unit="pt",
    )
    item = board.get(owner)
    anchor = definitions[type(item)].anchor
    ctx = board._session._ctx
    saved = ctx.doc.to_string()
    with pytest.raises(TypeError, match="undeclared projection input"):
        with ctx.batch():
            replace(anchor, reads=anchor.reads - missing)(item, ctx)
    assert ctx.doc.to_string() == saved
    board.get(2).translate(4, 3)
    assert board.layout().to_document().validate().errors == ()


@pytest.mark.parametrize("warm", [False, True])
def test_appending_a_styled_route_resolves_its_declared_typeface(warm):
    board = Canvas(unit="pt")
    page = board.add_page(width=610, height=330)
    profile = page.energy_profile(width=35, at=(100, 120))
    left, right = profile.level(at=(0, 0)), profile.level(at=(105, 43))
    if warm:
        board.layout()
    style = BondSpec(label=TypeStyle(font="Courier"))
    profile.path_from_segments(
        (left, right), "red", (DEFAULT_PEN,), segments=(ProfileStroke(4, 5, style),)
    )
    reopened = Canvas.from_string(board.to_cdxml())
    for layout in (board.layout(), board.rebuild(), reopened.rebuild()):
        doc = layout.to_document()
        assert not doc.validate().errors
        (link,) = [bond for bond in doc.find(Bond) if bond.label_font is not None]
        assert link.label_font_resource.name == "Courier"
