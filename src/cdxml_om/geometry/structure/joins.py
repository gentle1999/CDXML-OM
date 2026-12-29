"""Bond end faces at a shared, unlabeled atom."""

from __future__ import annotations

from cdxml_om._generated.enums import BondDisplay as Display
from cdxml_om._generated.enums import BondOrder
from cdxml_om._generated.models import Node
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.network import Edge, Network

from ..style import DrawingStyle


def overlap(style: DrawingStyle, graph: Network, node: Node, edge: Edge, width: float) -> float:
    """Limit a shared butt to the outer corner of an obtuse angle."""
    half = width / 2
    if len(graph.incident[node]) != 2:
        return half
    first, second = graph.incident[node]
    if any(
        e.bond.display != Display.SOLID
        or e.stroke_order not in (BondOrder.SINGLE, BondOrder.DOUBLE)
        or (e.bond.line_width or style.line_width) != width
        for e in (first, second)
    ):
        return half
    other = second if first is edge else first
    u, v = edge.direction(node), other.direction(node)
    sine = abs(u.cross(v))
    if sine < 1e-6:
        return half
    return min(half, half * (1 + u.dot(v)) / sine)


def centered_extension(graph: Network, node: Node, axis: Vec, shift: Vec) -> float:
    """Carry a centered double-bond track to the branch on its own side."""
    if node in graph.labels or len(graph.incident[node]) != 3:
        return 0
    distances: list[float] = []
    for branch in graph.incident[node]:
        if branch.stroke_order != BondOrder.SINGLE or branch.bond.display != Display.SOLID:
            continue
        v = branch.direction(node)
        cosine = axis.dot(v)
        if shift.dot(v) > 0 and -0.9 < cosine < 0:
            travel = shift.length / abs(axis.cross(v))
            if travel <= branch.vector.length:
                distances.append(-cosine * travel)
    return min(distances, default=0)


def _face(
    style: DrawingStyle, graph: Network, edge: Edge, node: Node, half: float
) -> tuple[Vec, ...]:
    """Intersect the bold stroke's sides with the outer edges of a fan of lines."""
    if node in graph.labels or len(graph.incident[node]) < 2:
        return ()
    u = edge.direction(node)
    offsets: list[float] = []
    side = 0.0
    for other in graph.incident[node]:
        if other is edge:
            continue
        if other.stroke_order != BondOrder.SINGLE or other.bond.display != Display.SOLID:
            return ()
        v = other.direction(node)
        cross = u.cross(v)
        if abs(cross) < 1e-6 or cross * side < 0:
            return ()
        side = cross
        radius = (other.bond.line_width or style.line_width) / 2
        distance = (radius + half * u.dot(v)) / cross
        if abs(distance) > min(half * 3, edge.vector.length / 2):
            return ()
        offsets.append(distance)
    center = graph.points[node]
    normal = u.right() * half
    first = center + normal + u * max(offsets)
    last = center - normal - u * min(offsets)
    return (first, last) if len(offsets) == 1 else (first, center, last)


def bold_outline(
    style: DrawingStyle, graph: Network, edge: Edge, a: Vec, b: Vec, width: float
) -> tuple[Vec, ...]:
    """A narrow connector can cut the two ends of a bold stroke at different angles."""
    half = width / 2
    left = _face(style, graph, edge, edge.begin, half)
    right = _face(style, graph, edge, edge.end, half)
    if not left and not right:
        return ()
    normal = edge.vector.unit().right() * half
    return (left or (a + normal, a - normal)) + (right or (b - normal, b + normal))


def wedge_outline(
    style: DrawingStyle, graph: Network, edge: Edge, a: Vec, b: Vec, width: float, bold: float
) -> tuple[Vec, ...]:
    """Meet the two flanks of a solid wedge with the neighboring stroke edges."""
    if edge.bond.display == Display.WEDGE_END:
        a, b, node = b, a, edge.begin
    else:
        node = edge.end
    if node in graph.labels or len(graph.incident[node]) != 3:
        return ()
    normal = (a - b).unit().right()
    corners: dict[int, Vec] = {}
    for other in graph.incident[node]:
        if (
            other is edge
            or other.stroke_order != BondOrder.SINGLE
            or other.bond.display != Display.SOLID
        ):
            continue
        v = other.direction(node)
        side = 1 if v.dot(normal) > 0 else -1
        radius = (other.bond.line_width or style.line_width) / 2
        start = b + normal * (side * bold * 0.75)
        end = a + normal * (side * width / 2)
        flank = end - start
        cross = flank.cross(v)
        if abs(cross) < 1e-6:
            continue
        t = (b - v.right() * (side * radius) - start).cross(v) / cross
        corner = start + flank * t
        if (corner - b).length < min(bold * 2, other.vector.length / 2):
            corners[side] = corner
    if len(corners) < 2:
        return ()
    tip = normal * (width / 2)
    return (a + tip, corners[1], b, corners[-1], a - tip)


def miter(style: DrawingStyle, graph: Network, node: Node) -> Vec | None:
    """Intersection of the outer pen edges, including obtuse internal joins."""
    edges = graph.incident[node]
    if len(edges) != 2 or node in graph.labels:
        return None
    a, b = edges
    u, v = a.direction(node), b.direction(node)
    sine = abs(u.cross(v))
    if sine < 1e-6:
        return None
    r = (a.bond.line_width or style.line_width) / 2
    s = (b.bond.line_width or style.line_width) / 2
    offset = (u * s + v * r) * (1 / sine)
    if offset.length > 4 * max(r, s):
        return None
    return graph.points[node] - offset


def outer_corner(
    style: DrawingStyle, graph: Network, edge: Edge, node: Node, width: float
) -> tuple[Vec, ...]:
    """Complete this stroke's half of a sharp corner, keeping its own color."""
    if node in graph.labels or len(graph.incident[node]) != 2:
        return ()
    first, second = graph.incident[node]
    other = second if first is edge else first
    if other.bond.display != edge.bond.display or other.stroke_order != edge.stroke_order:
        return ()
    if (other.bond.line_width or style.line_width) != width:
        return ()
    u, v = edge.direction(node), other.direction(node)
    cross = u.cross(v)
    if abs(cross) < 1e-6:
        return ()
    cosine = u.dot(v)
    # The first dash takes the corner. The final dash ends with a flat cap.
    dashed = (
        edge.bond.display == Display.DASH
        and edge.stroke_order == BondOrder.AROMATIC
        and edge.begin is node
    )
    solid = edge.bond.display == Display.SOLID and edge.stroke_order == BondOrder.SINGLE
    if not (dashed or (solid and cosine > 0)):
        return ()
    reach = width / 2 * (1 + cosine) / abs(cross)
    if reach > min(1.5 * width, edge.vector.length / 2, other.vector.length / 2):
        return ()
    center = graph.points[node]
    side = center + u.right() * (-width / 2 if cross > 0 else width / 2)
    tip = miter(style, graph, node)
    return (center, side, tip) if tip is not None else ()
