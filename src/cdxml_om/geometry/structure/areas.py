"""Order a molecular area's basis along its one closed boundary."""

from __future__ import annotations

from collections import defaultdict

from cdxml_om._generated.models import Bond, ColoredMolecularArea, Node

from ..primitives import Vec
from .network import Network


def perimeter(graph: Network, area: ColoredMolecularArea) -> list[Vec]:
    adjacent: dict[Node, list[Node]] = defaultdict(list)
    nodes: list[Vec] = []
    for obj in area.basis_objects:
        if isinstance(obj, Bond) and obj in graph.edges:
            edge = graph.edges[obj]
            adjacent[edge.begin].append(edge.end)
            adjacent[edge.end].append(edge.begin)
        elif isinstance(obj, Node) and obj in graph.points:
            nodes.append(graph.points[obj])
        else:
            return []
    if not adjacent:
        return nodes
    if any(len(pair) != 2 for pair in adjacent.values()):
        return []
    # BasisObjects are often in bond ID order, not polygon order.
    vertex = next(iter(adjacent))
    visited: set[Node] = set()
    polygon: list[Vec] = []
    while vertex not in visited:
        visited.add(vertex)
        polygon.append(graph.points[vertex])
        a, b = adjacent[vertex]
        vertex = b if a in visited else a
    return polygon if len(visited) == len(adjacent) else []
