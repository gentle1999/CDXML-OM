"""A generated property or a relation name alone never identifies an edit target."""

from __future__ import annotations

import pytest

from cdxml_om import Annotation, Graphic, Point2D, Text, TextRun
from cdxml_om.canvas import Canvas, Rectangle
from cdxml_om.canvas.adapters.dependencies import MARKERS, SELF, Dependencies, Relation, ports
from cdxml_om.canvas.adapters.program import Update, on
from cdxml_om.canvas.adapters.protocol import _builder, definitions, place
from cdxml_om.canvas.adapters.roles import Hint
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.solve import Delta
from cdxml_om.geometry.coordinates import GeometryModel
from cdxml_om.geometry.coordinates.bindings import POSITION
from cdxml_om.geometry.effects import Effect


def _scene():
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=400, height=120)
    a = page.text("one", at=(10, 30))
    b = page.text("two", at=(70, 30))
    canvas.layout()
    return page, a, b, canvas._session._ctx


def _single(handler, writes):
    rule = on(handler, Control.COLOR, depends=Dependencies(SELF, writes, Effect.PAINT))
    return Update.compile({Control.COLOR}, (rule,), ())


@pytest.mark.parametrize(
    "path",
    ["run", "insert", "remove", "marker", "geometry", "sibling", "parts", "alias", "delegate"],
)
def test_sibling_label_cannot_be_edited_via_an_authorized_field_or_relation(path):
    _, first, second, ctx = _scene()
    own, other = ctx.native(first, Text), ctx.native(second, Text)
    snapshot = ctx.doc.to_string(), dict(ctx.logical)

    def assign(item, context, delta):
        own.color = 1
        if path == "run":
            other.runs[0].color = 1
        elif path == "insert":
            other.runs.create(content="!")
        elif path == "remove":
            other.runs.remove(other.runs[0])
        elif path == "marker":
            context.relations.remember(other, Hint.ZOOM, "5.0")
        elif path == "geometry":
            other.geometry.position = (11, 18)
        elif path == "sibling":
            target = GeometryModel()
            target.set(other, POSITION, Point2D(11, 18))
            context.doc.__cdxml_project_geometry__(target, writes=(POSITION,))
        elif path == "parts":
            context.doc.__cdxml_project_parts__(POSITION, ((other, Point2D(11, 18)),))
        elif path == "alias":
            context.alias(first, other.runs[0])
        else:
            with context.projecting(ports(Text.color)):
                other.color = 1

    update = _single(
        assign,
        MARKERS | ports(Text.color, POSITION, Relation.LABELS, members=(TextRun,)),
    )
    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch():
        update(first, ctx, Delta(Change({Control.COLOR: 0})))
    assert (ctx.doc.to_string(), ctx.logical) == snapshot
    assert not ctx.doc.validate().errors


def test_authorizing_a_parent_marker_does_not_grant_its_other_labels():
    _, first, second, ctx = _scene()
    before = ctx.doc.to_string()

    def change_sibling(item, context, delta):
        context.native(second, Text).runs[0].color = 1

    writes = MARKERS | ports(Relation.PARENT, Relation.LABELS, Text.color)
    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch():
        _single(change_sibling, writes)(first, ctx, Delta(Change({Control.COLOR: 0})))
    assert ctx.doc.to_string() == before


@pytest.mark.parametrize("path", ["root", "parent", "existing", "logical"])
def test_creation_is_limited_to_the_registered_type_and_logical_container(path):
    surface, first, _, ctx = _scene()
    other = surface.group(at=(5, 5))
    box = surface.rectangle(at=(15, 15), size=(20, 40))
    sibling = other.rectangle(at=(5, 5), size=(15, 30))
    parent = ctx.container(surface)
    original = ctx.doc.to_string()

    def create(item, context, host):
        if path == "root":
            host.texts.create()
        elif path == "existing":
            context.native(first, Text).color = 1
        else:
            context.bind(sibling, host.graphics.create())

    def attempt(item, context, delta):
        if path == "parent":
            place(box, context, ctx.objects[first])
        else:
            _builder(create, definitions[Rectangle].sources)(box, context, parent)

    update = _single(attempt, ports(Relation.MEMBERS))
    with pytest.raises(TypeError, match="undeclared projection"), ctx.batch():
        update(surface, ctx, Delta(Change({Control.COLOR: 0})))
    assert ctx.doc.to_string() == original
    assert sibling not in ctx.objects and box not in ctx.objects


def test_a_factory_cannot_leave_an_unbound_drawing_member():
    surface, _, _, ctx = _scene()
    box = surface.rectangle(at=(15, 15), size=(20, 40))
    before = ctx.doc.to_string()

    def create(item, context, parent):
        parent.graphics.create()

    with pytest.raises(TypeError, match="primary target"), ctx.batch():
        _builder(create, definitions[Rectangle].sources)(box, ctx, ctx.container(surface))
    assert ctx.doc.to_string() == before and box not in ctx.objects


@pytest.mark.parametrize("output", [ports(members=(Annotation,)), ports(Relation.MARKERS)])
def test_marker_and_member_producers_order_independently_of_registration(output):
    def action(*args):
        raise AssertionError("compilation cannot evaluate an action")

    read = on(
        action,
        Control.COLOR,
        depends=Dependencies(output, ports(Graphic.color), Effect.PAINT),
    )
    write = on(action, Control.COLOR, depends=Dependencies(SELF, output, Effect.METADATA))
    assert Update.compile({Control.COLOR}, (read, write), ()).rules == (write, read)


def test_mutual_dependency_requires_an_explicit_prior_read():
    a, b = ports(Relation.LABELS), ports(Relation.ATTACHMENT)

    def rule(dependencies):
        return on(lambda *_: None, Control.COLOR, depends=dependencies)

    one = rule(Dependencies(a, b, Effect.METADATA))
    other = rule(Dependencies(b, a, Effect.METADATA))
    with pytest.raises(TypeError, match="cyclic"):
        Update.compile({Control.COLOR}, (one, other), ())
    with pytest.raises(TypeError, match="read contract"):
        Dependencies(a, b, Effect.METADATA, prior=b)
    old = rule(Dependencies(b, a, Effect.METADATA, prior=b))
    assert Update.compile({Control.COLOR}, (one, old), ()).rules == (old, one)
