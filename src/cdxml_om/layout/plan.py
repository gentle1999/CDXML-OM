"""A set of typed placements. Only the document editor commits them."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import InitVar, dataclass, field
from functools import partial
from typing import TypeAlias
from weakref import proxy, ref

from cdxml_om._generated.models import (
    Arrow,
    CDXMLRoot,
    Curve,
    Graphic,
    Text,
)
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import ComponentCoordinate, Coordinates, GeometryModel
from cdxml_om.geometry.coordinates.bindings import Binding, CoordinateValue
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import TextControls, controls_for
from cdxml_om.geometry.page import PagePlan, PageResolver, PageUpdate
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.page.measure import Container, extent
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.network import Network
from cdxml_om.geometry.style import DrawingStyle, GeometryIssue
from cdxml_om.geometry.visibility import Scope

# A partially repaired document can still have undecodable or dangling inputs.
INCOMPLETE = (CodecError, ReferenceResolutionError)
BoxOwner: TypeAlias = Container | Text | Arrow | Curve | Graphic
Projector: TypeAlias = Callable[
    [GeometrySource, CDXMLElement, Binding, CoordinateValue], CoordinateValue | None
]


class ProjectedControls(Coordinates):
    """A sparse set of absolute targets inside a lazily transformed branch."""

    def __init__(self, project: Projector, targets: tuple[ComponentCoordinate, ...]) -> None:
        super().__init__({(entry.owner, entry.slot): entry for entry in targets})
        self.project = project


@dataclass(slots=True, weakref_slot=True)
class Layout:
    """One measurement pass over the OM and its pending placements in points."""

    source: InitVar[Coordinates | Projector | None] = None
    update: PageUpdate | None = None
    coords: GeometryModel = field(init=False)
    measured: dict[Container, BoundingBox | None] = field(
        default_factory=dict[Container, BoundingBox | None], init=False
    )
    _resolver: PageResolver | None = field(default=None, init=False)
    _related: dict[Scope, PageResolver] = field(
        default_factory=dict[Scope, PageResolver], init=False
    )
    _version: int = field(default=-1, init=False)

    def __post_init__(self, source: Coordinates | Projector | None) -> None:
        # A page can hold large graphs. Avoid keeping an entire pass alive
        # through its own coordinate listener after the editor releases it.
        current = ref(self)

        def invalidate(item: CDXMLElement) -> None:
            if (plan := current()) is not None and plan._resolver is not None:
                if plan._related:
                    if isinstance(item, CDXMLRoot):
                        for other in plan._related.values():
                            other.invalidate(item)
                    elif (owner := outer_sheet(item)) is not None and owner in plan._related:
                        plan._related[owner].invalidate(item)
                        return
                plan._resolver.invalidate(item)

        # Resolve constraints in this pass, including their rounded extents.
        # A retry receives a fresh binding and cannot read an earlier trial.
        if callable(source):
            source = Coordinates(projection=partial(source, proxy(self)))
        self.coords = GeometryModel(invalidate, source=source)
        if isinstance(source, ProjectedControls):
            self.coords.projection = partial(source.project, proxy(self))

    def __iter__(self) -> Iterator[ComponentCoordinate]:
        return iter(self.coords)

    def pending(self, item: CDXMLElement, slot: Binding) -> bool:
        return self.coords.pending(item, slot)

    def _context(self, item: CDXMLElement, *, styles_only: bool = False) -> PageResolver:
        if self._resolver and self._resolver.defaults.root.document is not item.document:
            raise ValueError("a layout pass cannot span documents")
        if self._resolver is None or self._version != item.document.geometry_version:
            self._related.clear()
            template = self.update.previous.style if self.update else None
            self._resolver = PageResolver(item.document.root, self.coords, template=template)
            self._version = item.document.geometry_version
        if self.update is not None and not styles_only:
            # Typography may supply an input to the graph itself. Wait for
            # those frames before projecting the accepted incident edges.
            self._resolver.inherit(self.update)
            self.update = None
        if self._related and (owner := outer_sheet(item)) is not None and owner in self._related:
            return self._related[owner]
        return self._resolver

    def follow_sheet(self, previous: PagePlan) -> None:
        """Keep a reaction partner's cached marks and diagnostics on its own sheet."""
        owner = previous.contents.owner
        self._context(owner)
        resolver = PageResolver(owner.document.root, self.coords, template=previous.style)
        resolver.follow(previous)
        self._related[owner] = resolver

    def related_pages(self) -> tuple[PagePlan, ...]:
        if not self._related:
            return ()
        return tuple(page for resolver in self._related.values() if (page := resolver.reusable()))

    def measure_extent(self, owner: Container) -> BoundingBox | None:
        """Reuse an ancestor's final measurement, even when the scope was empty."""
        if owner in self.measured:
            return self.measured[owner]
        return extent(owner, self)

    def style(self, item: CDXMLElement) -> DrawingStyle:
        return self._context(item, styles_only=True).style(item)

    def measured_page(self) -> PagePlan | None:
        if self.update is not None:
            self._context(self.update.target)
        return self._resolver.reusable() if self._resolver is not None else None

    def page(self, item: CDXMLElement) -> PagePlan:
        return self._context(item).page(item)

    @property
    def issues(self) -> tuple[GeometryIssue, ...]:
        """Diagnostics from the portion of the drawing resolved in this pass."""
        if self._resolver is None:
            return ()
        return tuple(
            issue
            for resolver in (self._resolver, *self._related.values())
            for issue in resolver.defaults.issues
        )

    def graph(self, item: CDXMLElement) -> Network:
        return self.page(item).graph

    def box(self, item: BoxOwner) -> BoundingBox | None:
        return self.coords.box(item)

    def resize(self, item: BoxOwner, bounds: BoundingBox | None) -> None:
        self.coords.resize(item, bounds)

    def remeasure(
        self,
        item: BoxOwner,
        measured: BoundingBox | None,
        prior: BoundingBox | None = None,
    ) -> None:
        controls_for(item).remeasure(self.coords, measured, prior)

    def set_handles(self, item: Graphic, box: BoundingBox) -> None:
        self.coords.set_handles(item, box)

    def translate(self, text: Text, delta: Vec, *, position: bool = True) -> None:
        TextControls(text).move(self.coords, delta, position=position)


Adjustment: TypeAlias = Callable[[Layout], None]
