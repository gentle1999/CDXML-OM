"""A selection of OM components and their live, sheet-local control geometry."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import InitVar, dataclass, field
from typing import TYPE_CHECKING

from cdxml_om._generated.models import (
    Arrow,
    Bond,
    ColoredMolecularArea,
    Curve,
    Graphic,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Text,
    TLCLane,
    TLCSpot,
)
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement

from ..coordinates import Coordinates
from ..coordinates.bindings import BOX, POSITION, XYZ
from ..coordinates.state import ControlKey, ControlRead, Handle
from ..page import Item, PagePlan, Scope, sheet
from ..page.measure import PlacementExtents, measure_scope
from ..page.snapshot import ResolvedItem, resolve_item
from ..primitives import Vec, bounds, corners, shifted, union
from ..structure.labels import NodeLabels
from .authored import authored_frame
from .context import GeometrySource
from .controls import controls_for
from .reference import ParentReference
from .relations import ancestors, structural_nodes
from .spaces import CoordinateSpace, cell_inputs, common_sheet, page_space, sheet_origin
from .transform import ZERO, Transform, midpoint, point2

if TYPE_CHECKING:
    from .poses import Poses

PageLookup = Callable[[CDXMLElement], PagePlan]


def _skeleton(
    items: tuple[CDXMLElement, ...],
) -> list[tuple[CDXMLElement, Iterator[Node]]] | None:
    """Only a wholly molecular selection pivots on its vertices, independent of ink."""
    parts: list[tuple[CDXMLElement, Iterator[Node]]] = []
    for item in items:
        vertices = controls_for(item).skeleton()
        if vertices is None:
            return None
        parts.append((item, vertices))
    return parts


def _node_extents(items: tuple[CDXMLElement, ...]) -> tuple[ControlKey, ...] | None:
    """An atom's own ink uses its point, degree and sole neighbor direction.

    The scheduler separately checks for shared frames, explicit placements
    and other pending styles. Include both coordinates because dropping a
    drawing point can expose the spatial fallback in the same batch.
    """
    vertices: set[Node] = set()
    for node in items:
        if not isinstance(node, Node):
            return None
        vertices.add(node)
        for ref in node.document.references_to(node):
            bond = ref.source
            if not isinstance(bond, Bond) or bond.parent is not node.parent:
                return None
            try:
                vertices.update((bond.begin, bond.end))
            except (CodecError, ReferenceResolutionError):
                return None
    return tuple((atom, slot) for atom in vertices for slot in (POSITION, XYZ))


def control_inputs(query: ControlRead) -> tuple[ControlKey, ...] | None:
    """Describe the same selection used by pivot(), including table-cell origins.

    A mixed selection uses its measured bounds even when all the individual
    anchors (for instance, two text baselines) are independently readable.
    """
    if query.measure_bounds:
        return _node_extents(query.items)
    if query.handle is Handle.ANCHOR and len(query.items) > 1 and _skeleton(query.items) is None:
        return None
    keys: list[ControlKey] = []
    for item in query.items:
        adapter = controls_for(item)
        if query.slot is not None and adapter.is_input(query.slot):
            keys.append((item, query.slot))
        elif query.handle and (sources := adapter.control_keys(query.handle)):
            keys.extend(sources)
        else:
            return None
    if query.handle:
        keys.extend(cell_inputs(query.items, outer=query.outer))
    return tuple(keys) or None


@dataclass(slots=True)
class Selection:
    items: tuple[CDXMLElement, ...]
    source: InitVar[GeometrySource | PageLookup]
    poses: Poses | None = field(default=None, kw_only=True)
    undo: ExitStack | None = field(default=None, kw_only=True)
    independent_frame: Callable[[Scope], bool] | None = field(default=None, kw_only=True)
    page: PageLookup = field(init=False)
    owner: Scope = field(init=False)
    coords: Coordinates = field(init=False)

    def __post_init__(self, source: GeometrySource | PageLookup) -> None:
        unique = dict.fromkeys(self.items)
        if not unique:
            raise MutationError("select at least one component")
        # Check for private definitions before reducing an ancestor and its descendants.
        self.owner = common_sheet(unique)
        if callable(source):
            # A read-only page lookup also carries its own coordinate view.
            self.page = source
            self.coords = source(self.owner).style.coords
        else:
            # Simple control reads do not need font tables, pens or a page plan.
            self.page = source.page
            self.coords = source.coords
        owners = set(unique)
        if len(unique) > 1:
            for obj in unique:
                if isinstance(obj, (Bond, ColoredMolecularArea)):
                    owners.update(structural_nodes(obj))
        self.items = tuple(obj for obj in unique if not any(p in owners for p in ancestors(obj)))

    @property
    def space(self) -> CoordinateSpace:
        return page_space(self.owner, self.coords)

    def _offset(self, item: CDXMLElement) -> Vec:
        if sheet(item) is self.owner:
            return ZERO
        return sheet_origin(item, self.coords, within=self.owner)[1]

    def local_motion(self, item: CDXMLElement, move: Transform) -> Transform:
        """Move the shared pivot into a cell without moving its border."""
        delta = self._offset(item)
        if delta == ZERO:
            return move
        return Transform(
            move.origin - delta,
            move.destination - delta,
            move.degrees,
            move.factor,
            point_digits=move.point_digits,
        )

    @property
    def single(self) -> CDXMLElement:
        if len(self.items) != 1:
            raise MutationError("this control requires a single component")
        return self.items[0]

    def detail(self, item: CDXMLElement) -> ResolvedItem | None:
        return resolve_item(self.page(item), item)

    @staticmethod
    def needs_controller(item: CDXMLElement) -> bool:
        # Only attachments and automatic captions can have a different controller.
        return isinstance(item, PlasmidMap) or (
            not isinstance(item, Scope) and not isinstance(item.parent, Scope)
        )

    def controller(self, item: CDXMLElement) -> CDXMLElement:
        if self.needs_controller(item) and (result := self.detail(item)):
            return result.controlled_by
        return item

    def require_control(self, item: CDXMLElement) -> None:
        driver = self.controller(item)
        if driver is not item and not (isinstance(item, PlasmidMap) and driver.parent is item):
            raise MutationError(
                f"{type(item).__name__} placement is controlled by {type(driver).__name__}"
            )

    def item_bounds(self, item: CDXMLElement) -> BoundingBox | None:
        if isinstance(item, Scope):
            measured = measure_scope(self.page(item), item)
            return measured if measured or isinstance(item, Page) else self.coords.box(item)
        if isinstance(item, (Node, PlasmidMarker, PlasmidRegion, TLCSpot, TLCLane)) or (
            isinstance(item, (Arrow, Graphic, Text)) and not isinstance(item.parent, Scope)
        ):
            if result := self.detail(item):
                return result.frame
        if isinstance(item, Item) and (mark := self.page(item).inspect(item)) is not None:
            if not isinstance(mark, NodeLabels):
                return mark.frame
        if isinstance(item, ObjectTag):
            boxes = [b for text in item.texts if (b := self.item_bounds(text)) is not None]
            return union(boxes) if boxes else None
        if isinstance(item, BOX.owners) and (saved := self.coords.box(item)):
            return bounds(corners(saved))
        if isinstance(item, Node) and (p := self.coords.anchor(item)):
            return bounds((Vec.of(p),))
        return None

    def bounds(self) -> BoundingBox | None:
        boxes = [
            shifted(box, self._offset(item))
            for item in self.items
            if (box := self.item_bounds(item)) is not None
        ]
        return union(boxes) if boxes else None

    @property
    def curve(self) -> Curve:
        item = self.single
        if not isinstance(item, Curve):
            raise MutationError("only a curve has editable Bézier points")
        return item

    def endpoint(self, head: bool) -> Vec | None:
        return controls_for(self.single).endpoint(self, head)

    def anchor(self, item: CDXMLElement) -> Vec | None:
        if point := controls_for(item).anchor(self):
            return point
        if box := self.item_bounds(item):
            return midpoint(box)
        return None

    def frame_anchor(self, scope: Scope) -> Vec | None:
        """Use the same inferred origin for local reads and marker transport."""
        if self.independent_frame is None or not self.independent_frame(scope):
            return self.anchor(scope)
        local = self.page(scope).for_branch(scope)
        return Selection((scope,), lambda _: local).pivot()

    def explicit_space(
        self, scope: Scope, *, page: CoordinateSpace | None = None
    ) -> CoordinateSpace | None:
        """Use authoring metadata for local editing, independent of native layout caches."""
        if isinstance(scope, Page):
            return None
        frame = authored_frame(scope, self.coords, self.frame_anchor)
        if frame is None:
            return None
        origin = frame.destination
        if self.poses is not None and self.poses.rebased(scope):
            origin = self.poses.origin(scope) or origin
        space = page or self.space
        return CoordinateSpace(
            space.root, space.to_absolute(point2(origin.cleaned())), frame.degrees, frame.factor
        )

    @property
    def parent_space(self) -> CoordinateSpace:
        return ParentReference.of(self.items).space(self)

    def parent_transform(self, *, establish: ExitStack | None = None) -> Transform:
        """Convert parent coordinates within the common sheet, before its outer offsets."""
        local = CoordinateSpace(self.owner, point2(ZERO))
        return ParentReference.of(self.items).space(self, page=local, establish=establish).transform

    def parent_origin(self, *items: CDXMLElement) -> Vec:
        """Annotation offsets refer to the current body, independent of local axes."""
        return ParentReference.of(items).anchor(self)[1]

    def displacement(self, delta: Vec) -> Vec:
        """Only a selected container may leave native absolute captions behind."""
        if not any(isinstance(item, Scope) for item in self.items):
            return delta
        extents = PlacementExtents()
        for item in self.items:
            offset = self._offset(item)
            if isinstance(item, Scope):
                body = (
                    len(self.items) == 1
                    and not isinstance(item, Page)
                    and any(self.coords.offset(tag) for tag in item.object_tags)
                )
                extents.include(self.page(item), item, offset, body=body)
            elif box := self.item_bounds(item):
                extents.moving.append(shifted(box, offset))
        return extents.displacement(delta)

    def pivot(self) -> Vec | None:
        if len(self.items) == 1:
            return self.anchor(self.single)
        # Atom positions are controls. An upright label or a wedge must not
        # change a molecular selection's origin as the skeleton turns.
        if (parts := _skeleton(self.items)) is not None:
            points: list[Vec] = []
            for item, vertices in parts:
                delta = self._offset(item)
                points.extend(Vec.of(p) + delta for n in vertices if (p := self.coords.anchor(n)))
            return midpoint(bounds(points)) if points else None
        if box := self.bounds():
            return midpoint(box)
        return None
