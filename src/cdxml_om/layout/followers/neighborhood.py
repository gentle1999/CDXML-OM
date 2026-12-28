"""Follow the same molecular dependencies as the page used for drawing."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from cdxml_om._generated.models import Bond, Node
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.structure.network import Neighborhood, Network


def affected(
    owners: Iterable[CDXMLElement],
    before: GeometrySource,
    regions: dict[Network, Neighborhood] | None = None,
) -> list[CDXMLElement]:
    """Collect changed ink and its containers, including marks in other fragments."""
    result = dict.fromkeys(owners)
    seeds: dict[Network, set[Node | Bond]] = defaultdict(set)
    for owner in tuple(result):
        for item in controls_for(owner).graph_inputs():
            seeds[before.page(item).graph].add(item)
    for graph, vertices in seeds.items():
        neighborhood = graph.neighborhood(vertices)
        if regions is not None:
            regions[graph] = neighborhood
        for member in (*neighborhood.nodes, *neighborhood.marks):
            if (parent := member.parent) is not None:
                result[parent] = None
    return list(result)
