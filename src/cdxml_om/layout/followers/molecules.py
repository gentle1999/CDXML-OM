"""Capture a connected neighborhood once, including labels on related reactions."""

from cdxml_om._generated.models import Bond, Fragment
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations import GeometryEdit
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.page import PagePlan, Scope
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.page.measure import measure_scope
from cdxml_om.geometry.structure.network import Neighborhood, Network
from cdxml_om.geometry.structure.tags import TrackOrigin

from ..plan import Adjustment, Layout
from .labels import follow_nodes, place_attachments
from .neighborhood import affected


def measure_fragment(fragment: Fragment) -> BoundingBox | None:
    """Use the page graph while including only the ink owned by the fragment."""
    return measure_scope(fragment.document.__cdxml_drawing__(fragment).page(fragment), fragment)


def molecular_motion(
    participants: list[CDXMLElement], before: GeometrySource, edit: GeometryEdit | None = None
) -> tuple[list[CDXMLElement], Adjustment]:
    # A crossing stroke can change another fragment's ink. Only actual vertex
    # owners can request label cleanup in their own fragment or reaction step.
    fragments = {
        vertex.parent
        for item in participants
        for vertex in controls_for(item).graph_inputs()
        if isinstance(vertex.parent, Fragment)
    }
    cleanup = {
        node
        for fragment in fragments
        for node in fragment.document.__cdxml_label_cleanup__(fragment)
    }
    regions: dict[Network, Neighborhood] = {}
    owners = affected(participants, before, regions)
    graphs = {before.page(item).graph: item for item in participants}
    moving: set[Scope | None] = {outer_sheet(item) for item in participants} if cleanup else set()
    related: dict[Scope, PagePlan] = {}
    for node in cleanup:
        graph = before.page(node).graph
        if node not in graph.points:
            continue
        if graph not in regions:
            regions[graph] = Neighborhood(set(), set(), set())
            graphs[graph] = node
            if (root := outer_sheet(node)) is not None and root not in moving:
                related[root] = before.page(root)
        regions[graph].nodes.add(node)
        owners.append(node)

    # The proposed pen can change which side of the minimum-spacing
    # threshold applies. Measure the old track before exposing new pen values.
    track_gaps: dict[Bond, float] = {}
    if edit and edit.strokes:
        changed = {stroke.owner for stroke in edit.strokes if isinstance(stroke.owner, Bond)}
        for graph, region in regions.items():
            for bond in changed.intersection(region.edges):
                if bond.object_tags:
                    track_gaps[bond] = TrackOrigin.separation(graph.edges[bond])

    def follow(layout: Layout) -> None:
        placed = {
            old: place_attachments(layout, old, region, edit) for old, region in regions.items()
        }
        for previous in related.values():
            layout.follow_sheet(previous)
        for old, member in graphs.items():
            follow_nodes(
                layout, old, layout.graph(member), regions[old], track_gaps, placed[old], edit
            )

    return owners, follow
