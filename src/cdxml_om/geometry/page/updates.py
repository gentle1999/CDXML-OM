"""Map changed controls to their rendering members in each local coordinate system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cdxml_om._generated.models import Bond, Border, Node, Page, Table
from cdxml_om.core.models import CDXMLElement

from .._registry import controls_for
from ..coordinates import Coordinates
from ..effects import Effect
from ..visibility import Scope, sheet
from .selection import Independent, Item

if TYPE_CHECKING:
    from .resolve import PagePlan


@dataclass(slots=True)
class Changes:
    """A sparse tree, with one branch for each changed cell and its ancestors."""

    marks: set[Item] = field(default_factory=set[Item])
    moved: set[Node] = field(default_factory=set[Node])
    displaced: set[Scope] = field(default_factory=set[Scope])
    bounds: set[Scope] = field(default_factory=set[Scope])
    cells: dict[Page, Changes] = field(default_factory=lambda: dict[Page, Changes]())
    chemistry: tuple[Bond, ...] = ()
    effect: Effect | None = None

    appended: tuple[Scope, tuple[CDXMLElement, ...]] | None = None
    toggled: Independent | None = None
    revising: bool = False

    def branch(self, root: Scope, owner: Scope | None) -> Changes | None:
        if owner is root:
            return self
        if isinstance(owner, Page) and isinstance(owner.parent, Table):
            if parent := self.branch(root, sheet(owner.parent)):
                return parent.cells.setdefault(owner, Changes())
        return None

    def add(self, root: Scope, target: CDXMLElement) -> Changes | None:
        owner = sheet(target)
        if (branch := self.branch(root, owner)) is None:
            return None
        if isinstance(target, Scope):
            branch.bounds.add(target)
        if isinstance(target, (Page, Border)) and isinstance(owner, Page):
            # Cell placement and shared borders belong to the outer table.
            # A mark inside the cell cannot move either of those controls.
            if isinstance(owner.parent, Table) and self.add(root, owner.parent) is None:
                return None
        item: CDXMLElement | None = target
        while item is not None and not isinstance(item, Scope):
            if isinstance(item, Item):
                branch.marks.add(item)
            item = item.parent
        return branch


@dataclass(frozen=True, slots=True)
class PageUpdate:
    """A clean sheet and the objects whose local geometry or style is changing."""

    previous: PagePlan
    target: CDXMLElement
    displaced: tuple[Scope, ...] = ()
    also_changed: tuple[CDXMLElement, ...] = ()
    chemistry: tuple[Bond, ...] = ()
    effect: Effect | None = None

    appended: tuple[CDXMLElement, ...] = ()
    restored_points: frozenset[Node] | None = None

    def changes(self, coords: Coordinates) -> Changes | None:
        root = self.previous.contents.owner
        result = Changes()
        for target in (self.target, *self.also_changed):
            if (branch := result.add(root, target)) is None:
                return None
            branch.effect = self.effect
            branch.chemistry = self.chemistry
            # Returning a slot to its source removes its pending coordinate.
            # The old network still contains that coordinate until reprojected.
            if self.restored_points is not None:
                branch.revising = True
                if isinstance(target, Node) and target in self.restored_points:
                    branch.moved.add(target)
            if target is self.target:
                if self.appended:
                    if not isinstance(target, Scope) or not all(
                        isinstance(member, Independent) and member.parent is target
                        for member in self.appended
                    ):
                        return None
                    branch.appended = target, self.appended
                if self.effect is Effect.VISIBILITY:
                    if not isinstance(target, Independent) or not isinstance(target.parent, Scope):
                        return None
                    branch.toggled = target
        for scope in self.displaced:
            if (branch := result.branch(root, sheet(scope))) is None:
                return None
            branch.displaced.add(scope)
            branch.revising = self.restored_points is not None
        for change in coords.changes():
            if (branch := result.add(root, change.owner)) is None:
                return None
            adapter = controls_for(change.owner)
            if change.slot in adapter.point_inputs and (node := adapter.atom) is not None:
                branch.moved.add(node)
        return result
