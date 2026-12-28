"""Follow molecular attachments without changing the text or its formatting."""

from __future__ import annotations

from collections.abc import Mapping

from cdxml_om._generated.models import Bond, Node, ObjectTag, Text
from cdxml_om.core.elements import element_symbol
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.operations import GeometryEdit
from cdxml_om.geometry.operations.controls import TextControls
from cdxml_om.geometry.operations.transform import midpoint
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.label_motion import center_symbol as _center_symbol
from cdxml_om.geometry.structure.label_motion import element_offset, rotated_offset, terminal_offset
from cdxml_om.geometry.structure.network import Edge, Neighborhood, Network
from cdxml_om.geometry.structure.tags import TrackOrigin
from cdxml_om.geometry.text.metrics import measure_text

from ..plan import Adjustment, Layout
from .anchors import swing


def follow_element(node: Node, text: Text) -> Adjustment:
    """Keep the contacting letter centered if the editor replaces the atom label."""
    symbol = element_symbol(node.element, node.isotope)
    previous = text.plain_text

    def adjust(layout: Layout) -> None:
        if text.plain_text == previous or layout.coords.anchor(text) is None:
            return
        delta = Vec(element_offset(node, text, symbol, layout.coords), 0)
        layout.translate(text, delta)
        if layout.box(text) and (box := measure_text(text, style=layout.style(text))):
            layout.resize(text, box)

    return adjust


def _move_tag(
    layout: Layout,
    tag: ObjectTag,
    old: Edge,
    new: Edge,
    edit: GeometryEdit | None,
    gap: float | None,
) -> None:
    if not layout.coords.tracks(tag) or (edit and layout.coords.offset(tag) is not None):
        return
    mid = (old.a + old.b) * 0.5
    after = (new.a + new.b) * 0.5
    # A rigid translation cannot change the clearance or depend on the pen.
    rigid = gap is None and (new.vector - old.vector).length < 1e-9
    for text in tag.texts:
        if edit and text in edit.transforms:
            continue
        delta = after - mid
        if not rigid and layout.coords.automatic(tag) and (box := layout.box(text)) is not None:
            offset = midpoint(box) - mid
            if gap is None:
                gap = TrackOrigin.separation(old)
            origin = TrackOrigin(offset, old.vector.unit().right(), gap)
            delta += origin.at(new) - offset
        layout.translate(text, delta)


def _contact(graph: Network, node: Node) -> Vec | None:
    edges = graph.incident.get(node)
    if not edges or len(edges) != 1:
        return None
    edge = edges[0]
    return edge.vector if edge.begin is node else edge.vector * -1


def _carry_label(
    layout: Layout, edit: GeometryEdit | None, node: Node, text: Text, origin: Vec, point: Vec
) -> bool:
    """Apply the label's intrinsic scale or exact rigid motion, when present."""
    if not edit or not (move := edit.transforms.get(node)):
        return False
    if move.factor != 1:
        TextControls(text).scale_about(layout.coords, origin, point, move.factor)
        return True
    if (
        not move.degrees
        and not node.needs_clean
        and node.parent is not None
        and edit.transforms.get(node.parent) == move
    ):
        TextControls(text).drag(layout.coords, move)
        return True
    return False


def place_attachments(
    layout: Layout,
    old: Network,
    region: Neighborhood,
    edit: GeometryEdit | None,
) -> set[Text]:
    """Place upright pairs before measuring a bond to their second glyph.

    Scaling changes their advance. Even a drag can change it when the two
    sides round independently. Directional cleanup still needs the new graph.
    """
    placed: set[Text] = set()
    for node in region.nodes:
        if node.document.__cdxml_logical_label__(node) or not (text := old.attachment_label(node)):
            continue
        if edit and (text in edit.transforms or (text, BOX) in edit.fixed):
            continue
        move = edit.transforms.get(node) if edit else None
        if node.needs_clean and not (move and move.factor != 1):
            continue
        origin, anchor = old.points.get(node), layout.coords.anchor(node)
        if origin is None or anchor is None:
            continue
        point = Vec.of(anchor)
        if not _carry_label(layout, edit, node, text, origin, point):
            layout.translate(text, point - origin)
        placed.add(text)
    return placed


def follow_nodes(
    layout: Layout,
    old: Network,
    new: Network,
    region: Neighborhood,
    track_gaps: Mapping[Bond, float],
    placed: set[Text],
    edit: GeometryEdit | None = None,
) -> None:
    for node in region.nodes:
        origin = old.points.get(node)
        point = new.points.get(node)
        if origin is None or point is None:
            continue
        shift = point - origin
        move = edit.transforms.get(node) if edit else None
        # A projected explicit baseline and frame are solved once, after
        # all edits to this molecule and its reaction partners are known.
        captions = () if node.document.__cdxml_logical_label__(node) else node.texts
        for text in captions:
            if text in placed or (edit and (text in edit.transforms or (text, BOX) in edit.fixed)):
                continue
            if _carry_label(layout, edit, node, text, origin, point):
                continue
            if move and move.degrees:
                dx = rotated_offset(
                    text, node, _contact(old, node), _contact(new, node), layout.coords
                )
                layout.translate(text, shift + Vec(round(dx, 2), 0))
                continue
            dx = _center_symbol(text, node, origin, layout.coords)
            if shift.length:
                dx += terminal_offset(
                    text, node, _contact(old, node), _contact(new, node), layout.coords
                )
            layout.translate(text, shift + Vec(round(dx, 2), 0))
        for tag in node.object_tags:
            if not layout.coords.tracks(tag) or (edit and layout.coords.offset(tag) is not None):
                continue
            for text in tag.texts:
                if edit and text in edit.transforms:
                    continue
                delta = shift
                if layout.coords.automatic(tag) and (box := layout.box(text)) is not None:
                    delta += swing(node, text, old, new, box)
                layout.translate(text, delta)
    for bond in region.edges:
        before = old.edges[bond]
        after = new.edges.get(bond)
        if after is not None and after != before:
            for tag in bond.object_tags:
                _move_tag(layout, tag, before, after, edit, track_gaps.get(bond))
