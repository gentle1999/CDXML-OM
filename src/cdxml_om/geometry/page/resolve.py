"""Resolve geometry once per sheet and coordinate view, without a drawing backend."""

from __future__ import annotations

from collections.abc import MutableMapping
from copy import copy
from dataclasses import dataclass
from itertools import chain
from typing import TypeAlias

from cdxml_om._generated.models import (
    Arrow,
    Bond,
    Border,
    CDXMLRoot,
    ColoredMolecularArea,
    Curve,
    Graphic,
    Node,
    ObjectTag,
    Page,
    Table,
    Text,
)
from cdxml_om.core.errors import CDXMLError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.revisions import RevisionMap

from .._registry import controls_for
from ..cache import CacheHistory, Patch, commit, fork
from ..components import Component, Diagram, component_geometry
from ..coordinates import STORED, Coordinates
from ..graphics import Mark, graphic_geometry
from ..primitives import Vec, bounds, corners, rotated
from ..structure.areas import perimeter
from ..structure.bonds import BondGeometry, bond_geometry
from ..structure.labels import NodeLabels, place_node
from ..structure.network import Network
from ..style import DrawingStyle, GeometryIssue
from ..text.placement import Placement, place_text
from ..visibility import Scope, sheet
from .extents import Extents
from .layers import Layers
from .selection import Contents, Item
from .updates import Changes, PageUpdate


@dataclass(frozen=True, slots=True)
class Area:
    points: tuple[Vec, ...]
    frame: BoundingBox


@dataclass(frozen=True, slots=True)
class Image:
    frame: BoundingBox
    placement: BoundingBox
    center: Vec
    degrees: float


Geometry: TypeAlias = NodeLabels | BondGeometry | Placement | Mark | Diagram | Area | Image


class PagePlan:
    """Short-lived geometry for one page, cell or internal abbreviation definition.

    Measure lazily so a saved sibling frame need not resolve all its children.
    Each edge belongs to the container in the OM even if it connects two fragments.
    """

    def __init__(self, owner: Scope, style: DrawingStyle):
        self.style = style.for_page(owner) if isinstance(owner, Page) else style
        self.contents = Contents(owner, self.style)
        self.extents = Extents(self.contents)
        self.cells: MutableMapping[Page, PagePlan] = RevisionMap()
        self._cell_source: PagePlan | None = None
        self._pending_cells: set[Page] = set()
        self._cell_order: MutableMapping[Page, int] = RevisionMap()
        self._graph: Network | None = None
        self._inherited_graph: Network | None = None
        self._graph_scope: Scope | None = None
        self._resolved: MutableMapping[Item, Geometry | None] = RevisionMap()
        self._layers = Layers()

    def retained(self) -> PagePlan:
        """Keep this sheet's lookup state without retaining a whole render per edit."""
        prior = copy(self)
        prior._layers = Layers()
        prior._pending_cells = self._pending_cells.copy()
        return prior

    def forget_layers(self) -> None:
        """A restored cell can rebuild paint order from its warm mark cache."""
        self._layers = Layers()

    def preserve(self, history: CacheHistory) -> None:
        """Record writes to shared storage before transferring a trial to the sheet."""
        history.watch(self._resolved)
        self.extents.preserve(history)
        self.contents.preserve(history)
        if self._graph is not None:
            self._graph.preserve(history)
        if self._cell_source is not None:
            history.watch(self._cell_source.cells)
            history.watch(self._cell_order)
            if self.cells:
                for child in self.cells.values():
                    child.preserve(history)

    def reuses_cells(self, prior: PagePlan | None) -> bool:
        return prior is not None and self._cell_source is prior

    def changed_cell(self, page: Page) -> None:
        if page in self._cell_order:
            self._pending_cells.add(page)

    def reuse(self, previous: PagePlan, changes: Changes) -> None:
        """Reuse only marks independent of this coordinate change."""
        changed, moved = changes.marks, changes.moved
        self.contents.reuse(previous.contents)
        if previous.cells:
            self._cell_source = previous
            self._cell_order = Patch(previous._cell_order)
            self._pending_cells.update(previous._pending_cells)
            for page, edits in changes.cells.items():
                if old := previous.cells.get(page):
                    child = self.cells[page] = PagePlan(page, self.style)
                    child.reuse(old, edits)
                    self.changed_cell(page)
        extents: set[CDXMLElement] = set(changes.bounds | changes.displaced)
        if changes.appended is not None:
            extents.update(self.contents.extend(*changes.appended))
        if changes.toggled is not None:
            self.contents.toggle(changes.toggled)
        for scope in changes.displaced:
            for member in self.contents.indexed(scope):
                if isinstance(member, Scope):
                    extents.add(member)
                else:
                    changed.add(member)
                    if isinstance(member, Node):
                        moved.add(member)
        graph = previous._graph
        if graph is not None:
            contacts = {
                item for item in changed if isinstance(item, (Node, Bond)) and item not in moved
            }
            if moved:
                region = graph.neighborhood(moved)
                changed.update(region.nodes)
                changed.update(region.marks)
                self._graph = graph.rebuild(
                    region, moved, self.style, restored=contacts if changes.revising else None
                )
                # Reprojecting a shaft consumes its current glyph attachment
                # and pen. Only stationary shafts still need retargeting.
                contacts.difference_update(region.edges)
            else:
                # An independent caption, drawing or image can pass the exact
                # same chemical graph to the next committed view.
                self._inherited_graph = graph
            if changes.chemistry:
                contacts.update(self.graph.restyle(changes.chemistry))
            if contacts and not self.style.issues:
                affects = self.graph.contacts(contacts, changes.effect)
                if affects is None:
                    self._graph = None
                    return
                changed.update(affects.marks)
                extents.update(affects.joints)
            if self.style.issues:
                # An invalid or coincident edge can change connectivity. Rebuild
                # from the full current view rather than reusing the old topology.
                self._graph = None
                return
        previous._resolved, self._resolved = fork(previous._resolved, changed)
        self.extents.reuse(previous.extents, chain(changed, extents))
        if changes.appended is None and changes.toggled is None:
            self._layers.reuse(previous._layers, changed)

    def for_branch(self, owner: Scope) -> PagePlan:
        """Measure a closed branch without constructing unrelated molecular graphs.

        The caller has checked all crossing dependencies. Keep the actual sheet
        for visibility and page defaults, and never publish the partial network.
        """
        if self._graph is not None or self._inherited_graph is not None or self.style.issues:
            return self
        local = PagePlan(self.contents.owner, self.style.candidate(self.style.coords))
        local._graph_scope = owner
        return local

    @property
    def graph(self) -> Network:
        if self._graph is not None:
            return self._graph
        if self._inherited_graph is not None:
            self._graph = self._inherited_graph.trial(self.style)
            self._inherited_graph = None
            return self._graph
        graph = Network(self.style.coords)
        bonds: list[Bond] = []
        for item in self.contents.items(self._graph_scope, include_hidden_bonds=True):
            if isinstance(item, Node):
                with self.style.reading(item):
                    graph.add_node(item, self.style)
            elif isinstance(item, Bond):
                bonds.append(item)
        for bond in bonds:
            if self.contents.suppressed(bond):
                continue
            with self.style.reading(bond):
                graph.connect(bond, self.style)
        graph.index_unpainted(bonds)
        self._graph = graph
        return graph

    def layer(self, item: Item) -> Geometry | None:
        """Rebuilding the output order does not re-enter the solver for warm siblings."""
        if item in self._resolved:
            return self._resolved[item]
        return self.resolve(item)

    def resolve(self, item: Item) -> Geometry | None:
        if item not in self._resolved:
            self.contents.track(item)
            self._resolved[item] = None
            with self.style.reading(item):
                self._resolved[item] = self._compute(item)
        return self._resolved[item]

    def frame(self, item: Item) -> BoundingBox | None:
        mark = self.resolve(item)
        return mark.frame if mark and not isinstance(mark, NodeLabels) else None

    def inspect(self, item: Item) -> Geometry | None:
        """An omitted object's diagnostics belong to its inspection alone."""
        if self.contents.host(item) is item:
            return self.resolve(item)
        isolated = PageResolver(self.style.root, self.style.coords)
        return isolated.page(item).resolve(item)

    @property
    def issues(self) -> tuple[GeometryIssue, ...]:
        """A cell includes its descendants, never diagnostics from a sibling."""
        owner = self.contents.owner
        if not isinstance(owner, Page) or not isinstance(owner.parent, Table):
            return tuple(self.style.issues)

        def belongs(issue: GeometryIssue) -> bool:
            scope = sheet(issue.source)
            if scope is None:
                return True  # Document resources are inherited by every sheet.
            while (
                scope is not owner and isinstance(scope, Page) and isinstance(scope.parent, Table)
            ):
                scope = sheet(scope.parent)
            return scope is owner

        return tuple(issue for issue in self.style.issues if belongs(issue))

    def publish(self, coords: Coordinates, issues: list[GeometryIssue] | None = None) -> None:
        """Replace transient controls with the committed, read-only coordinate view."""
        self.style.coords = coords
        if issues is not None:
            self.style.issues = issues
        elif self._cell_source is not None:
            # Already measured cells and newly published cells must report
            # later diagnostics to the same sheet, in document order.
            self.style.issues = self._cell_source.style.issues
        if self._graph is not None:
            self._graph.publish(coords)
        elif self._inherited_graph is not None:
            self._graph, self._inherited_graph = self._inherited_graph, None
        self._resolved = commit(self._resolved)
        self._cell_order = commit(self._cell_order)
        self.extents.publish()
        self.contents.publish()
        if self.cells:
            for child in self.cells.values():
                child.publish(coords, self.style.issues)
        if self._cell_source is not None:
            if self.cells:
                self._cell_source.cells.update(self.cells)
            self.cells = self._cell_source.cells
            self._cell_source = None

    def invalidate_defaults(self, defaults: DrawingStyle | None = None) -> None:
        """Keep issued plans live when an inherited size or draft status changes."""
        if defaults is not None:
            owner = self.contents.owner
            self.style = defaults.for_page(owner) if isinstance(owner, Page) else defaults
            self.contents = Contents(owner, self.style)
        self._graph = None
        self._inherited_graph = None
        self._cell_source = None
        self._pending_cells.clear()
        self._cell_order = RevisionMap()
        self._layers = Layers()
        self.extents = Extents(self.contents)
        self._resolved = RevisionMap()
        for child in self.cells.values():
            child.invalidate_defaults(self.style if defaults is not None else None)

    def discard_mark(self, item: Item) -> None:
        self.extents.discard(item)
        self._layers.discard(item)
        self._resolved.pop(item, None)

    def invalidate(self, item: CDXMLElement) -> None:
        """A pending label or handle may change a previously resolved attachment."""
        self.extents.discard(item)
        item = controls_for(item).layout_owner
        current: CDXMLElement | None = item
        while current is not None and not isinstance(current, Scope):
            if isinstance(current, Node) and (self._graph or self._inherited_graph):
                self._invalidate_atom(current, moved=current is item)
                return
            if isinstance(current, Item):
                self.discard_mark(current)
            current = current.parent

    def _invalidate_atom(self, node: Node, *, moved: bool) -> None:
        """A follower can move after the candidate's graph was first observed."""
        graph = self.graph
        if moved:
            region = graph.neighborhood((node,))
            graph.reproject(region, {node}, self.style)
            if not self.style.issues:
                for mark in chain(region.nodes, region.marks):
                    self.discard_mark(mark)
                return
        elif (changed := graph.contacts((node,))) is not None:
            for member in changed.marks:
                self.discard_mark(member)
            for joint in changed.joints:
                self.extents.discard(joint)
            return
        # A lost point or a collapsed shaft changes connectivity and degree.
        self._graph = None
        self._layers = Layers()
        self.extents = Extents(self.contents)
        for key in tuple(self._resolved):
            if isinstance(key, (Node, Bond, ColoredMolecularArea)):
                del self._resolved[key]

    def layers(self) -> tuple[tuple[Item, Geometry], ...]:
        """Atoms precede bonds so that all label contact contours are available."""
        if self._pending_cells:
            for page in sorted(self._pending_cells, key=self._cell_order.__getitem__):
                self.cell(page).layers()
            self._pending_cells.clear()
        return self._layers.measure(self)

    def cell(self, page: Page) -> PagePlan:
        """Cell coordinates, connectivity and inherited styles are local to its page."""
        if page not in self.cells:
            child = self.cells[page] = PagePlan(page, self.style)
            if self._cell_source and (old := self._cell_source.cells.get(page)):
                child.reuse(old, Changes())
        return self.cells[page]

    def _cell(self, page: Page) -> None:
        # Include diagnostics from earlier cells before measuring the next border.
        self._cell_order.setdefault(page, len(self._cell_order))
        if self._cell_source and page not in self.cells:
            old = self._cell_source.cells.get(page)
            if old and old._layers.clean and not old._pending_cells:
                return
        self.cell(page).layers()

    def _foreground(self, item: Bond) -> BondGeometry | None:
        """Solve stacked diagonals from the front, regardless of document order."""
        if item not in self._resolved:
            # Every dependency has a strictly higher Z. Use an explicit stack
            # so deep crossing chains consume no nested resolver calls.
            pending = [(item, False)]
            while pending:
                bond, ready = pending.pop()
                if bond in self._resolved:
                    continue
                if ready:
                    self.resolve(bond)
                    continue
                pending.append((bond, True))
                try:
                    for other in self.graph.foreground(self.graph.edges[bond]):
                        if other.crossed and other.bond not in self._resolved:
                            pending.append((other.bond, False))
                except CDXMLError:
                    # The ordinary computation reports a malformed crossing once.
                    pass
        drawing = self._resolved[item]
        return drawing if isinstance(drawing, BondGeometry) else None

    def _compute(self, item: Item) -> Geometry | None:
        if isinstance(item, Node):
            return place_node(self.style, self.graph, item)
        if isinstance(item, Bond):
            if edge := self.graph.edges.get(item):
                # A group bond can be the first item measured for either endpoint.
                self.resolve(edge.begin)
                self.resolve(edge.end)
                return bond_geometry(self.style, self.graph, edge, self._foreground)
            return None
        if isinstance(item, Text):
            tag = item.parent
            # A saved E/Z tag survives in CDXML even when ChemDraw omits
            # the designation on a double bond in a ring smaller than eight.
            if (
                isinstance(tag, ObjectTag)
                and isinstance(tag.parent, Bond)
                and tag.is_explicit(ObjectTag.name)
                and tag.name == "stereo"
                and item.plain_text in ("(E)", "(Z)")
                and 0 < len(self.graph.ring(tag.parent)) < 6
            ):
                return None
            return place_text(self.style, item)
        if isinstance(item, (Arrow, Curve, Graphic)):
            return graphic_geometry(item, self.style)
        if isinstance(item, Component):
            return component_geometry(item, self.style, self._cell)
        if isinstance(item, ColoredMolecularArea):
            points = perimeter(self.graph, item)
            if len(points) < 3:
                self.style.issue(item, "area has no single closed perimeter")
                return None
            return Area(tuple(points), bounds(points))
        if box := self.style.coords.box(item):
            a, b = corners(box)
            center = (a + b) * 0.5
            placement = bounds((a, b))
            degrees = self.style.coords.rotation(item)
            frame = rotated(placement, center, degrees) if degrees else placement
            return Image(frame, placement, center, degrees)
        self.style.issue(item, "expected embedded PNG data and bounds")
        return None


class PageResolver:
    """Resolve pages against one document's resources and one coordinate view."""

    def __init__(
        self,
        root: CDXMLRoot,
        coords: Coordinates = STORED,
        *,
        template: DrawingStyle | None = None,
    ):
        self.defaults = (
            template.candidate(coords)
            if template is not None and template.root is root and not template.issues
            else DrawingStyle(root, coords=coords)
        )
        self._pages: dict[Scope, PagePlan] = {}

    def inherit(self, update: PageUpdate) -> None:
        """Local style edits have a driver even if no coordinate was reassigned."""
        if not update.previous.style.issues and (changes := update.changes(self.defaults.coords)):
            self._plan(update.previous.contents.owner).reuse(update.previous, changes)

    def follow(self, previous: PagePlan) -> None:
        """Seed a separate sheet before a follower writes its first placement.

        The gesture's controls all belong to another sheet. The coordinate
        listener will invalidate the precise marks that actually move here.
        """
        if not previous.style.issues:
            self._plan(previous.contents.owner).reuse(previous, Changes())

    def reusable(self) -> PagePlan | None:
        # Different outer sheets have independent diagnostics on the public view.
        if len(self._pages) != 1 or self.defaults.issues:
            return None
        return next(iter(self._pages.values()))

    def _plan(self, owner: Scope) -> PagePlan:
        # A table may have already measured its cells. Direct lookups and
        # pending changes must use the exact same child plan.
        if isinstance(owner, Page) and isinstance(owner.parent, Table):
            return self.page(owner.parent).cell(owner)
        if owner not in self._pages:
            self._pages[owner] = PagePlan(owner, self.defaults)
        return self._pages[owner]

    def page(self, item: CDXMLElement) -> PagePlan:
        owner = sheet(item)
        if owner is None:
            raise ValueError("a drawing must belong to a page or fragment")
        return self._plan(owner)

    def style(self, item: CDXMLElement) -> DrawingStyle:
        return self._plan(owner).style if (owner := sheet(item)) is not None else self.defaults

    def invalidate(self, item: CDXMLElement) -> None:
        if self.defaults.issues:
            # Even a repaired edge can change the issues reported by neighboring
            # marks. Clear all measured geometry when a failing pass is retried.
            self.defaults = DrawingStyle(self.defaults.root, coords=self.defaults.coords)
            for plan in self._pages.values():
                plan.invalidate_defaults(self.defaults)
            return
        if isinstance(item, CDXMLRoot):
            for plan in self._pages.values():
                plan.invalidate_defaults()
            return
        if isinstance(item, Border) and isinstance(item.parent, Page):
            item = item.parent
        if self._pages and (owner := sheet(item)) is not None:
            self._plan(owner).invalidate(item)
            if isinstance(item, Page) and isinstance(item.parent, Table):
                # BoundsInParent positions the table cell in its parent's sheet.
                self.page(item.parent).invalidate(item.parent)


def plan_page(page: Page) -> PagePlan:
    """Resolve one committed page, including defaults inherited through parent tables."""
    return page.document.__cdxml_drawing__(page).page(page)
