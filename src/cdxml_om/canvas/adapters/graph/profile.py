"""One logical level controls three nodes, two bold edges and explicit captions."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from itertools import pairwise
from typing import TypeVar

from cdxml_om._generated.creation import BondValues, NodeValues
from cdxml_om._generated.models import Bond, Fragment, Node
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.pens import PenTarget

from ...changes import Change, Control, additions
from ...chemistry import BondStyle
from ...coordinates import Point
from ...drawing import EnergyProfile, Level
from ...parts import Member
from ...shapes import Stroke
from ..context import Container, Delta, Projection, Rail
from ..protocol import place
from ..roles import Hint, Role, has_hint
from .contacts import initialize_contacts
from .links import bond_values, scale_bond
from .specifications import atom_values, detail_bond, fragment_values

Row = TypeVar("Row")
Native = TypeVar("Native", bound=CDXMLElement)


def _path_breaks(ctx: Projection, item: EnergyProfile, graph: Fragment) -> None:
    """Encode logical boundaries without reading back a previously written annotation."""
    lengths = " ".join(map(str, item.path_lengths()))
    ctx.relations.set_value(graph, Hint.PATHS, lengths)
    order = item.segment_order
    if order or has_hint(graph, Hint.PATH_ORDER):
        indices = order or tuple(range(item.segment_count))
        ctx.relations.set_value(graph, Hint.PATH_ORDER, " ".join(map(str, indices)))


def _ordered(
    rows: list[Row], ranks: list[int | None], create: Callable[[list[Row]], Sequence[Native]]
) -> tuple[Sequence[Native], Sequence[Native]]:
    """Emit in paint order, then address each control in conceptual order."""
    if all(rank is None for rank in ranks):
        parts = create(rows)
        return parts, parts
    order = sorted(range(len(rows)), key=lambda i: (ranks[i] is None, ranks[i] or 0))
    parts = create([rows[i] for i in order])
    logical = list(parts)
    for index, part in zip(order, parts, strict=True):
        logical[index] = part
    return parts, logical


def _ends(ctx: Projection, level: Level) -> tuple[Point, Point]:
    """Resolve the same pair of native handles for a new or resized level."""
    a, b = level.ends_cm
    return ctx.point(level, a), ctx.point(level, b)


def _preserve_arms(ctx: Projection, level: Level) -> None:
    if level.arms_within_precision:
        rail = ctx.read_rail(level)
        ctx.relations.mark(rail.start, Role.START)
        ctx.relations.set_value(rail.middle, Hint.PROPORTIONAL_ARMS, "yes")


def _extend(
    ctx: Projection,
    item: EnergyProfile,
    graph: Fragment,
    parent: Container,
    change: Change | None,
) -> None:
    levels = additions(change, Control.CHILDREN, item.added_levels)
    paths = additions(change, Control.LINKS, item.added_paths)
    rows: list[NodeValues] = []
    vertex_ranks: list[int | None] = []
    for level in levels:
        start_point, end_point = _ends(ctx, level)
        points = (start_point, ctx.point(level, level.world.origin), end_point)
        for index, point in enumerate(points):
            record = NodeValues(position=point, color=ctx.color(level.inks[index]))
            vertex = level.spec.points[index] if level.spec else None
            if vertex:
                record.update(atom_values(ctx, level, vertex.spec, position=point))
                record["z"] = vertex.z
            rows.append(record)
            vertex_ranks.append(vertex.rank if vertex else None)
    _, nodes = _ordered(rows, vertex_ranks, graph.nodes.create_many)
    edges: list[BondValues] = []
    stroke_ranks: list[int | None] = []
    for index, level in enumerate(levels):
        a, mid, b = nodes[3 * index : 3 * index + 3]
        ctx.rail(level, Rail(a, mid, b))
        ctx.relations.mark(a, Role.START)
        _preserve_arms(ctx, level)
        scale = level.world.zoom
        for i, (start, end) in enumerate(((a, mid), (mid, b))):
            row = bond_values(
                ctx,
                start,
                end,
                level.inks[3 + i],
                layer=level.layer,
                style=BondStyle.BOLD,
                scale=scale,
                pen=level.pens[i],
            )
            stroke = level.spec.arms[i] if level.spec else None
            if stroke:
                detail_bond(ctx, row, stroke.spec, scale)
                row["z"] = stroke.z
            edges.append(row)
            stroke_ranks.append(stroke.rank if stroke else None)
    for route in paths:
        for i, (left, right) in enumerate(pairwise(route.levels)):
            row = bond_values(
                ctx,
                ctx.read_rail(left).end,
                ctx.read_rail(right).start,
                route.color,
                layer=route.layer + i,
                scale=item.world.zoom,
                pen=route.pens[i],
            )
            stroke = route.segments[i] if route.segments else None
            if stroke:
                detail_bond(ctx, row, stroke.spec, item.world.zoom)
                row["z"] = stroke.z
            edges.append(row)
            stroke_ranks.append(stroke.rank if stroke else None)
    # The two halves of each new level precede the new path segments, even
    # when an earlier flush already exposed part of the route. Imported strokes
    # retain their source order and Z still controls painting.
    segments = sum(len(route.pens) for route in paths if not route.segments)
    with ctx.doc.__cdxml_trailing__(graph, Bond, segments):
        painted, bonds = _ordered(edges, stroke_ranks, graph.bonds.create_many)
    for index, level in enumerate(levels):
        ctx.bind_halves(level, bonds[2 * index], bonds[2 * index + 1])
    if paths:
        offset = len(levels) * 2
        for path in paths:
            stop = offset + len(path.levels) - 1
            ctx.bind_route(path, tuple(bonds[offset:stop]))
            offset = stop
        _path_breaks(ctx, item, graph)
    if change:
        for link in bonds:
            ctx.track(link.begin, link.end)
    else:
        initialize_contacts(ctx, painted)
    for level in levels:
        for label in level.children:
            if label not in ctx.objects:
                place(label, ctx, parent)


def energy(item: EnergyProfile, ctx: Projection, parent: Container) -> None:
    graph = ctx.bind(item, parent.fragments.create(**fragment_values(item.spec)))
    preserve_profile(item, ctx)
    _extend(ctx, item, graph, parent, None)


def _labels(ctx: Projection, level: Level) -> tuple[CDXMLElement, ...]:
    return tuple(ctx.objects[label] for label in level.children if label in ctx.objects)


def rails(item: Level, ctx: Projection) -> tuple[CDXMLElement, ...]:
    return (*ctx.read_rail(item), *_labels(ctx, item))


def profile(item: EnergyProfile, ctx: Projection) -> tuple[CDXMLElement, ...]:
    return (ctx.objects[item], *(label for lvl in item.levels for label in _labels(ctx, lvl)))


def preserve_profile(item: EnergyProfile, ctx: Projection) -> None:
    """Retain the identity and axes required by future placement and attachment.

    Neither edge order nor the leftmost x coordinate identifies a start after
    a turn. Record the existing endpoints once, without duplicating positions.
    """
    if item not in ctx.objects:
        # An existing caption can move to a level awaiting construction.
        return
    graph = ctx.native(item, Fragment)
    if not has_hint(graph, Hint.AXES):
        ctx.relations.axes(graph, item)
    if not has_hint(graph, Hint.WIDTH):
        ctx.relations.remember(graph, Hint.WIDTH, str(item.units.length(item.default_width)))
    ctx.relations.mark(graph, Role.PROFILE)
    for start in ctx.claim_inferred_starts(item):
        ctx.relations.mark(start, Role.START)


def route_pens(item: EnergyProfile, ctx: Projection) -> Iterable[PenTarget]:
    zoom = item.world.zoom
    for route in item.paths:
        if route in ctx.routes:
            for link, pen in zip(ctx.routes[route], route.pens, strict=True):
                yield scale_bond(link, zoom, pen)


def level_pens(item: Level, ctx: Projection) -> Iterable[PenTarget]:
    zoom = item.world.zoom
    for half, pen in zip(ctx.read_halves(item), item.pens, strict=True):
        yield scale_bond(half, zoom, pen)


def update_profile(item: EnergyProfile, ctx: Projection, delta: Delta) -> None:
    graph = ctx.native(item, Fragment)
    if not delta.change.before:
        # A parent turn or scale may also invalidate an inferred profile.
        preserve_profile(item, ctx)
    if Control.CHILDREN in delta.change or Control.LINKS in delta.change:
        assert item.parent is not None
        _extend(ctx, item, graph, ctx.container(item.parent), delta.change)


def endpoints(item: Level, ctx: Projection, delta: Delta) -> tuple[tuple[Node, Point2D], ...]:
    rail = ctx.read_rail(item)
    a, b = _ends(ctx, item)
    return (rail.start, Point2D(*a)), (rail.end, Point2D(*b))


def paint_level(item: Level, ctx: Projection, delta: Delta) -> None:
    color = ctx.color(item.color)
    for part in (*ctx.read_rail(item), *ctx.read_halves(item)):
        part.color = color


def update_level(item: Level, ctx: Projection, delta: Delta) -> None:
    rail = ctx.read_rail(item)
    if Control.LENGTH in delta.change:
        _preserve_arms(ctx, item)
    if Control.POSE in delta.change:
        ctx.track(*rail)
    elif Control.LENGTH in delta.change:
        ctx.track(rail.start, rail.end)


def extend_level(item: Level, ctx: Projection, delta: Delta) -> None:
    parent = ctx.container(item)
    for child in additions(delta.change, Control.CHILDREN, item.additions):
        if child not in ctx.objects:
            place(child, ctx, parent)


def stage_divider(
    ctx: Projection, parent: Container, item: Stroke, start: Point, end: Point
) -> None:
    spec = item.divider_spec
    header = fragment_values(spec.fragment if spec else None)
    fragment = ctx.bind(item, parent.fragments.create(**header))
    ctx.relations.mark(fragment, Role.DIVIDER)
    rows = [NodeValues(position=p) for p in (start, end)]
    if spec:
        for record, vertex, color, point in zip(
            rows, spec.points, spec.colors, (start, end), strict=True
        ):
            record.update(atom_values(ctx, item, vertex.spec, position=point))
            record["z"] = vertex.z
            if color is not None:
                record["color"] = ctx.color(color)
    _, nodes = _ordered(
        rows, [v.rank for v in spec.points] if spec else [None, None], fragment.nodes.create_many
    )
    a, b = nodes
    values = bond_values(
        ctx, a, b, item.color, layer=item.layer, scale=item.world.zoom, pen=item.divider_pen
    )
    if spec:
        detail_bond(ctx, values, spec.stroke.spec, item.world.zoom)
        values["z"] = spec.stroke.z
    link = fragment.bonds.create(**values)
    ctx.bind_members(item, Member.EDGE, link)
    ctx.bind_members(item, Member.VERTEX, a, b)
