"""Check read contracts across recognition, construction and deferred rule evaluation."""

from dataclasses import replace

import pytest

from cdxml_om import CDXMLDocument, Graphic
from cdxml_om.canvas import Canvas, Page, Rectangle
from cdxml_om.canvas.adapters import protocol, recovery
from cdxml_om.canvas.adapters.dependencies import NONE, SELF, Relation, ports
from cdxml_om.canvas.adapters.program import Update, derive, distribute
from cdxml_om.canvas.adapters.protocol import _builder, definitions
from cdxml_om.canvas.adapters.roles import Hint
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.solve import Delta
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.effects import Effect


def _source():
    board = Canvas(unit="pt")
    page = board.add_page(width=320, height=160)
    first = page.rectangle(at=(20, 30), size=(90, 35))
    page.rectangle(at=(120, 30), size=(60, 40))
    board.layout()
    return board, page, first


def _replace_reader(patch, probe):
    candidates = protocol._readers[Graphic]
    patch.setitem(
        protocol._readers,
        Graphic,
        [
            (kind, replace(reader, read=probe) if kind is Rectangle else reader)
            for kind, reader in candidates
        ],
    )
    return next(reader.read for kind, reader in candidates if kind is Rectangle)


@pytest.mark.parametrize("channel", ["unbound", "declined", "decode-error", "page"])
def test_adapters_must_finish_import_with_one_consistent_binding(monkeypatch, channel):
    board, _, _ = _source()
    source = board.to_cdxml()

    def probe(native, ctx, parent):
        item = Rectangle(parent, (1, 2), (5, 7), 0, False, "black")
        if channel == "unbound":
            return item
        ctx.bind(item, native)
        if channel == "decode-error":
            raise CodecError("rejected after binding")
        return None

    if channel == "page":
        header = replace(protocol.page_header(), read=lambda native, ctx, units: Page(units, 10, 5))
        monkeypatch.setattr(recovery, "page_header", lambda: header)
    else:
        _replace_reader(monkeypatch, probe)
    with pytest.raises(TypeError, match="did not bind its source|partial binding"):
        Canvas.from_string(source)


@pytest.mark.parametrize("channel", ["field", "member", "marker", "geometry", "identity"])
@pytest.mark.parametrize("start", ["document", "xml"])
def test_import_codec_cannot_modify_the_retained_source(monkeypatch, channel, start):
    board, _, _ = _source()
    source = board.to_cdxml()
    doc = CDXMLDocument.from_string(source)

    def probe(native, ctx, parent):
        if channel == "field":
            native.bold_width = 4.3
        elif channel == "member":
            native.annotations.create(keyword="probe", content="x")
        elif channel == "marker":
            ctx.relations.remember(native, Hint.TURN, "10")
        elif channel == "geometry":
            native.geometry.translate(3, 5)
        else:
            ctx.doc.rename_id(native, 900 + native.id)
        return original(native, ctx, parent)

    with monkeypatch.context() as patch:
        original = _replace_reader(patch, probe)
        with pytest.raises(TypeError, match="undeclared projection"):
            if start == "document":
                Canvas.from_document(doc)
            else:
                Canvas.from_string(source)
    assert doc.to_string() == source
    assert Canvas.from_document(doc).to_cdxml() == source


@pytest.mark.parametrize("channel", ["handle", "binding", "lookup", "resources", "root", "nested"])
def test_factory_needs_declared_inputs_even_after_creating_its_own_targets(channel):
    board, page, first = _source()
    ctx = board._session._ctx
    foreign = ctx.native(first, Graphic)
    key = foreign.id
    before = ctx.doc.to_string()
    new = page.rectangle(at=(50, 85), size=(75, 27))

    def probe(item, context, parent):
        own = context.bind(item, parent.graphics.create(line_width=2.1))
        assert own.line_width == 2.1
        if channel == "handle":
            _ = foreign.line_width
        elif channel == "binding":
            _ = context.objects[first]
        elif channel == "lookup":
            _ = context.doc.get(key).line_width
        elif channel == "resources":
            _ = len(context.doc.colors)
        elif channel == "root":
            _ = context.doc.root.line_width
        else:
            with context.projecting(NONE, item=item, reads=ports(Relation.PARENT)):
                _ = context.objects[page]

    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch(watch=False):
        _builder(probe, definitions[Rectangle].sources)(new, ctx, ctx.container(page))
    assert new not in ctx.objects and ctx.doc.to_string() == before
    assert board.layout().to_document().validate().is_valid


@pytest.mark.parametrize("phase", ["initial", "revision"])
@pytest.mark.parametrize("channel", ["deferred-read", "deferred-write"])
def test_lazy_output_fields_are_materialized_inside_the_read_only_scope(phase, channel):
    board, page, first = _source()
    ctx = board._session._ctx
    foreign = ctx.native(page.children[1], Graphic)
    before = ctx.doc.to_string()

    class Fields(dict):
        def items(self):
            if channel == "deferred-read":
                _ = foreign.line_width
            else:
                foreign.bold_width = 2.7
            yield "bold_width", 3.0

    clause = derive(lambda *_: Fields(), Control.COLOR, writes=(Graphic.bold_width,))
    program = Update.compile({Control.COLOR}, (clause,), ())
    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch():
        if phase == "initial":
            program.initial(first, ctx)
        else:
            program(first, ctx, Delta(Change({Control.COLOR: first.color})))
    assert ctx.doc.to_string() == before


def test_lazy_part_calculation_cannot_assign_a_value_through_the_enclosing_action():
    board, _, first = _source()
    ctx = board._session._ctx
    own = ctx.native(first, Graphic)
    before = ctx.doc.to_string()

    class Parts(tuple):
        def __iter__(self):
            own.bounding_box = BoundingBox(15, 35, 75, 70)
            return super().__iter__()

    def parts(*args):
        return Parts(((own, BoundingBox(20, 30, 80, 65)),))

    clause = distribute(parts, Control.SIZE, writes=BOX, reads=SELF, effects=Effect.FRAME)
    program = Update.compile({Control.SIZE}, (clause,), ())
    with pytest.raises(TypeError, match="undeclared projection output"), ctx.batch():
        program(first, ctx, Delta(Change({Control.SIZE: first.size})))
    assert ctx.doc.to_string() == before


@pytest.mark.parametrize("attempt", ["slot", "label"])
def test_reading_pending_object_tags_cannot_discard_a_surface_member(attempt):
    board = Canvas.from_string(
        '<CDXML><page id="1"><objecttag Name="L"><t p="2 4"><s>A</s></t></objecttag></page></CDXML>'
    )
    ctx = board._session._ctx
    page = board.pages[0]
    (tag,) = page.decorations
    assert tag.slot == 0
    with ctx.batch():
        ctx.register_tag(page, tag.slot, tag)
        with ctx.projecting(NONE, item=page, reads=ports(Relation.MEMBERS)):
            slots = ctx.tag_slots(page)
            with pytest.raises(TypeError):
                if attempt == "slot":
                    del slots[0]
                else:
                    del slots[0][0]
            assert tuple(ctx.tag_slots(page)[0]) == (tag,)
    assert board.to_document().validate().is_valid
