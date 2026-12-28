"""Frames, memberships and the retained native component fallback."""

from __future__ import annotations

from collections.abc import Iterator
from typing import get_args

from cdxml_om._generated.models import AltGroup, Graphic
from cdxml_om._generated.models import Bond as NativeBond
from cdxml_om._generated.models import Group as NativeGroup
from cdxml_om._generated.models import Page as Sheet
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.coordinates import Role
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations import Composition, Selection
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.pens import PenTarget
from cdxml_om.geometry.page.measure import paper_frame
from cdxml_om.geometry.visibility import Representable

from ..appearance import Paper
from ..changes import Control
from ..coordinates import ORIGIN, Space, Unit, Units
from ..drawing import Component, Group, Item, Page, Surface
from ..structure import Molecule
from . import frames, reactions
from .appearance import cm, configure, page_settings
from .context import Container, Delta, Projection, pt, xy
from .dependencies import AXES, FONT_LOOKUP, MARKERS, SELF, Dependencies, Relation, ports
from .graph.links import scale_bond
from .illustrations import charge_driver, stage_tags
from .illustrations import place as place_component
from .inputs import PEN_DEFAULTS
from .program import Rule
from .protocol import Anchor, Header, Motion, Priority, define, on, place, reads
from .readers import optional
from .roles import Hint, Host, has_hint, local_axes, restore


def _frame(sheet: Sheet) -> BoundingBox:
    if box := optional(lambda: sheet.bounding_box):
        if box.right > box.left and box.bottom > box.top:
            return box
    # Neither the content crop nor an outlying object defines the sheet origin.
    width = optional(lambda: sheet.width)
    height = optional(lambda: sheet.height)
    if width is None or width <= 0:
        width = Unit.CM.convert(21, Unit.PT)
    if height is None or height <= 0:
        height = Unit.CM.convert(29.7, Unit.PT)
    return BoundingBox(0.0, 0.0, width, height)


def read_page(native: Sheet, ctx: Projection, units: Units) -> Page:
    bounds = _frame(native)
    width = optional(lambda: native.width)
    height = optional(lambda: native.height)
    page = Page(
        units,
        Unit.PT.convert(bounds.right - bounds.left, units.unit),
        Unit.PT.convert(bounds.bottom - bounds.top, units.unit),
        origin_cm=(Unit.PT.convert(bounds.left, Unit.CM), Unit.PT.convert(bounds.top, Unit.CM)),
        settings=page_settings(native),
        paper=Paper(
            framed=native.is_explicit(Sheet.bounding_box),
            width_cm=cm(width) if width is not None else None,
            height_cm=cm(height) if height is not None else None,
        ),
    )
    ctx.frames[page] = bounds
    ctx.bind(page, native)
    return page


def read_group(native: NativeGroup, ctx: Projection, parent: Surface) -> Group:
    if pose := local_axes(native, parent):
        group = Group(parent, ORIGIN)
        restore(group, pose)
    else:
        point = optional(lambda: native.geometry.position)
        at = ctx.local(parent, (point.x, point.y)) if point else ORIGIN
        group = Group(parent, at)
    ctx.bind(group, native)
    return group


def read_component(
    native: Representable | AltGroup, ctx: Projection, parent: Space
) -> Component | None:
    if isinstance(native, Graphic) and isinstance(parent, Molecule):
        if (atom := charge_driver(ctx, native)) and atom.molecule is parent:
            parent = atom
    selection = Selection((native,), ctx.doc.__cdxml_drawing__(native))
    try:
        Composition.check_target(selection, native)
    except MutationError:
        return None
    controls = controls_for(native)
    # A saved envelope can locate a broken drawing for inspection even when
    # no driver will move that envelope. A partial shaft has this problem
    # despite its one remaining endpoint being independently editable.
    if (
        controls.box_role(selection.coords.present) is Role.BOUNDS
        and controls.anchor(selection) is None
        and (isinstance(native, AltGroup) or selection.page(native).inspect(native) is None)
    ):
        return None
    if point := selection.pivot():
        if pose := local_axes(native, parent):
            part = Component(parent, ORIGIN, type(native).__name__)
            restore(part, pose)
        else:
            part = Component(parent, ctx.local(parent, (point.x, point.y)), type(native).__name__)
        ctx.bind(part, native)
        return part
    return None


def contents(ctx: Projection, parent: Container, source: Surface, start: int = 0) -> None:
    slots = ctx.tag_slots(source)
    items = source.additions(start)
    for index, item in enumerate(items, start):
        if slots and index in slots:
            stage_tags(ctx, parent, slots[index])
        place(item, ctx, parent)
    if slots and (end := start + len(items)) in slots:
        stage_tags(ctx, parent, slots[end])


def sheet(ctx: Projection, source: Page, single: bool) -> None:
    w, h = xy(source.size_cm)
    x, y = xy(source.origin_cm)
    box = ctx.frames[source] = BoundingBox(x, y, x + w, y + h)
    style = source.units.presentation
    if single and (style is None or style.paper):
        ctx.doc.root.bounding_box = box
    elif len(ctx.doc.pages) == 1:
        first = ctx.doc.pages[0]
        if paper_frame(first, ctx.doc.root.bounding_box, first.bounding_box):
            ctx.doc.root.bounding_box = None
    # A working area is useful even with no paper dimensions. In that case
    # automatic framing must still fit the ink, including on an empty sheet.
    paper = source.paper
    native = ctx.bind(
        source,
        ctx.doc.pages.create(
            bounding_box=box if paper.framed else None,
            width=pt(paper.width_cm) if paper.width_cm is not None else None,
            height=pt(paper.height_cm) if paper.height_cm is not None else None,
        ),
    )
    configure(ctx, native, source.settings)


def group(item: Group, ctx: Projection, parent: Container) -> None:
    native = ctx.bind(item, parent.groups.create())
    contents(ctx, native, item)
    reactions.create(ctx, item, native)


def group_children(item: Group) -> tuple[Item, ...]:
    return item.children


def surface_pens(item: Group, ctx: Projection) -> Iterator[PenTarget]:
    zoom = item.world.zoom
    for bond in item.bonds:
        yield scale_bond(ctx.native(bond, NativeBond), zoom, bond.pen)


def update_surface(item: Surface, ctx: Projection, delta: Delta) -> None:
    if Control.CHILDREN in delta.change:
        if delta.initial and isinstance(item, Page):
            for tag in item.decorations:
                if tag.slot is not None and isinstance(tag.parent, Surface):
                    ctx.register_tag(tag.parent, tag.slot, tag)
        start = delta.change.start(Control.CHILDREN, 0)
        parent = ctx.container(item)
        with ctx.doc.__cdxml_constructing__(None if delta.initial else parent):
            contents(ctx, parent, item, start)
            reactions.refresh_pluses(ctx, item)


def update_driver(item: Component, ctx: Projection, _delta: Delta) -> None:
    driver = item.authored_driver
    if driver is not None:
        owner, target = ctx.objects[item], ctx.objects.get(driver)
        if target is None:
            raise ValueError("add the followed component to its drawing surface before layout")
        assert isinstance(owner, Host) and isinstance(target, Host)
        ctx.relations.follow(owner, target)


def update_attachment(item: Component, ctx: Projection, delta: Delta) -> None:
    """The joint motion already places the symbol in its storage frame."""
    owner = ctx.objects[item]
    assert isinstance(owner, Host)
    if item.authored_driver is not None or has_hint(owner, Hint.AXES):
        ctx.relations.update_axes(owner, item)


_FOLLOW = Dependencies(
    SELF | MARKERS | ports(Relation.DRIVER, Graphic.id),
    MARKERS,
    Effect.METADATA,
    prior=MARKERS,
)
_PLACEMENT = Dependencies(
    SELF | MARKERS,
    MARKERS,
    Effect.ATTACHMENT | Effect.FRAME,
    prior=MARKERS,
)


header = Header(sheet, read_page)
define(
    Page,
    on(update_surface, Control.CHILDREN, depends=reactions.SURFACE_MEMBERS),
    header=header,
    primary=(Sheet,),
)
_group_anchor: Anchor[Group] = Anchor(frames.preserve_origin)
_group_motion: Rule[Group] = on(frames.preserve_origin, motion=Motion.BOTH, depends=AXES)
define(
    Group,
    on(update_surface, Control.CHILDREN, depends=reactions.SURFACE_MEMBERS),
    _group_motion,
    frame=frames.axes,
    anchor=_group_anchor,
    create=group,
    create_reads=reactions.CREATE_READS,
    sources=(reads(NativeGroup, read_group),),
    follows=group_children,
    pens=surface_pens,
    pen_reads=PEN_DEFAULTS | ports(Relation.LINKS),
)
define(
    Component,
    on(update_driver, Control.FOLLOW, depends=_FOLLOW),
    on(update_attachment, Control.OFFSET, depends=_PLACEMENT),
    on(frames.preserve_origin, motion=Motion.BOTH, depends=AXES),
    frame=frames.axes,
    create=place_component,
    create_reads=FONT_LOOKUP,
    sources=tuple(
        reads(cls, read_component, priority=Priority.FALLBACK)
        for cls in get_args(Representable | AltGroup)
        if cls is not NativeBond
    ),
)
