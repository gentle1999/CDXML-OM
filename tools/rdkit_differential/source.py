"""Extract the supported graph subset from a CDXML-OM document."""

from __future__ import annotations

import math

from cdxml_om import (
    AltGroup,
    BondDisplay,
    BondOrder,
    BondStereochemistry,
    CDXMLDocument,
    Fragment,
    Group,
    NodeStereochemistry,
    NodeType,
    Point2D,
    Radical,
)

from .graphs import ExtractionNotice, GraphAtom, GraphBond, GraphExtraction, MolecularGraph
from .matching import MAX_GRAPH_ATOMS

_BOND_ORDER_NAMES = {
    int(BondOrder.SINGLE): "single",
    int(BondOrder.DOUBLE): "double",
    int(BondOrder.TRIPLE): "triple",
    int(BondOrder.AROMATIC): "aromatic",
}


def _fragment_graph(
    fragment: Fragment,
) -> tuple[MolecularGraph | None, tuple[ExtractionNotice, ...]]:
    nodes = fragment.nodes.all()
    fragment_id = fragment.id
    label = str(fragment_id) if fragment_id is not None else None
    if not nodes:
        return None, (ExtractionNotice("empty-fragment", "fragment contains no atom nodes"),)
    if len(nodes) > MAX_GRAPH_ATOMS:
        return None, (
            ExtractionNotice(
                "graph-size-limit",
                f"fragment has {len(nodes)} atoms; the comparison limit is {MAX_GRAPH_ATOMS}",
            ),
        )

    reasons: list[str] = []
    atoms: list[GraphAtom] = []
    indexes: dict[int, int] = {}
    for index, node in enumerate(nodes):
        if node.node_type != NodeType.ELEMENT:
            reasons.append(f"node {node.id!r} has unsupported type {node.node_type}")
            continue
        atomic_number = int(node.element)
        if not 1 <= atomic_number <= 118:
            reasons.append(f"node {node.id!r} has unsupported atomic number {atomic_number}")
            continue
        position: tuple[float, float] | None = None
        value: Point2D | None = node.position
        if value is not None and math.isfinite(value.x) and math.isfinite(value.y):
            position = (value.x, value.y)
        atoms.append(
            GraphAtom(
                atomic_number=atomic_number,
                formal_charge=int(node.charge),
                isotope=int(node.isotope),
                position=position,
            )
        )
        indexes[id(node)] = index
        if node.as_value not in {NodeStereochemistry.N, NodeStereochemistry.U}:
            reasons.append(f"node {node.id!r} has stereo {node.as_value}, which is not compared")
        if node.radical != Radical.VALUE_NONE:
            reasons.append(f"node {node.id!r} has radical metadata, which is not compared")

    bonds: list[GraphBond] = []
    seen_edges: set[tuple[int, int]] = set()
    for bond in fragment.bonds:
        begin = bond.begin
        end = bond.end
        begin_index = indexes.get(id(begin))
        end_index = indexes.get(id(end))
        if begin_index is None or end_index is None:
            reasons.append(f"bond {bond.id!r} has an endpoint outside the supported atom set")
            continue
        order = _BOND_ORDER_NAMES.get(int(bond.order))
        if order is None:
            reasons.append(f"bond {bond.id!r} has unsupported order {bond.order}")
            continue
        edge = (min(begin_index, end_index), max(begin_index, end_index))
        if begin_index == end_index:
            reasons.append(f"bond {bond.id!r} is a self-edge")
            continue
        if edge in seen_edges:
            reasons.append(f"bond {bond.id!r} duplicates an atom pair")
            continue
        seen_edges.add(edge)
        bonds.append(GraphBond(begin_index, end_index, order))
        if bond.display != BondDisplay.SOLID:
            reasons.append(
                f"bond {bond.id!r} has display/stereo {bond.display}, which is not compared"
            )
        if bond.bs not in {BondStereochemistry.N, BondStereochemistry.U}:
            reasons.append(f"bond {bond.id!r} has stereo {bond.bs}, which is not compared")

    if reasons:
        return None, tuple(ExtractionNotice("unsupported-semantics", reason) for reason in reasons)
    return MolecularGraph(label, tuple(atoms), tuple(bonds)), ()


def _fragments_inside_label_group(group: Group | AltGroup) -> list[Fragment]:
    """Collect fragments nested in a label alternative, including nested groups."""
    fragments = list(group.fragments)
    for nested_group in group.groups:
        fragments.extend(_fragments_inside_label_group(nested_group))
    if isinstance(group, Group):
        for nested_alt_group in group.alt_groups:
            fragments.extend(_fragments_inside_label_group(nested_alt_group))
    return fragments


def _fragments_in_alt_group(alt_group: AltGroup) -> list[Fragment]:
    """Collect alternative fragments, which are not independent molecules."""
    return _fragments_inside_label_group(alt_group)


def _independent_group_fragments(group: Group) -> tuple[list[Fragment], list[Fragment]]:
    """Separate ordinary group molecules from nested alternative label graphs."""
    fragments = list(group.fragments)
    label_fragments: list[Fragment] = []
    for nested_group in group.groups:
        nested_fragments, nested_labels = _independent_group_fragments(nested_group)
        fragments.extend(nested_fragments)
        label_fragments.extend(nested_labels)
    for alt_group in group.alt_groups:
        label_fragments.extend(_fragments_in_alt_group(alt_group))
    return fragments, label_fragments


def extract_cdxml_graphs(document: CDXMLDocument) -> GraphExtraction:
    """Extract ordinary molecules and flag non-independent label alternatives."""
    graphs: list[MolecularGraph] = []
    notices: list[ExtractionNotice] = []
    fragments: list[Fragment] = []
    nested_label_fragments: list[Fragment] = []
    for page in document.pages:
        fragments.extend(page.fragments)
        for group in page.groups:
            group_fragments, group_label_fragments = _independent_group_fragments(group)
            fragments.extend(group_fragments)
            nested_label_fragments.extend(group_label_fragments)
        for alt_group in page.alt_groups:
            nested_label_fragments.extend(_fragments_in_alt_group(alt_group))

    handled_ids = {id(fragment.raw_element) for fragment in (*fragments, *nested_label_fragments)}
    unhandled_fragments = [
        fragment
        for fragment in document.find(Fragment)
        if id(fragment.raw_element) not in handled_ids
    ]

    if nested_label_fragments:
        notices.append(
            ExtractionNotice(
                "nested-label-fragment",
                f"{len(nested_label_fragments)} fragment(s) inside AltGroup label alternatives "
                "are not treated as independent molecules",
            )
        )
    for fragment in unhandled_fragments:
        parent = fragment.raw_element.getparent()
        parent_tag = parent.tag if parent is not None and isinstance(parent.tag, str) else None
        if parent_tag == "n":
            code = "node-expansion-fragment"
            message = (
                f"fragment {fragment.id!r} is nested under a node and may represent an "
                "abbreviation expansion, not an independent molecule"
            )
        else:
            code = "unhandled-nested-fragment"
            message = (
                f"fragment {fragment.id!r} has an unsupported nesting context "
                f"({parent_tag or 'unknown parent'})"
            )
        notices.append(ExtractionNotice(code, message))
    for fragment in fragments:
        graph, fragment_notices = _fragment_graph(fragment)
        notices.extend(fragment_notices)
        if graph is not None:
            graphs.append(graph)

    if (
        len(document.reaction_schemes)
        or len(document.arrows)
        or any(len(page.reaction_steps) for page in document.pages)
    ):
        notices.append(
            ExtractionNotice(
                "reaction-roles-not-compared",
                "reaction steps, arrows, and reactant/product roles are outside this subset",
            )
        )
    return GraphExtraction(
        len(fragments),
        tuple(graphs),
        tuple(notices),
        nested_label_fragment_count=len(nested_label_fragments),
        unhandled_fragment_count=len(unhandled_fragments),
    )
