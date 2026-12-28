"""Resolve an upright atom tag from its authored sector and the final incident bonds."""

from __future__ import annotations

from collections.abc import Iterator

from cdxml_om._generated.models import Bond, Node, ObjectTag, Text
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.geometry.coordinates import STORED, GeometryModel
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION
from cdxml_om.geometry.operations.controls import TextControls
from cdxml_om.geometry.operations.transform import midpoint
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.network import Network
from cdxml_om.geometry.structure.tags import atom_shift, saved_sides, sector_sides

from ...coordinates import Point, Space
from ...parts import Decoration, Part, Sector, Target
from ..context import Projection
from ..roles import Hint, has_hint
from .values import physical


def capture(ctx: Projection, tag: ObjectTag, node: Node, graph: Network) -> Sector | None:
    rays: list[tuple[Target, Point]] = []
    for edge in graph.incident.get(node, ()):
        bond = ctx.target(edge.bond)
        if bond is None:
            return None
        direction = edge.direction(node)
        rays.append((bond, (direction.x, direction.y)))
    if len(rays) < 2 or (center := graph.points.get(node)) is None:
        return None
    # Choose the authored side once. Reconstructing the offset from a new
    # page position would let cancellation noise select a neighbouring sector.
    directions = tuple(Vec(*point) for _, point in rays)
    sides: list[tuple[int, int] | None] = []
    reserved: set[int] = set()
    for index, text in enumerate(tag.texts):
        if (box := STORED.box(text)) is None:
            sides.append(None)
            continue
        saved = saved_sides(text, len(rays))
        if saved is None and has_hint(text, Hint.SECTOR):
            # A malformed or ambiguous imported key belongs to its source.
            reserved.add(index)
        sides.append(saved or sector_sides(midpoint(box) - center, directions))
    return Sector(tuple(rays), tuple(sides), frozenset(reserved))


def _texts(row: Decoration) -> Iterator[Part]:
    return (part for part in row.picture.body.children if part.kind == Text.__spec_id__)


def register(ctx: Projection, tag: ObjectTag, row: Decoration) -> None:
    """Only an endpoint or one of its frames can change the direction of a ray."""
    sector = row.attachment
    assert isinstance(sector, Sector)
    for target, _ in sector.rays:
        link = ctx.resolve(target)
        if not isinstance(link, Bond):
            continue
        for node in (link.begin, link.end):
            item = ctx.logical.get(node)
            if isinstance(item, Space):
                frame: Space | None = item
                while frame is not None and frame is not item.definition:
                    ctx.sector_tags.setdefault(frame, {})[tag] = row
                    frame = frame.parent


def _reference(
    ctx: Projection, model: GeometryModel, text: Text, part: Part, center: Point
) -> BoundingBox | None:
    """Reconstruct the saved local baseline before moving to the new bisector."""
    fields = dict(part.fields)
    if (frame := fields.get(BOX.property_id)) is None:
        return None
    box = physical(ctx, frame, center, BOX)
    assert isinstance(box, BoundingBox)
    model.set(text, BOX, box)
    if (anchor := fields.get(POSITION.property_id)) is not None:
        position = physical(ctx, anchor, center, POSITION)
        assert isinstance(position, Point2D)
        model.set(text, POSITION, position)
    return box


def align(ctx: Projection, tag: ObjectTag, row: Decoration) -> None:
    """Discard intermediate sector choices made while individual atoms were moving."""
    owner = tag.parent
    sector = row.attachment
    assert isinstance(owner, Node) and isinstance(sector, Sector)
    graph = ctx.doc.__cdxml_drawing__(owner).page(owner).graph
    if (center := graph.points.get(owner)) is None:
        return
    edges = graph.incident.get(owner, ())
    order = {edge.bond: i for i, edge in enumerate(edges)}
    indices: list[int] = []
    for target, _ in sector.rays:
        link = ctx.resolve(target)
        if not isinstance(link, Bond) or link not in order:
            return
        indices.append(order[link])
    before = tuple(Vec(*v) for _, v in sector.rays)
    directions = tuple(edge.direction(owner) for edge in edges)
    after = tuple(directions[i] for i in indices)
    model = GeometryModel()
    labels = zip(tag.texts, _texts(row), sector.sides, strict=True)
    for index, (text, part, sides) in enumerate(labels):
        box = _reference(ctx, model, text, part, (center.x, center.y))
        if box is None or sides is None:
            continue
        offset = midpoint(box) - center
        left, right = sides
        delta = atom_shift(center, box, text, STORED, before, after, sides=sides)
        TextControls(text).move(model, delta)
        actual = indices[left], indices[right]
        if index in sector.reserved:
            continue
        # Once recorded, the sector ordinals must follow any topology change
        # (including an appended bond) before the next save and reopen.
        if has_hint(text, Hint.SECTOR) or actual != sector_sides(offset + delta, directions):
            ctx.relations.set_value(text, Hint.SECTOR, f"{len(edges)} {actual[0]} {actual[1]}")
    ctx.doc.__cdxml_project_geometry__(model, writes=(POSITION, BOX))
