"""Place node labels and reserve their contact geometry before placing any bond."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import pi

from cdxml_om._generated.enums import BondOrder, ExternalConnectionType, NodeType
from cdxml_om._generated.models import Bond, Node, Text
from cdxml_om.core.geometry import BoundingBox

from ..coordinates.bindings import LABEL_SIZE
from ..paths import Line
from ..primitives import Vec, bounds, expand, shifted, union
from ..style import DrawingStyle
from ..text.ink import LabelInk
from ..text.placement import Placement, atom_label, place_text
from ..visibility import hidden_terminus, label_charge, label_doublet, visible
from .network import Network, spacing
from .strokes import Highlight


@dataclass(frozen=True, slots=True)
class Attachment:
    strokes: tuple[Line, ...]
    frame: BoundingBox
    bead: tuple[Vec, float] | None = None


def _flanks(graph: Network, node: Node) -> tuple[Vec, ...]:
    edges = graph.incident.get(node, ())
    if len(edges) >= 2 and (node.num_hydrogens or node.isotope):
        return tuple(edge.direction(node) for edge in edges)
    return ()


def _track_center(graph: Network, node: Node) -> Vec | None:
    """The midpoint of two off-axis parallel strokes at a terminal atom."""
    if (edges := graph.incident.get(node)) and len(edges) == 1:
        edge = edges[0]
        if edge.stroke_order == BondOrder.DOUBLE and (side := graph.side(edge)):
            return graph.points[node] + edge.vector.unit().right() * (side * spacing(edge) / 2)
    return None


def _implicit_label(
    style: DrawingStyle, graph: Network, node: Node
) -> Placement | Attachment | None:
    if node.texts or node not in graph.points:
        return None
    center = graph.points[node]
    if (
        node.node_type is NodeType.EXTERNAL_CONNECTION_POINT
        and node.external_connection_type is ExternalConnectionType.POLYMER_BEAD
    ):
        size = style.coords.get(node, LABEL_SIZE) or style.coords.get(style.root, LABEL_SIZE) or 10
        radius = 0.75 * size + 2 * style.line_width
        return Attachment(
            (), expand(bounds([center]), radius + style.line_width / 2), (center, radius)
        )
    track_center = _track_center(graph, node)
    label = atom_label(
        style,
        node,
        track_center or center,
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
    if label and track_center:
        return replace(label, track_center=track_center)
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
    highlight: Highlight | None = None


def place_node(
    style: DrawingStyle,
    graph: Network,
    node: Node,
) -> NodeLabels:
    """Resolve one representation and store its contact area on this pass's graph."""

    def highlight(text: Text | None = None, plan: Placement | None = None) -> Highlight | None:
        if node.highlight_color is None or node not in graph.points:
            return None
        radius = Highlight.pen(
            style, node.line_width or style.line_width, node.bold_width or style.bold_width
        )
        ink = graph.labels.get(node)
        box = ink.box if ink else None
        single = False
        if plan:
            single = sum(len(s.text) for row in plan.rows for s in row.spans) == 1
            if not plan.rotation:
                # Bond contact may cover only the adjacent glyph. Highlight
                # the complete label, including its hydrogens and scripts.
                saved = style.coords.box(text) if text is not None else None
                if saved and plan.track_center:
                    saved = shifted(saved, plan.track_center - graph.points[node])
                box = saved or union(row.ink for row in plan.rows)
        return Highlight.atom(graph.points[node], radius, box, single=single)

    graph.labels.pop(node, None)
    if hidden_terminus(node):
        return NodeLabels()
    if not node.texts:
        mark = _implicit_label(style, graph, node)
        if isinstance(mark, Placement):
            graph.labels[node] = mark.ink
        elif isinstance(mark, Attachment) and mark.bead:
            # The bond touches the inside of the bead rim from any angle.
            graph.labels[node] = LabelInk(
                mark.frame, radial_contact=mark.bead[1] - style.line_width / 2
            )
        return NodeLabels(
            generated=mark, highlight=highlight(plan=mark if isinstance(mark, Placement) else None)
        )
    neighbor = graph.neighbor(node)
    flanks = _flanks(graph, node)
    labels: list[tuple[Text, Placement]] = []
    for text in node.texts:
        with style.reading(text):
            if visible(text, style=style):
                plan = place_text(
                    style,
                    text,
                    node,
                    neighbor=neighbor,
                    flanks=flanks,
                    track_center=_track_center(graph, node) if len(node.texts) == 1 else None,
                )
                if plan:
                    labels.append((text, plan))
    if labels:
        graph.labels[node] = (
            labels[0][1].ink if len(labels) == 1 else LabelInk(union(p.ink.box for _, p in labels))
        )
    return NodeLabels(
        tuple(labels), highlight=highlight(*labels[0]) if len(labels) == 1 else highlight()
    )
