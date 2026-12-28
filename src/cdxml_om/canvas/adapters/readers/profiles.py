"""Recognize whole energy profiles conservatively, without reading XML spellings."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from math import hypot

from cdxml_om._generated.enums import BondDisplay, BondOrder, NodeType
from cdxml_om._generated.models import Bond, Fragment, Node

from ...chemistry import ProfileStroke, RailPoint, RailSpec
from ...coordinates import ORIGIN, Point, Unit
from ...drawing import EnergyProfile, Level, Surface
from ...style import rgb
from ..context import Projection, Rail
from ..graph.specifications import read_atom, read_bond, read_fragment
from ..graph.values import read_pen
from ..roles import Hint, Role, default_width, has_hint, hint, local_axes, magnification, restore

# A 0.01 pt drawing can round both axes of a midpoint and its endpoints.
_POINT_TOLERANCE = 0.015


@dataclass(frozen=True, slots=True)
class _Arms:
    first: Bond
    last: Bond
    proportional: bool


@dataclass(frozen=True, slots=True, eq=False)
class Segment:
    """Distinct edges can share endpoints and the same effective colour."""

    left: Rail
    right: Rail
    color: str
    link: Bond
    index: int


def _point(node: Node) -> Point:
    p = node.position
    assert p is not None
    return p.x, p.y


def plain_carbon(node: Node) -> bool:
    """An endpoint usable as a drawing handle without losing chemical content."""
    return (
        node.node_type is NodeType.ELEMENT
        and node.element == 6
        and node.position is not None
        and not node.texts
        and not node.fragments
        and not node.charge
        and not node.isotope
    )


def _rail(
    mid: Node, arms: list[tuple[Node, Bond]], marked: bool, zoom: float
) -> tuple[Rail, _Arms] | None:
    """Resolve geometric validity and identity before considering path direction."""
    (a, first), (b, last) = arms
    tagged = [node for node in (a, b) if has_hint(node, Hint.ROLE)]
    if has_hint(mid, Hint.ROLE) or len(tagged) > 1:
        return None
    if tagged and hint(tagged[0], Hint.ROLE) != Role.START:
        return None
    if any(has_hint(node, Hint.PROPORTIONAL_ARMS) for node in (a, b)):
        return None
    identified = marked and bool(tagged)
    proportional = has_hint(mid, Hint.PROPORTIONAL_ARMS)
    if proportional and (not identified or hint(mid, Hint.PROPORTIONAL_ARMS) != "yes"):
        return None

    ax, ay = _point(a)
    bx, by = _point(b)
    x, y = _point(mid)
    # A positive dot product places the anchor inside the diameter circle.
    # It excludes coincident points, folded arms and acute corners.
    if (x - ax) * (bx - x) + (y - ay) * (by - y) <= 0:
        return None
    if identified:
        reverse = b in tagged
    else:
        # A fragment role alone does not identify an endpoint. Infer the
        # same orientation regardless of bond order or the direction of B/E.
        scale = max(1.0, zoom * magnification(mid)) if marked else 1.0
        residual = hypot(x - (ax + bx) / 2, y - (ay + by) / 2)
        if residual > _POINT_TOLERANCE * scale:
            return None
        if not marked and (abs(by - ay) > _POINT_TOLERANCE or ax == bx):
            return None
        reverse = (ax, ay) > (bx, by)
        if tagged and (b in tagged) != reverse:
            return None
    if reverse:
        return Rail(b, mid, a), _Arms(last, first, proportional)
    return Rail(a, mid, b), _Arms(first, last, proportional)


def _match(
    fragment: Fragment, marked: bool, zoom: float, ctx: Projection
) -> tuple[dict[Rail, _Arms], list[Segment]] | None:
    """Require a partition into two-arm levels and end-to-start route links.

    For unmarked files the levels must also be horizontal, connected, plain
    carbon triples. Bond direction alone is not a reliable reaction direction.
    """
    nodes = tuple(fragment.nodes)
    if not nodes or len(nodes) % 3 or (not marked and len(nodes) < 6):
        return None
    if not all(map(plain_carbon, nodes)):
        return None
    links: list[Bond] = []
    bold: dict[Node, list[tuple[Node, Bond]]] = defaultdict(list)
    for edge in fragment.bonds:
        if (
            edge.order != BondOrder.SINGLE
            or edge.begin.parent is not fragment
            or edge.end.parent is not fragment
        ):
            return None
        if edge.display is BondDisplay.BOLD:
            bold[edge.begin].append((edge.end, edge))
            bold[edge.end].append((edge.begin, edge))
        elif edge.display is BondDisplay.SOLID:
            links.append(edge)
        else:
            return None

    rails: dict[Rail, _Arms] = {}
    starts: dict[Node, Rail] = {}
    ends: dict[Node, Rail] = {}
    for mid in nodes:
        if len(bold[mid]) != 2:
            continue
        (start, _), (end, _) = bold[mid]
        if len(bold[start]) != 1 or len(bold[end]) != 1 or start is end:
            return None
        match = _rail(mid, bold[mid], marked, zoom)
        if match is None:
            return None
        rail, arms = match
        rails[rail] = arms
        starts[rail.start], ends[rail.end] = rail, rail
    if len(rails) * 3 != len(nodes) or set(nodes) != {n for rail in rails for n in rail}:
        return None

    segments: list[Segment] = []
    for index, edge in enumerate(links):
        a, b = edge.begin, edge.end
        if a in starts:
            a, b = b, a
        if a not in ends or b not in starts or ends[a] is starts[b]:
            return None
        segments.append(Segment(ends[a], starts[b], ctx.ink(edge), edge, index))
    if not marked:
        # Disconnected triples may be ordinary bold molecular fragments.
        neighbors: dict[Rail, set[Rail]] = defaultdict(set)
        for segment in segments:
            neighbors[segment.left].add(segment.right)
            neighbors[segment.right].add(segment.left)
        seen = {next(iter(rails))}
        work = list(seen)
        while work:
            fresh = neighbors[work.pop()] - seen
            work.extend(fresh)
            seen.update(fresh)
        if len(seen) != len(rails):
            return None
    return rails, segments


def _authored_chains(graph: Fragment, links: list[Segment]) -> list[list[Segment]] | None:
    """Respect path breaks only when all current segments still agree."""
    value = hint(graph, Hint.PATHS)
    if not value:
        return None
    try:
        lengths = tuple(int(x) for x in value.split())
    except ValueError:
        return None
    if sum(lengths) != len(links) or any(n <= 0 for n in lengths):
        return None
    if has_hint(graph, Hint.PATH_ORDER):
        order = hint(graph, Hint.PATH_ORDER)
        if not order:
            return None
        try:
            indices = tuple(int(i) for i in order.split())
        except ValueError:
            return None
        if len(indices) != len(links) or set(indices) != set(range(len(links))):
            return None
        links = [links[i] for i in indices]
    result: list[list[Segment]] = []
    start = 0
    for n in lengths:
        path = links[start : start + n]
        if any(a.right is not b.left or a.color != b.color for a, b in pairwise(path)):
            return None
        result.append(path)
        start += n
    return result


def _chains(segments: list[Segment]) -> list[list[Segment]]:
    """Join only unambiguous same-colour continuations, preserving branch order."""
    outgoing: dict[tuple[Rail, str], list[Segment]] = defaultdict(list)
    incoming: dict[tuple[Rail, str], list[Segment]] = defaultdict(list)
    for part in segments:
        key = part.color
        outgoing[part.left, key].append(part)
        incoming[part.right, key].append(part)

    def join(rail: Rail, color: str) -> bool:
        return len(incoming[rail, color]) == len(outgoing[rail, color]) == 1

    paths: list[list[Segment]] = []
    visited: set[Segment] = set()
    for start in sorted(segments, key=lambda s: join(s.left, s.color)):
        if start in visited:
            continue
        run: list[Segment] = []
        part = start
        color = start.color
        while part not in visited:
            visited.add(part)
            run.append(part)
            if not join(part.right, color):
                break
            part = outgoing[part.right, color][0]
        paths.append(run)
    return paths


def read_profile(ctx: Projection, parent: Surface, graph: Fragment) -> EnergyProfile | None:
    marked = hint(graph, Hint.ROLE) == Role.PROFILE
    if not marked and has_hint(graph, Hint.ROLE):
        # Infer from geometry only for drawings with no explicit role at all.
        return None
    width_cm = default_width(graph) if marked else None
    pose = local_axes(graph, parent)
    zoom = parent.world.zoom * (pose.zoom if pose else 1)
    if width_cm and not graph.nodes and not graph.bonds:
        rails: dict[Rail, _Arms] = {}
        links: list[Segment] = []
    elif match := _match(graph, marked, zoom, ctx):
        rails, links = match
    else:
        return None

    def length(rail: Rail) -> float:
        ax, ay = _point(rail.start)
        bx, by = _point(rail.end)
        factor = magnification(rail.middle)
        return Unit.PT.convert(hypot(bx - ax, by - ay), parent.units.unit) / (zoom * factor)

    width = parent.units.read_length(width_cm) if width_cm else length(next(iter(rails)))
    profile = EnergyProfile(parent, ORIGIN, width)
    if pose:
        restore(profile, pose)
    levels: dict[Rail, Level] = {}
    vertices = {node: rank for rank, node in enumerate(graph.nodes)}
    strokes = {bond: rank for rank, bond in enumerate(graph.bonds)}

    def vertex(node: Node, level: Level) -> RailPoint:
        pose = level.world
        spec = read_atom(ctx, node, _point(node), pose.zoom, pose.angle)
        return RailPoint(vertices[node], node.z, spec)

    def stroke(bond: Bond, first: Node, scale: float) -> ProfileStroke:
        spec = read_bond(ctx, bond, scale, reversed=bond.begin is not first)
        return ProfileStroke(strokes[bond], bond.z, spec)

    for rail, arms in rails.items():
        # The two strokes are visible. Keep every source colour untouched
        # until an explicit assignment resolves a nonuniform selection.
        left, right = ctx.ink(arms.first), ctx.ink(arms.last)
        start, center, end = (ctx.ink(node) for node in rail)
        factor = magnification(rail.middle)
        scale = zoom * factor
        level = Level.from_span(
            profile,
            at=ctx.local(profile, _point(rail.middle)),
            start=ctx.local(profile, _point(rail.start)),
            end=ctx.local(profile, _point(rail.end)),
            zoom=factor,
            color=left if left == right else center,
            precision=Unit.PT.convert(_POINT_TOLERANCE, parent.units.unit),
            pens=(read_pen(arms.first, scale), read_pen(arms.last, scale)),
            proportional=arms.proportional,
        )
        level.restore(
            RailSpec(
                (vertex(rail.start, level), vertex(rail.middle, level), vertex(rail.end, level)),
                (stroke(arms.first, rail.start, scale), stroke(arms.last, rail.middle, scale)),
            ),
            (rgb(start), rgb(center), rgb(end), rgb(left), rgb(right)),
        )
        levels[rail] = level
    paths = (_authored_chains(graph, links) if marked else None) or _chains(links)
    for path in paths:
        profile.path_from_segments(
            (levels[path[0].left], *(levels[part.right] for part in path)),
            path[0].color,
            tuple(read_pen(part.link, zoom) for part in path),
            segments=tuple(stroke(part.link, part.left.end, zoom) for part in path),
        )
    profile.restore(read_fragment(graph), tuple(part.index for path in paths for part in path))
    # Bind only after the entire graph, including all colours, has been read.
    ctx.bind(profile, graph)
    for rail, level in levels.items():
        ctx.rail(level, rail, inferred_start=not has_hint(rail.start, Hint.ROLE))
        ctx.bind_halves(level, rails[rail].first, rails[rail].last)
    for route, path in zip(profile.paths, paths, strict=True):
        ctx.bind_route(route, tuple(part.link for part in path))
    return profile
