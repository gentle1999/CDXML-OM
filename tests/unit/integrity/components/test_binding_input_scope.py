"""Logical bindings and coordinate helpers use the selected component's declared paths."""

import pytest
from tests.unit.integrity.components.test_native_input_scope import _board, _update

from cdxml_om import Bond, Graphic, Text, TextRun
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.dependencies import NONE, SELF, Relation, ports
from cdxml_om.canvas.adapters.inputs import VISIBLE_LINKS
from cdxml_om.geometry.visibility import visible


@pytest.mark.parametrize(
    "channel",
    [
        "objects",
        "reverse",
        "frame",
        "zoom",
        "angle",
        "point",
        "local",
        "target",
        "resolve",
        "additions",
        "iterator",
        "rewrite",
    ],
)
def test_prior_projection_views_cannot_bypass_the_current_owner(channel):
    board = Canvas(unit="pt")
    page = board.add_page(width=250, height=160)
    second = board.add_page(width=190, height=120)
    first = page.rectangle(at=(10, 10), size=(60, 30))
    other = second.rectangle(at=(25, 45), size=(35, 45))
    other.scale(1.5)
    board.layout()
    ctx = board._session._ctx
    native = ctx.native(other, Graphic)
    forward, reverse, frames = ctx.objects, ctx.logical, ctx.frames
    objects = iter(forward)
    expected = next(iter(forward))
    target = ctx.target(native)
    before = ctx.doc.to_string()
    seen = []

    def read(item, context, delta):
        context.native(item, Graphic).bold_width = 3
        if channel == "objects":
            seen.append(forward[other])
        elif channel == "reverse":
            seen.append(reverse.get(native))
        elif channel == "frame":
            seen.append(frames.get(second))
        elif channel == "zoom":
            seen.append(context.zoom(other))
        elif channel == "angle":
            seen.append(context.angle(other))
        elif channel == "point":
            seen.append(context.point(other, (1, 1)))
        elif channel == "local":
            seen.append(context.local(other, (1, 1)))
        elif channel == "target":
            seen.append(context.target(native))
        elif channel == "resolve":
            seen.append(context.resolve(target))
        elif channel == "additions":
            seen.append(context.added_on(second))
        elif channel == "iterator":
            seen.append(next(objects))
        else:
            frames[second] = frames[page]

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, first, read, ports(Relation.MEMBERS, Relation.PARENT))
    assert not seen and ctx.doc.to_string() == before
    assert next(objects) is expected
    assert forward[other] is native and reverse[native] is other
    assert frames[page] != frames[second]


@pytest.mark.parametrize("channel", ["rail", "half", "route", "caption"])
def test_retained_part_tables_require_their_relation_even_for_the_owner(channel):
    board = Canvas(unit="pt")
    page = board.add_page(width=350, height=240)
    profile = page.energy_profile(at=(20, 60), width=20)
    level = profile.level(at=(10, 0))
    profile.path(level, profile.level(at=(100, 15)))
    arrow = page.equilibrium_arrow(at=(75, 155), length=40)
    arrow.label("x")
    board.layout()
    ctx = board._session._ctx
    route = profile.paths[0]
    rails, halves, routes = ctx.rails, ctx.halves, ctx.routes
    owner, relation, read = {
        "rail": (level, Relation.RAILS, lambda: rails[level]),
        "half": (level, Relation.RAILS, lambda: halves[level]),
        "route": (profile, Relation.LINKS, lambda: routes[route]),
        "caption": (arrow, Relation.LABELS, lambda: ctx.read_captions(arrow)),
    }[channel]
    expected = read()
    part = expected[0] if channel != "caption" else None
    target = ctx.target(part) if part is not None else None
    with ctx.batch(), ctx.projecting(NONE, item=owner, reads=SELF):
        with pytest.raises(TypeError, match="undeclared projection input"):
            read()
        if part is not None:
            assert target is not None and target.address is not None
            with pytest.raises(TypeError, match="undeclared projection input relation"):
                ctx.target(part)
            with pytest.raises(TypeError, match="undeclared projection input relation"):
                ctx.resolve(target)
    with ctx.batch(), ctx.projecting(NONE, item=owner, reads=ports(relation)):
        assert read() == expected
        if part is not None:
            assert ctx.resolve(target) is part and ctx.target(part) == target


def test_scope_restores_views_and_keeps_write_only_label_outputs_available():
    ctx, _, _, label, _ = _board()
    owner = ctx.native(label, Text)
    run = owner.runs[0]
    outputs = ports(Relation.LABELS, TextRun.color, members=(TextRun,))
    with ctx.batch(), ctx.projecting(outputs, item=label, reads=SELF):
        with pytest.raises(TypeError, match="undeclared projection input"):
            _ = run.color
        run.color = 1
        assert run.color == 1
    assert run.color == 1


def test_declared_contacts_expose_only_incident_endpoint_coordinates():
    board = Canvas(unit="pt")
    page = board.add_page(width=320, height=180)
    molecule = page.molecule()
    owner = molecule.atom("O", at=(25, 30))
    neighbor = molecule.atom("C", at=(60, 30))
    remote = molecule.atom("N", at=(90, 30))
    molecule.bond(owner, neighbor)
    molecule.bond(neighbor, remote)
    board.layout()
    ctx = board._session._ctx
    expected = ctx.point(neighbor, neighbor.world.origin)

    with ctx.batch(), ctx.projecting(NONE, item=owner, reads=ports(Relation.LINKS)):
        assert ctx.point(neighbor, neighbor.world.origin) == expected
        with pytest.raises(TypeError, match="undeclared projection input"):
            ctx.point(remote, remote.world.origin)
        with pytest.raises(TypeError, match="undeclared projection input"):
            ctx.zoom(neighbor)


@pytest.mark.parametrize("axes", ["page_space", "local_space", "parent_space"])
def test_coordinate_spaces_require_geometry_and_the_selected_owner(axes):
    ctx, first, second, _, _ = _board()
    own, other = ctx.native(first, Graphic).geometry, ctx.native(second, Graphic).geometry
    expected = getattr(own, axes)
    with ctx.batch(), ctx.projecting(NONE, item=first, reads=SELF):
        with pytest.raises(TypeError, match="undeclared projection input geometry"):
            getattr(own, axes)
    with ctx.batch(), ctx.projecting(NONE, item=first, reads=ports(Relation.GEOMETRY)):
        assert getattr(own, axes) == expected
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            getattr(other, axes)


def test_sheet_navigation_for_a_geometry_write_does_not_grant_page_fields():
    board = Canvas(unit="pt")
    page = board.add_page(width=250, height=160)
    second = board.add_page(width=190, height=120)
    item = page.group().line(start=(20, 20), end=(65, 45))
    board.layout()
    ctx = board._session._ctx
    native = ctx.native(item, Graphic)
    other_page = ctx.objects[second]
    group = native.parent
    sheet = group.parent
    with ctx.batch(), ctx.projecting(NONE, item=item, reads=ports(Graphic.id)):
        assert native.parent is group and group.parent is sheet and sheet.parent is ctx.doc.root
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            _ = sheet.id
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            _ = other_page.parent


@pytest.mark.parametrize("foreign", [False, True])
def test_replacement_visibility_walks_both_sheets_without_releasing_other_fields(foreign):
    board = Canvas(unit="pt")
    page = board.add_page(width=300, height=200)
    second = board.add_page(width=300, height=200)
    molecule = page.molecule()
    owner = molecule.atom("C", at=(20, 30))
    link = molecule.bond(owner, molecule.atom("O", at=(50, 30)))
    alt = (second if foreign else page).group().rectangle(at=(20, 45), size=(60, 15))
    board.layout()
    ctx = board._session._ctx
    edge, replacement = ctx.native(link, Bond), ctx.native(alt, Graphic)
    edge.superseded_by = replacement
    assert visible(edge) is foreign

    inputs = VISIBLE_LINKS | ports(Graphic.line_width)
    with ctx.batch(), ctx.projecting(NONE, item=owner, reads=inputs):
        assert visible(edge) is foreign
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            _ = replacement.line_width
        if foreign:
            with pytest.raises(TypeError, match="undeclared projection input owner"):
                _ = replacement.visible
        else:
            assert replacement.visible
