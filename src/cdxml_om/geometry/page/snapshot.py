"""Immutable inspection of effective page coordinates, including derived components."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from cdxml_om._generated.models import (
    Bond,
    Fragment,
    Group,
    Node,
    Page,
    PlasmidMap,
    Table,
    Text,
    TLCPlate,
)
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement

from ..components.plasmid import Caption, Marker, PlasmidDrawing
from ..components.table import TableDrawing
from ..components.tlc import PlateDrawing
from ..graphics.shapes import Shape
from ..graphics.strokes import Drawing
from ..primitives import Vec, bounds, expand, union
from ..structure.bonds import BondGeometry
from ..structure.labels import NodeLabels
from ..style import GeometryIssue
from ..text.metrics import TextLine
from ..text.placement import Placement
from ..visibility import Scope
from .measure import measure_scope
from .resolve import Geometry, PagePlan
from .selection import Item


@dataclass(frozen=True, slots=True)
class ResolvedItem:
    """Effective geometry in the local page's points, before device compensation.

    The controlling object supplies the location. A derived label can get its
    text from a different object. Use coordinates_of(item) for the saved fields.
    The frame includes any crop allowance, while ink is the contact estimate.
    """

    container: Scope
    controlled_by: CDXMLElement
    frame: BoundingBox | None
    anchor: Point2D | None = None
    ink: BoundingBox | None = None
    head: Point2D | None = None
    tail: Point2D | None = None
    text: str | None = None
    text_source: CDXMLElement | None = None
    tail_source: CDXMLElement | None = None


@dataclass(frozen=True, slots=True)
class ResolvedPage:
    """A read-only result keyed by OM identity, including objects without IDs.

    Cells use their own coordinate systems and connectivity. A bond can be
    present in connections and absent from items when its ends cannot be drawn.
    """

    page: Page
    bounds: BoundingBox | None
    items: Mapping[CDXMLElement, ResolvedItem]
    connections: Mapping[Bond, tuple[Node, Node]]
    cells: Mapping[Page, ResolvedPage]
    issues: tuple[GeometryIssue, ...]

    def __getitem__(self, item: CDXMLElement) -> ResolvedItem:
        return self.items[item]


def _point(p: Vec) -> Point2D:
    return Point2D(p.x, p.y)


def _text(rows: tuple[TextLine, ...]) -> str:
    return "\n".join("".join(span.text for span in row.spans) for row in rows)


def _label(
    owner: Scope,
    source: Text,
    content: Placement | TextLine,
    *,
    placement: CDXMLElement | None = None,
    value: CDXMLElement | None = None,
) -> ResolvedItem:
    if isinstance(content, Placement):
        frame, ink = content.frame, content.ink.box
        rows = content.rows
        placement = placement or content.anchored_to
    else:
        frame = ink = content.ink
        rows = (content,)
    return ResolvedItem(
        owner,
        placement or source,
        frame,
        _point(rows[0].origin),
        ink,
        text=_text(rows),
        text_source=value or source,
    )


Entry = tuple[CDXMLElement, ResolvedItem]


def _nodes(owner: Scope, node: Node, labels: NodeLabels, center: Vec) -> Iterator[Entry]:
    boxes = [bounds((center,))]
    if labels.highlight:
        boxes.append(labels.highlight.frame)
    value = None
    for text, placed in labels.explicit:
        yield text, _label(owner, text, placed)
        boxes.append(placed.frame)
    if labels.generated:
        boxes.append(labels.generated.frame)
        if isinstance(labels.generated, Placement):
            value = _text(labels.generated.rows)
    yield (
        node,
        ResolvedItem(
            owner,
            node,
            union(boxes),
            _point(center),
            text=value,
            text_source=node if value is not None else None,
        ),
    )


def _caption(owner: Scope, parent: CDXMLElement, caption: Caption) -> Iterator[Entry]:
    if caption.source is not None:
        driver = parent if caption.automatic else None
        yield (
            caption.source,
            _label(owner, caption.source, caption.content, placement=driver, value=driver),
        )


def _map(owner: Scope, item: PlasmidMap, drawing: PlasmidDrawing) -> Iterator[Entry]:
    center = _point(drawing.ring.center)
    yield item, ResolvedItem(owner, drawing.center_source, drawing.frame, center)
    if drawing.circle is not None:
        yield drawing.circle, ResolvedItem(owner, drawing.center_source, drawing.ring_frame, center)
    for caption in drawing.labels:
        yield from _caption(owner, item, caption)
    for part in drawing.parts:
        if not isinstance(part, Marker):
            yield part.source, ResolvedItem(owner, part.source, part.drawing.frame)
            continue
        marker = part.source
        yield marker, ResolvedItem(owner, marker, part.frame, _point(part.anchor))
        if part.label:
            yield from _caption(owner, marker, part.label)
        for curve, path in part.curves:
            yield curve, ResolvedItem(owner, curve, path.frame)
        for leader in part.leaders:
            if leader.source is not None:
                start, end = leader.segment.start, leader.segment.end
                box = expand(bounds((start, end)), leader.width / 2)
                tail = (part.label.source or marker) if part.label else leader.source
                yield (
                    leader.source,
                    ResolvedItem(
                        owner, marker, box, head=_point(start), tail=_point(end), tail_source=tail
                    ),
                )


def _plate(owner: Scope, item: TLCPlate, drawing: PlateDrawing) -> Iterator[Entry]:
    yield item, ResolvedItem(owner, item, drawing.frame)
    for lane in drawing.lanes:
        ticks = bounds((lane.tick.start, lane.tick.end))
        frame = union((ticks, *(spot.frame for spot in lane.spots)))
        yield lane.source, ResolvedItem(owner, item, frame)
        for spot in lane.spots:
            yield spot.source, ResolvedItem(owner, spot.source, spot.frame, _point(spot.center))
            label = spot.label
            if label and label.source:
                resolved = _label(
                    owner,
                    label.source,
                    label.line,
                    value=spot.source,
                    placement=spot.source if label.automatic else label.source,
                )
                yield label.source, resolved
                if label.tag:
                    yield label.tag, resolved


def _entries(plan: PagePlan, item: Item, drawing: Geometry) -> Iterator[Entry]:
    owner = plan.contents.owner_of(item)
    if isinstance(drawing, NodeLabels):
        if isinstance(item, Node) and (point := plan.graph.points.get(item)) is not None:
            yield from _nodes(owner, item, drawing, point)
    elif isinstance(drawing, Placement) and isinstance(item, Text):
        yield item, _label(owner, item, drawing)
    elif isinstance(drawing, PlasmidDrawing) and isinstance(item, PlasmidMap):
        yield from _map(owner, item, drawing)
    elif isinstance(drawing, PlateDrawing) and isinstance(item, TLCPlate):
        yield from _plate(owner, item, drawing)
    elif isinstance(drawing, TableDrawing) and isinstance(item, Table):
        yield item, ResolvedItem(owner, item, drawing.frame)
        for cell in drawing.cells:
            box = bounds((cell.origin, cell.origin + Vec(cell.width, cell.height)))
            yield cell.page, ResolvedItem(owner, cell.page, box, _point(cell.origin))
    elif isinstance(drawing, Drawing) and (endpoints := drawing.endpoints):
        yield (
            item,
            ResolvedItem(
                owner,
                item,
                drawing.frame,
                head=_point(endpoints.end),
                tail=_point(endpoints.start),
                tail_source=item,
            ),
        )
    elif isinstance(drawing, Shape):
        yield item, ResolvedItem(owner, item, drawing.frame, _point(drawing.center))
    elif isinstance(drawing, BondGeometry):
        yield item, ResolvedItem(owner, item, drawing.frame, ink=drawing.ink)
    else:
        yield item, ResolvedItem(owner, item, drawing.frame)


def resolved_items(plan: PagePlan) -> Iterator[Entry]:
    """Include the attachment controllers used for direct geometry editing."""
    for item, drawing in plan.layers():
        yield from _entries(plan, item, drawing)


def resolve_item(plan: PagePlan, target: CDXMLElement) -> ResolvedItem | None:
    """Resolve only the owning mark, with the same projection as a page snapshot.

    A caption can be an independent page member or part of an atom, plate
    or map. Never retain a second cache past PagePlan.invalidate().
    """
    item = plan.contents.host(target)
    if item is not None and (drawing := plan.resolve(item)) is not None:
        return next((entry for key, entry in _entries(plan, item, drawing) if key is target), None)
    return None


def _containers(plan: PagePlan, parent: Scope) -> Iterator[Entry]:
    for member in plan.contents.children(parent):
        if isinstance(member, (Group, Fragment)) and not plan.contents.hidden(member):
            with plan.style.reading(member):
                yield member, ResolvedItem(parent, member, measure_scope(plan, member))
            yield from _containers(plan, member)


def snapshot(
    page: Page,
    plan: PagePlan,
    cached: dict[Page, ResolvedPage],
    added: set[Page] | None = None,
) -> ResolvedPage:
    if page in cached:
        return cached[page]
    items = dict(resolved_items(plan))
    items.update(_containers(plan, page))
    measured = None
    with plan.style.reading(page):
        measured = measure_scope(plan, page)
    links = {bond: (edge.begin, edge.end) for bond, edge in plan.graph.edges.items()}
    cells = {cell: snapshot(cell, child, cached, added) for cell, child in plan.cells.items()}
    if added is not None:
        added.add(page)
    cached[page] = ResolvedPage(
        page,
        measured,
        MappingProxyType(items),
        MappingProxyType(links),
        MappingProxyType(cells),
        plan.issues,
    )
    return cached[page]


def resolve_page(page: Page) -> ResolvedPage:
    """Resolve the current OM without writing coordinates or generating SVG."""
    return page.document.__cdxml_drawing__(page).snapshot(page)
