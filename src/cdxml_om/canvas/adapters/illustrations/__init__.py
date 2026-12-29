"""Composite figures and the extra parts owned by specialized logical components."""

from __future__ import annotations

from itertools import chain
from math import atan2, degrees, hypot, radians
from typing import NamedTuple

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.models import (
    Arrow,
    Fragment,
    Graphic,
    Group,
    Node,
    ObjectTag,
    ReactionScheme,
    Text,
    TextRun,
)
from cdxml_om._generated.models import Bond as Link
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import STORED
from cdxml_om.geometry.graphics.arrows import ShaftLink, companion_shaft
from cdxml_om.geometry.operations.controls.drawings import ShaftControls, companion_motion
from cdxml_om.geometry.operations.following import ordered_links
from cdxml_om.geometry.operations.transform import Transform
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import Representable, charge_hosts

from ...changes import Change, Control
from ...coordinates import ORIGIN, Placed, Point, Space
from ...drawing import Component, Page, Surface, descendants
from ...parts import Association, BodyAnchor, Decoration, Illustration, Part, Sector, Target
from ...structure import Atom, Bond, Condensed
from .. import reactions
from ..context import Delta, Handle, MemberContainer, Projection, points
from ..dependencies import COMPONENT_IDS
from ..protocol import revise
from ..readers import optional
from ..roles import Host, follow_driver
from . import sectors
from .assembly import Assembly, create_body
from .attachments import align, follow_body, orient_offset, relative
from .codec import Capture


class Basis(NamedTuple):
    center: Point
    angle: float
    zoom: float


def _basis(
    ctx: Projection,
    owner: Handle,
    *,
    link: ShaftLink | None = None,
    legacy: Graphic | None = None,
    host: CDXMLElement | None = None,
) -> Basis:
    if link and isinstance(active := ctx.objects[owner], Arrow):
        if axis := link.axis(active, STORED, legacy):
            start, end = axis
            xy = end - start
            return Basis(
                ((start.x + end.x) / 2, (start.y + end.y) / 2),
                degrees(atan2(xy.y, xy.x)),
                xy.length or 1,
            )
    if isinstance(owner, Bond):
        x, y = ctx.point(owner.start, owner.start.world.origin)
        u, v = ctx.point(owner.end, owner.end.world.origin)
        if isinstance(host, Link):
            # Dragging one endpoint translates the midpoint. Only a gesture
            # on the shared frame also turns and scales the label offset.
            parent = ctx.logical.get(host.parent) if host.parent is not None else None
            frame = parent if isinstance(parent, Space) else owner.start.molecule
            return Basis(((x + u) / 2, (y + v) / 2), ctx.angle(frame), ctx.zoom(frame))
        distance = hypot(u - x, v - y)
        return Basis(((x + u) / 2, (y + v) / 2), degrees(atan2(v - y, u - x)), distance or 1)
    pose = owner.world
    if isinstance(host, (Node, Text)) and (point := STORED.anchor(host)):
        return Basis((point.x, point.y), ctx.angle(owner), ctx.zoom(owner))
    if isinstance(host, Link) and (middle := STORED.bond_center(host)):
        return Basis((middle.x, middle.y), ctx.angle(owner), ctx.zoom(owner))
    if isinstance(host, (Arrow, Graphic)):
        # A line starts at one end and a rectangle at a corner. Its caption
        # follows the body's current anchor even when its other end moves.
        if center := ShaftControls(host).body_anchor(STORED):
            return Basis((center.x, center.y), pose.angle, ctx.zoom(owner))
    return Basis(ctx.point(owner, pose.origin), pose.angle, ctx.zoom(owner))


def _picture(source: Capture, native: CDXMLElement, pose: Basis) -> Illustration | None:
    body = source.decode(native, pose.center)
    return Illustration(body, pose.angle, pose.zoom) if body is not None else None


class _DrawingPart(NamedTuple):
    parent: Handle
    native: CDXMLElement
    driver: Handle
    link: ShaftLink | None = None
    slot: int | None = None


def _claim(ctx: Projection, parent: Handle, child: CDXMLElement) -> _DrawingPart | None:
    handle = ctx.logical.get(child)
    if isinstance(child, Graphic) and handle is not None and ctx.objects[handle] is not child:
        counterpart = ctx.objects[handle]
        if isinstance(counterpart, Arrow) and optional(lambda: child.superseded_by) is counterpart:
            if link := optional(lambda: companion_shaft(counterpart, child, STORED)):
                return _DrawingPart(parent, child, handle, link)
        return _DrawingPart(parent, child, parent)
    if isinstance(child, Representable) and handle is not None and ctx.objects[handle] is not child:
        if optional(lambda: child.superseded_by) is not None:
            return _DrawingPart(parent, child, parent)
    # A named template has no separate controls unless its private graph was
    # edited or another object addresses a member. This graph never receives
    # a gesture applied to the label on the outer sheet.
    if isinstance(parent, Atom) and isinstance(child, Fragment):
        # The primary expansion is a live molecule. An anonymous alternative
        # may also have further, independent definition planes.
        if handle is None and (
            isinstance(parent, Condensed) or parent.spec and parent.spec.explicit_definition
        ):
            return _DrawingPart(parent, child, parent.sheet)
        return None
    # A specialized adapter owns each bound child, including labels and
    # shared graph vertices. Text runs are the scalar content of a label.
    if handle is not None or isinstance(child, TextRun):
        return None
    spec = COMPONENT_IDS.get(type(child))
    owner = OBJECT_METADATA[COMPONENT_IDS[type(ctx.objects[parent])]]
    if not any(route.object_type == spec for route in owner.children):
        return None
    return _DrawingPart(parent, child, parent)


def charge_driver(ctx: Projection, graphic: Graphic) -> Atom | None:
    """Use the same on-sheet representation for containment and relative motion."""
    for node in charge_hosts(graphic):
        if isinstance(atom := ctx.logical.get(node), Atom):
            return atom
    return None


def _entries(ctx: Projection, page: Page) -> list[_DrawingPart]:
    entries: list[_DrawingPart] = []
    followers: dict[Component, Placed] = {}
    for parent in (page, *descendants(page)):
        native = ctx.objects.get(parent)
        if native is None:
            continue
        if isinstance(parent, Component):
            if not isinstance(parent.parent, Atom) and isinstance(native, Host):
                if isinstance(native, Graphic) and (driver := charge_driver(ctx, native)):
                    parent.__cdxml_restore_follow__(driver, authored=False)
                elif (target := follow_driver(native)) is not None:
                    logical = ctx.logical.get(target)
                    if (
                        isinstance(logical, Placed)
                        and logical.sheet is page
                        and ctx.objects.get(logical) is target
                    ):
                        followers[parent] = logical
            entries.append(_DrawingPart(parent, native, parent))
            continue
        slot = 0
        for child in native.iter_children():
            if entry := _claim(ctx, parent, child):
                if isinstance(parent, Surface) and isinstance(child, ObjectTag):
                    entry = entry._replace(slot=slot)
                entries.append(entry)
            elif isinstance(owner := ctx.logical.get(child), Space) and owner.parent is parent:
                slot += 1
    for member, source in ordered_links(followers):
        member.__cdxml_restore_follow__(source, authored=True)
    return entries


def restore(ctx: Projection, pages: list[Page]) -> tuple[Part, ...]:
    """Capture every source identity before decoding references, including later sheets."""
    groups = {page: _entries(ctx, page) for page in pages}
    # Specialised components expose one handle for many drawable members.
    # A caption may belong to any of them, including a rail end or a path edge.
    for native, owner in ctx.logical.items():
        if ctx.objects[owner] is native or not isinstance(native, (Group, Node, Link, Text)):
            continue
        if isinstance(owner, Space) and isinstance(owner.sheet, Page):
            for tag in native.object_tags:
                if tag not in ctx.logical:
                    groups[owner.sheet].append(_DrawingPart(owner, tag, owner))
    grids = tuple(ctx.doc.root.template_grids)
    bodies = (row.native for entries in groups.values() for row in entries)
    source = Capture(ctx, chain(grids, bodies))
    templates = tuple(part for grid in grids if (part := source.decode(grid, ORIGIN)))
    relations: dict[Space, list[Association]] = {}
    for native, owner in ctx.logical.items():
        sheet = owner.sheet if isinstance(owner, Space) else owner.start.sheet
        for link in source.associations(native):
            relations.setdefault(sheet, []).append(link)
    for page, entries in groups.items():
        _restore_page(ctx, source, page, entries, tuple(relations.get(page, ())))
    return templates


def _restore_page(
    ctx: Projection,
    source: Capture,
    page: Page,
    entries: list[_DrawingPart],
    relations: tuple[Association, ...],
) -> None:
    decorations: list[Decoration] = []
    for parent, child, driver, link, slot in entries:
        attachment = None
        address = None
        if isinstance(child, ObjectTag):
            if child.parent is not ctx.objects[parent]:
                target = source.target(child.parent)
                if target is None or target.owner is not parent:
                    continue
                address = target.address
            if not STORED.tracks(child):
                driver = page
            else:
                attachment = relative(ctx, child)
        pose = _basis(
            ctx,
            driver,
            link=link,
            legacy=child if isinstance(child, Graphic) else None,
            host=child.parent
            if driver is parent and isinstance(child, (Text, ObjectTag))
            else None,
        )
        if picture := _picture(source, child, pose):
            if isinstance(parent, Component):
                parent.restore_illustration(picture)
            else:
                decoration = Decoration(
                    parent, driver, picture, attachment, bool(link and link.centered), address, slot
                )
                decorations.append(decoration)
                if isinstance(child, ReactionScheme):
                    reactions.bind(ctx, child, importing=True)
                if isinstance(attachment, Sector):
                    assert isinstance(child, ObjectTag)
                    sectors.register(ctx, child, decoration)
                if isinstance(attachment, BodyAnchor):
                    assert isinstance(child, ObjectTag) and isinstance(parent, Space)
                    frame: Space | None = parent
                    while frame is not None and frame is not parent.definition:
                        ctx.body_tags.setdefault(frame, {})[child] = decoration
                        frame = frame.parent
    page.restore_decorations(tuple(decorations), relations)


def place(item: Space, ctx: Projection, parent: MemberContainer) -> None:
    """An imported composite has a local definition in addition to its live binding."""
    existing = ctx.objects.get(item)
    if existing is not None and existing.parent is parent:
        return
    if existing is None and isinstance(item, Component) and item.illustration:
        center = ctx.point(item, item.reference_world.origin)
        ctx.bind(item, create_body(ctx, parent, item.illustration.body, center))
        return
    raise ValueError(f"{type(item).__name__} requires an existing native component")


def _orient(
    native: CDXMLElement, picture: Illustration, pose: Basis, *, start: Point | None = None
) -> None:
    turn = (pose.angle - picture.angle) % 360
    scale = pose.zoom / picture.zoom
    x, y = start or pose.center
    offset = points(pose.center[0] - x), points(pose.center[1] - y)
    if turn or scale != 1 or offset != (0, 0):
        if isinstance(native, (Text, ObjectTag)):
            native.geometry.__cdxml_follow_parent__(
                Transform(Vec(x, y), Vec(*pose.center), turn, scale)
            )
            return
        native.geometry.transform(
            origin=(x, y), offset=offset, degrees=turn, factor=scale, scale_strokes=False
        )


def _orient_shaft(
    native: Graphic, picture: Illustration, pose: Basis, primary: Arrow, link: ShaftLink
) -> None:
    """The stored part was just placed at the current axis midpoint, at its old angle."""
    half = Vec(picture.zoom / 2, 0).rotate(radians(picture.angle))
    middle = Vec(*pose.center)
    before = middle - half, middle + half
    after = link.axis(primary, STORED, native)
    legacy = link.handles(native, STORED)
    if (
        not after
        or not legacy
        or all((a - b).length < 1e-10 for a, b in zip(before, after, strict=True))
    ):
        return
    if move := companion_motion(before, after, legacy):
        offset = move.destination - move.origin
        native.geometry.transform(
            origin=(move.origin.x, move.origin.y),
            offset=(offset.x, offset.y),
            degrees=move.degrees,
            factor=move.factor,
            scale_strokes=False,
        )


def stage_tags(ctx: Projection, parent: MemberContainer, tags: tuple[Decoration, ...]) -> None:
    """Allocate tag roots in paint order. Children and links wait for all page identities."""
    for tag in tags:
        body = tag.picture.body
        assert body.kind == COMPONENT_IDS[ObjectTag] and body.identity is not None
        native = create_body(ctx, parent, body, _basis(ctx, tag.driver).center)
        ctx.stage_tag(body.identity, native)


def complete(ctx: Projection, pages: list[Page], *, first: bool) -> None:
    """Bind cross-sheet references only when every target belongs to the new document."""
    members = tuple(
        item for page in pages for item in ctx.added_on(page) if isinstance(item, Component)
    )
    decorations = tuple(part for page in pages for part in page.decorations)
    associations = tuple(link for page in pages for link in page.associations)
    presentation = pages[0].units.presentation
    grids = presentation.grids if first and presentation else ()
    if not members and not decorations and not associations and not grids:
        return
    pending: list[tuple[Graphic | Text | ObjectTag, Basis, Decoration]] = []
    bodies: list[tuple[ObjectTag, Space, BodyAnchor, Basis, Illustration]] = []
    assembly = Assembly(ctx)
    schemes: list[ReactionScheme] = []
    with ctx.doc.__cdxml_constructing__():
        for grid in grids:
            native = create_body(ctx, ctx.doc.root, grid, ORIGIN)
            assembly.add(native, grid, ORIGIN)
        for item in members:
            if item.illustration:
                center = ctx.point(item, item.reference_world.origin)
                assembly.add(ctx.objects[item], item.illustration.body, center)
        for decoration in decorations:
            parent, driver, picture = decoration.parent, decoration.driver, decoration.picture
            host = assembly.resolve(Target(parent, decoration.address))
            link = ShaftLink(decoration.centered) if driver is not parent else None
            caption = picture.body.kind in (COMPONENT_IDS[Text], COMPONENT_IDS[ObjectTag])
            pose = _basis(
                ctx,
                driver,
                link=link,
                host=host if driver is parent and caption else None,
            )
            key = picture.body.identity
            native = (
                ctx.staged_tags[key]
                if key is not None and key in ctx.staged_tags
                else create_body(ctx, host, picture.body, pose.center)
            )
            assembly.add(native, picture.body, pose.center)
            if isinstance(native, ReactionScheme):
                schemes.append(native)
            if isinstance(native, ObjectTag) and decoration.attachment:
                if isinstance(decoration.attachment, BodyAnchor):
                    assert isinstance(parent, Space)
                    bodies.append((native, parent, decoration.attachment, pose, picture))
                elif isinstance(decoration.attachment, Sector):
                    sectors.align(ctx, native, decoration)
                else:
                    align(ctx, native, pose.center, decoration.attachment)
            elif isinstance(native, ObjectTag) and isinstance(host, (Node, Link)):
                orient_offset(native, (pose.angle - picture.angle) % 360, pose.zoom / picture.zoom)
            elif (
                isinstance(native, (Text, ObjectTag))
                and driver is parent
                and not isinstance(host, (Node, Link))
            ):
                # Molecular captions stay upright. Other tracked captions share
                # the complete similarity of their graphic, including font size.
                pending.append((native, pose, decoration))
            elif isinstance(native, Graphic):
                if driver is not parent:
                    ctx.alias(driver, native)
                pending.append((native, pose, decoration))
        assembly.finish(associations)
        for scheme in schemes:
            reactions.bind(ctx, scheme, importing=False)
    for item in members:
        if item.authored_driver is not None:
            # All primary targets now exist, including forward references.
            revise(item, ctx, Delta(Change({Control.FOLLOW: None}), initial=True))
        if item.illustration:
            _orient(
                ctx.objects[item],
                item.illustration,
                _basis(ctx, item),
                start=ctx.point(item, item.reference_world.origin),
            )
    for native, pose, decoration in pending:
        if isinstance(native, (Text, ObjectTag)):
            _orient(native, decoration.picture, pose)
        elif decoration.driver is not decoration.parent:
            primary = ctx.native(decoration.driver, Arrow)
            _orient_shaft(native, decoration.picture, pose, primary, ShaftLink(decoration.centered))
        elif native.superseded_by is not None:
            _orient(native, decoration.picture, pose)
    # Finish the inner ink first. A child caption may define the outer
    # body's extent, but the host's own offset tag must never define it.
    for tag, frame, anchor, pose, picture in sorted(bodies, key=lambda row: -row[1].depth):
        motion = Transform(
            degrees=(pose.angle - picture.angle) % 360, factor=pose.zoom / picture.zoom
        )
        with ctx.doc.__cdxml_constructing__():
            follow_body(ctx, tag, frame, anchor, motion)
        _orient(tag, picture, pose)
