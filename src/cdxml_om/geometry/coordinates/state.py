"""Typed edits and a disposable cache of projected components."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, TypeAlias

from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement

from ..visibility import Scope, sheet
from .bindings import Binding, CoordinateValue, binding_for
from .inputs import Initial, store
from .view import ComponentCoordinate

if TYPE_CHECKING:
    from ..operations.transform import Transform


@dataclass(frozen=True, slots=True)
class Control:
    """Explicit assignment to one typed component binding."""

    owner: CDXMLElement
    slot: Binding
    value: CoordinateValue | None
    companions: tuple[CDXMLElement, ...] = field(default=(), kw_only=True)

    @property
    def property_id(self) -> str:
        return self.slot.property_id


@dataclass(frozen=True, slots=True)
class Parameter:
    """An already decoded, non-indexed input such as a pen width or an Rf."""

    owner: CDXMLElement
    property_id: str
    value: object


Assignment: TypeAlias = Control | Parameter
Field: TypeAlias = Assignment | ComponentCoordinate


ControlKey: TypeAlias = tuple[CDXMLElement, Binding]


class Handle(Enum):
    ANCHOR = auto()
    HEAD = auto()
    TAIL = auto()
    CURVE = auto()


@dataclass(frozen=True, slots=True)
class ControlRead:
    """A normalized selection or one particular binding on that selection."""

    items: tuple[CDXMLElement, ...]
    slot: Binding | None = None
    handle: Handle | None = None
    outer: bool = False
    measure_bounds: bool = False


# None requests the whole document, an object its drawing, and a ControlRead
# only the dependencies of the selected controls.
Query: TypeAlias = CDXMLElement | ControlRead | None


class Source(Enum):
    AUTHORED = auto()
    TRANSFORM = auto()
    DERIVED = auto()


@dataclass(frozen=True, slots=True)
class Placement:
    field: Field
    source: Source
    inherited_spelling: bool = True


@dataclass(frozen=True, slots=True)
class ProjectedInput:
    """A passive control depends only on its authored input and composed axes."""

    initial: Initial
    transform: Transform
    value: CoordinateValue | None


@dataclass(frozen=True, slots=True)
class CachedPlacement:
    placement: Placement
    axes: Transform | None
    revision: int


class ComponentState:
    """Discardable sheet values, populated by a solve or on the next dependent read."""

    def __init__(self, axes: Callable[[CDXMLElement, Binding | str], Transform | None]) -> None:
        self._axes = axes
        self._undo: ExitStack | None = None
        self._revisions: dict[Scope, int] = {}
        self._values: dict[CDXMLElement, dict[Binding | str, CachedPlacement]] = {}
        # These entries verify their own axes when read. A subsequent ancestor
        # motion need not visit every point previously drawn on the sheet.
        self.projections: dict[CDXMLElement, dict[Binding, ProjectedInput]] = {}

    def __bool__(self) -> bool:
        return bool(self._values or self.projections)

    @contextmanager
    def tracking(self, undo: ExitStack) -> Generator[None, None, None]:
        """Journal cache writes at the same granularity as their typed inputs."""
        with restore_writer(self, "_undo"):
            self._undo = undo
            yield

    def clear(self) -> None:
        if self._undo is not None:
            self._undo.callback(setattr, self, "_revisions", self._revisions)
            self._undo.callback(setattr, self, "_values", self._values)
            self._undo.callback(setattr, self, "projections", self.projections)
        self._revisions = {}
        self._values = {}
        self.projections = {}

    def invalidate(self, pages: Iterable[Scope]) -> None:
        for page in pages:
            if self._undo is not None:
                if page in self._revisions:
                    self._undo.callback(self._revisions.__setitem__, page, self._revisions[page])
                else:
                    self._undo.callback(self._revisions.pop, page, None)
            self._revisions[page] = self._revisions.get(page, 0) + 1

    def _revision(self, owner: CDXMLElement) -> int:
        if self._revisions:
            # A cell can have a separate sheet within a changed outer page.
            current = sheet(owner)
            while current is not None:
                if current in self._revisions:
                    return self._revisions[current]
                parent = current.parent
                current = sheet(parent) if parent else None
        return 0

    def discard_derived(self, owner: CDXMLElement, slot: Binding, undo: ExitStack) -> None:
        """Forget one measured output while preserving the owner's other inputs."""
        if (row := self._values.get(owner)) and (previous := row.get(slot)):
            if previous.placement.source is Source.DERIVED:
                undo.callback(row.__setitem__, slot, previous)
                del row[slot]

    def discard(self, owner: CDXMLElement, undo: ExitStack | None = None) -> None:
        undo = undo or self._undo
        if undo is not None:
            if isinstance(owner, Scope) and owner in self._revisions:
                undo.callback(self._revisions.__setitem__, owner, self._revisions[owner])
            if owner in self.projections:
                undo.callback(self.projections.__setitem__, owner, self.projections[owner])
            if owner in self._values:
                undo.callback(self._values.__setitem__, owner, self._values[owner])
        if isinstance(owner, Scope):
            self._revisions.pop(owner, None)
        self.projections.pop(owner, None)
        self._values.pop(owner, None)

    def fields(self, owner: CDXMLElement | None = None) -> Iterator[Placement]:
        """Iterate valid cached fields only, without solving expired entries."""
        for item in self._values if owner is None else (owner,):
            for key in self._values.get(item, ()):
                if field := self.cached(item, key):
                    yield field

    def read(self, owner: CDXMLElement, key: str) -> Field | None:
        if placement := self.cached(owner, binding_for(owner, key) or key):
            return placement.field
        return None

    def cached(self, owner: CDXMLElement, key: Binding | str) -> Placement | None:
        if (row := self._values.get(owner)) and (entry := row.get(key)):
            if entry.revision == self._revision(owner) and entry.axes == self._axes(owner, key):
                return entry.placement
        return None

    def cache(self, owner: CDXMLElement, key: Binding | str, value: Placement) -> None:
        # Parent motion changes the axes, not the child's local control. Do not
        # walk previously read siblings, even after a complete page was exported.
        entry = CachedPlacement(value, self._axes(owner, key), self._revision(owner))
        store(self._values, owner, key, entry, self._undo)

    def project(self, owner: CDXMLElement, slot: Binding, value: ProjectedInput) -> None:
        store(self.projections, owner, slot, value, self._undo)

    def install(self, field: Field, source: Source, inherited_spelling: bool) -> None:
        """Seed the cache from the same rule that reconstructs a cold placement."""
        key = field.property_id if isinstance(field, Parameter) else field.slot
        self.cache(field.owner, key, Placement(field, source, inherited_spelling))
