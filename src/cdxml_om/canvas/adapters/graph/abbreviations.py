"""Expandable definitions live in a local plane independent of the label's scale."""

from __future__ import annotations

from math import cos, isclose, pi, sin

from cdxml_om._generated.creation import BondValues, NodeValues
from cdxml_om._generated.enums import BondOrder, NodeType
from cdxml_om._generated.models import Bond, Fragment, Node

from ...chemistry import DefinitionSource
from ...coordinates import Point


def _definition(name: str) -> tuple[list[Point], list[tuple[int, int, BondOrder | None]]]:
    length = 14.4
    points: list[Point] = [(-length, 0)]
    links: list[tuple[int, int, BondOrder | None]] = [(0, 1, None)]
    if name == "Ph":
        for i in range(6):
            points.append(((1 - cos(i * pi / 3)) * length, sin(i * pi / 3) * length))
            order = BondOrder.DOUBLE if i % 2 else BondOrder.SINGLE
            links.append((1 + i, 1 + (i + 1) % 6, order))
    else:
        points.append((0, 0))
        angles = (-pi / 3, pi / 3) if name == "iPr" else (-pi / 2, 0.0, pi / 2)
        for a in angles:
            links.append((1, len(points), None))
            points.append((length * cos(a), length * sin(a)))
    return points, links


def expand(node: Node, name: str) -> None:
    points, links = _definition(name)
    fragment = node.fragments.create()
    rows = [NodeValues(position=p) for p in points]
    rows[0]["node_type"] = NodeType.EXTERNAL_CONNECTION_POINT
    atoms = fragment.nodes.create_many(rows)
    fragment.bonds.create_many(
        [BondValues(begin=atoms[a], end=atoms[b], order=order) for a, b, order in links]
    )


def matches_definition(fragment: Fragment, name: str) -> bool:
    """Protect external changes to a previously generated private graph."""
    if fragment.has_extra_data(Fragment.id.property_id):
        return False
    points, links = _definition(name)
    atoms, bonds = tuple(fragment.nodes), tuple(fragment.bonds)
    if len(atoms) != len(points) or len(bonds) != len(links):
        return False
    if len(fragment.children) != len(atoms) + len(bonds):
        return False
    for i, (node, (x, y)) in enumerate(zip(atoms, points, strict=True)):
        p = node.position
        kind = NodeType.EXTERNAL_CONNECTION_POINT if not i else NodeType.ELEMENT
        if (
            p is None
            or not isclose(p.x, x, abs_tol=1e-9)
            or not isclose(p.y, y, abs_tol=1e-9)
            or node.node_type is not kind
            or node.__cdxml_has_children__()
            or node.has_extra_data(
                Node.id.property_id, Node.position.property_id, Node.node_type.property_id
            )
        ):
            return False
    return all(
        bond.begin is atoms[a]
        and bond.end is atoms[b]
        and bond.order == (order or BondOrder.SINGLE)
        and not bond.__cdxml_has_children__()
        and not bond.has_extra_data(
            Bond.id.property_id,
            Bond.begin.property_id,
            Bond.end.property_id,
            Bond.order.property_id,
        )
        for bond, (a, b, order) in zip(bonds, links, strict=True)
    )


def definition_source(fragment: Fragment, name: str) -> DefinitionSource:
    """Only a pristine, self-contained private graph is recoverable from its name."""
    if not matches_definition(fragment, name):
        return DefinitionSource.CUSTOM
    members = {fragment, *fragment.nodes, *fragment.bonds}
    if any(
        link.source not in members
        for item in members
        for link in fragment.document.references_to(item)
    ):
        return DefinitionSource.REFERENCED
    return DefinitionSource.TEMPLATE
