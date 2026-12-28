"""Place node labels and reserve their contact geometry before placing any bond."""

from __future__ import annotations

from dataclasses import dataclass
from math import pi

from cdxml_om._generated.enums import BondOrder, NodeType
from cdxml_om._generated.models import Bond, Node, Text
from cdxml_om.core.geometry import BoundingBox

from ..paths import Line
from ..primitives import Vec, bounds, expand, union
from ..style import DrawingStyle
from ..text.ink import LabelInk
from ..text.placement import Placement, atom_label, place_text
from ..visibility import label_charge, label_doublet, visible
from .network import Network, spacing


@dataclass(frozen=True, slots=True)
class Attachment:
    strokes: tuple[Line, ...]
    frame: BoundingBox


def _flanks(graph: Network, node: Node) -> tuple[Vec, ...]:
    edges = graph.incident.get(node, ())
    if len(edges) >= 2 and (node.num_hydrogens or node.isotope):
        return tuple(edge.direction(node) for edge in edges)
    return ()


def _implicit_label(
    style: DrawingStyle, graph: Network, node: Node
) -> Placement | Attachment | None:
    if node.texts or node not in graph.points:
        return None
    center = graph.points[node]
    # A saved baseline is authoritative. An implicit terminal label sits
    # halfway between the two parallel tracks, even on a slanted branch.
    if (edges := graph.incident.get(node)) and len(edges) == 1:
        edge = edges[0]
        if edge.bond.order == BondOrder.DOUBLE and (side := graph.side(edge)):
            center = center + edge.vector.unit().right() * (side * spacing(edge) / 2)
    label = atom_label(
        style,
        node,
        center,
        graph.degree(node),
        charge=label_charge(node),
        doublet=label_doublet(node),
        neighbor=graph.neighbor(node),
        flanks=_flanks(graph, node),
        acceptor=all(
            edge.end is node and edge.bond.order == BondOrder.DATIVE
            for edge in graph.incident.get(node, ())
        ),
    )
    if label or node.node_type is not NodeType.MULTI_ATTACHMENT:
        return label
    # An invisible bond also suppresses the standalone asterisk.
    if any(
        ref.property_id in (Bond.begin.property_id, Bond.end.property_id)
        for ref in node.document.references_to(node)
    ):
        return None
    radius = 4 * style.line_width
    offsets = (Vec(0, radius).rotate(angle) for angle in (0, -pi / 3, pi / 3))
    return Attachment(
        tuple(Line(center - p, center + p) for p in offsets), expand(bounds([center]), radius)
    )


@dataclass(frozen=True, slots=True)
class NodeLabels:
    explicit: tuple[tuple[Text, Placement], ...] = ()
    generated: Placement | Attachment | None = None


def place_node(
    style: DrawingStyle,
    graph: Network,
    node: Node,
) -> NodeLabels:
    """Resolve one representation and store its contact area on this pass's graph."""
    graph.labels.pop(node, None)
    if not node.texts:
        mark = _implicit_label(style, graph, node)
        if isinstance(mark, Placement):
            graph.labels[node] = mark.ink
        return NodeLabels(generated=mark)
    neighbor = graph.neighbor(node)
    flanks = _flanks(graph, node)
    labels: list[tuple[Text, Placement]] = []
    for text in node.texts:
        with style.reading(text):
            if visible(text, style=style):
                plan = place_text(style, text, node, neighbor=neighbor, flanks=flanks)
                if plan:
                    labels.append((text, plan))
    if labels:
        graph.labels[node] = (
            labels[0][1].ink if len(labels) == 1 else LabelInk(union(p.ink.box for _, p in labels))
        )
    return NodeLabels(tuple(labels))
