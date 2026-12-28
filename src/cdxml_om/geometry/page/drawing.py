"""Document-owned sheet plans, shared by queries, inspection and output."""

from __future__ import annotations

from collections.abc import Callable, Collection, Generator, Iterable, Mapping
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, field

from cdxml_om._generated.models import Node, Page, Table
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement

from .._registry import controls_for
from ..cache import CacheHistory
from ..coordinates import Coordinates
from ..effects import Effect
from ..style import DrawingStyle
from ..visibility import Scope, containers, sheet
from .measure import Container, extent
from .resolve import PagePlan, PageResolver
from .snapshot import ResolvedPage, snapshot
from .updates import PageUpdate


def outer_sheet(item: CDXMLElement) -> Scope | None:
    """Resolve cells with their outer table. Private definitions remain independent."""
    owner = sheet(item)
    while isinstance(owner, Page) and isinstance(owner.parent, Table):
        owner = sheet(owner.parent)
    return owner


@dataclass(slots=True)
class _Sheet:
    """The entry view of one changed sheet, without copies of its geometry."""

    plans: dict[Scope, PagePlan]
    previous: PagePlan | None
    moved: set[Scope] | None
    issues: int
    added: set[Scope] = field(default_factory=set[Scope])
    history: CacheHistory = field(default_factory=CacheHistory)
    restored: bool = False


class Drawing:
    """A single published view. Each outer sheet owns its graphs and diagnostics.

    Solvers use private mutable plans. Consumers only see published geometry, never
    a candidate half way through a placement. A simple point read needs no graph.
    """

    def __init__(self, published: Callable[[], AbstractContextManager[None]] = nullcontext) -> None:
        self._published = published
        self.coords = Coordinates()
        self._plans: dict[Scope, PagePlan] = {}
        self._moved: dict[Scope, set[Scope]] = {}
        self._snapshots: dict[Page, ResolvedPage] = {}
        self._defaults: DrawingStyle | None = None
        self._tracking: tuple[ExitStack, dict[Scope, _Sheet]] | None = None

    @contextmanager
    def tracking(self, undo: ExitStack) -> Generator[None, None, None]:
        """Retain each touched sheet at its first write, in journal order."""
        previous = self._tracking
        if previous is not None and previous[0] is undo:
            yield
            return
        undo.callback(setattr, self, "_defaults", self._defaults)
        if self._defaults is not None:
            self._defaults.preserve_resources(undo)
        with restore_writer(self, "_tracking"):
            self._tracking = undo, {}
            yield

    def _rollback(self, root: Scope, saved: _Sheet) -> None:
        if saved.restored:
            return
        saved.history.restore()
        if saved.previous is not None and saved.history.available:
            # A parent table and its cells append to the same diagnostics list.
            del saved.previous.style.issues[saved.issues :]
            self._plans[root] = saved.previous
            if saved.moved is not None:
                saved.moved.difference_update(saved.added)
                self._moved[root] = saved.moved
            else:
                self._moved.pop(root, None)
        else:
            self._plans.pop(root, None)
            self._moved.pop(root, None)
        saved.restored = True

    def _changing(self, root: Scope) -> _Sheet | None:
        if self._tracking is None:
            return None
        undo, changed = self._tracking
        saved = changed.get(root)
        if saved is None or saved.plans is not self._plans:
            plan = self._plans.get(root)
            saved = _Sheet(
                self._plans,
                plan.retained() if plan else None,
                self._moved.get(root),
                len(plan.style.issues) if plan else 0,
            )
            # Keep a second drain armed for cancellation inside a rollback.
            undo.callback(self._rollback, root, saved)
            undo.callback(self._rollback, root, saved)
            changed[root] = saved
        return saved

    def invalidate(self, owners: Iterable[CDXMLElement] | None = None) -> None:
        """Discard entire affected sheets, including every nested table cell."""
        if owners is not None:
            roots = {outer_sheet(item) for item in owners}
            if None not in roots:
                for root in roots:
                    if root is not None:
                        self.retire(root)
                return
        if self._tracking is not None:
            undo, _ = self._tracking
            undo.callback(setattr, self, "_plans", self._plans)
            undo.callback(setattr, self, "_moved", self._moved)
            undo.callback(setattr, self, "_snapshots", self._snapshots)
        self._plans = {}
        self._moved = {}
        self._snapshots = {}
        self._defaults = None

    def moved(self, scope: Scope) -> None:
        """Defer the cost of reprojecting a warm subtree until a plan is requested."""
        root = outer_sheet(scope)
        if root is None or root is scope or self.update_for(scope, pending=True) is None:
            self.invalidate((scope,))
            return
        saved = self._changing(root)
        if saved and saved.moved is not None and scope not in saved.moved:
            saved.added.add(scope)
        self._moved.setdefault(root, set()).add(scope)
        if isinstance(root, Page):
            self._snapshots.pop(root, None)

    def revise(
        self, changed: Mapping[CDXMLElement, Collection[str]], moved: Iterable[Scope]
    ) -> None:
        """Evict stale rows after an amendment without losing warm siblings."""
        edits: dict[Scope, list[CDXMLElement]] = {}
        for item in changed:
            if (scope := outer_sheet(item)) is not None and scope in self._plans:
                edits.setdefault(scope, []).append(item)
        for branch in moved:
            self.moved(branch)
        for owner, items in edits.items():
            if owner not in self._plans:
                continue
            self._changing(owner)
            update = PageUpdate(
                self._plans[owner],
                items[0],
                tuple(self._moved.pop(owner, ())),
                tuple(items[1:]),
                restored_points=frozenset(
                    item
                    for item in items
                    if isinstance(item, Node)
                    and any(
                        slot.property_id in changed[item]
                        for slot in controls_for(item).point_inputs
                    )
                ),
            )
            resolver = PageResolver(owner.document.root, self.coords, template=self._defaults)
            resolver.inherit(update)
            self.replace((owner,), resolver.reusable())

    def retire(self, scope: Scope) -> None:
        """Forget a removed sheet by identity after it has lost its parent."""
        self._changing(scope)
        if prior := self._plans.pop(scope, None):
            self._forget(prior)
        self._moved.pop(scope, None)
        if isinstance(scope, Page):
            self._snapshots.pop(scope, None)

    def _forget(self, plan: PagePlan) -> None:
        """A candidate owns only the cells it measured until publication."""
        if not self._snapshots:
            return
        if isinstance(owner := plan.contents.owner, Page):
            self._snapshots.pop(owner, None)
        if plan.cells:
            for child in plan.cells.values():
                self._forget(child)

    def repaint(self, item: CDXMLElement) -> None:
        """Text spans carry color. Their glyph metrics and connections do not change."""
        owner = outer_sheet(item)
        if owner is None:
            self.invalidate((item,))
            return
        if owner not in self._plans:
            return
        saved = self._changing(owner)
        plan = self.page(item)
        if plan.style.issues:
            self.invalidate((item,))
            return
        item = controls_for(item).layout_owner
        if isinstance(vertex := controls_for(item).vertex, Node):
            item = vertex
        if host := plan.contents.host(item):
            if saved:
                plan.preserve(saved.history)
                if plan.contents.owner is not owner:
                    assert self._tracking is not None
                    self._tracking[0].callback(plan.forget_layers)
            # An invalid resource can introduce diagnostics even when the
            # advance and the ink rectangle are unchanged.
            plan.discard_mark(host)
            scope = plan.contents.owner
            while isinstance(scope, Page):
                self._snapshots.pop(scope, None)
                if not isinstance(scope.parent, Table):
                    break
                parent = self.page(scope.parent)
                parent.changed_cell(scope)
                scope = parent.contents.owner

    def has_plan(self, item: CDXMLElement) -> bool:
        """Is there current ink for this component that a point edit must update?

        A displaced subtree is already due to be measured from its final controls.
        Its old page remains a useful baseline for the unaffected siblings.
        """
        owner = outer_sheet(item)
        if owner is None or owner not in self._plans:
            return False
        displaced = self._moved.get(owner)
        return not displaced or not any(scope in displaced for scope in containers(item))

    def update_for(
        self, item: CDXMLElement, *, pending: bool = False, effect: Effect | None = None
    ) -> PageUpdate | None:
        """Only local edits can seed their candidate from a previously measured sheet."""
        owner = outer_sheet(item)
        if owner is None:
            return None
        if not pending and owner in self._moved:
            self.page(item)
        plan = self._plans.get(owner)
        if plan is None or plan.style.issues:
            return None
        return PageUpdate(plan, item, effect=effect)

    def replace(
        self,
        affected: Iterable[CDXMLElement],
        candidate: PagePlan | None,
        *,
        related: tuple[PagePlan, ...] = (),
    ) -> None:
        """Keep immutable snapshots belonging to unmodified cells in a reused table."""
        if related:
            # A remote cleanup shares the gesture's rollback boundary but owns
            # its own diagnostics. Only publish a page whose fields changed.
            plans = {plan.contents.owner: plan for plan in related}
            if candidate is not None:
                plans[candidate.contents.owner] = candidate
            targets: dict[Scope, list[CDXMLElement]] = {}
            for item in affected:
                if (root := outer_sheet(item)) is None:
                    self.invalidate()
                    return
                targets.setdefault(root, []).append(item)
            for root, members in targets.items():
                self.replace(members, plans.get(root))
            return
        if candidate is None:
            self.invalidate(affected)
            return
        owner = candidate.contents.owner
        if not candidate.reuses_cells(self._plans.get(owner)) or any(
            outer_sheet(item) is not owner for item in affected
        ):
            self.invalidate(affected)
        self.publish(candidate)

    def publish(self, candidate: PagePlan) -> None:
        """Reuse the final measurement graph instead of rebuilding it at export."""
        saved = self._changing(candidate.contents.owner)
        # A membership operation may have retired the source sheet in an
        # enclosing journal. Its candidate still holds patches into that sheet.
        if saved:
            candidate.preserve(saved.history)
        self._forget(candidate)
        candidate.publish(self.coords)
        if self._defaults is None and not candidate.style.issues:
            self._defaults = candidate.style.candidate(self.coords)
        self._plans[candidate.contents.owner] = candidate
        self._moved.pop(candidate.contents.owner, None)

    def page(self, item: CDXMLElement) -> PagePlan:
        owner = sheet(item)
        if owner is None:
            raise ValueError("a drawing must belong to a page or fragment")
        if isinstance(owner, Page) and isinstance(owner.parent, Table):
            return self.page(owner.parent).cell(owner)
        if owner in self._plans and owner not in self._moved:
            return self._plans[owner]
        # A cold page can share style lookups with other sheets. Never seed
        # those lookups with a pending default from an unrelated component.
        with self._published():
            return self._resolve(owner)

    def _resolve(self, owner: Scope) -> PagePlan:
        self._changing(owner)
        if displaced := self._moved.pop(owner, None):
            resolver = PageResolver(owner.document.root, self.coords, template=self._defaults)
            previous = self._plans[owner]
            resolver.inherit(PageUpdate(previous, owner, tuple(displaced)))
            self.replace((owner,), resolver.reusable())
        if owner not in self._plans:
            resolver = PageResolver(owner.document.root, self.coords, template=self._defaults)
            if self._defaults is None and not resolver.defaults.issues:
                self._defaults = resolver.defaults.candidate(self.coords)
            self._plans[owner] = resolver.page(owner)
        return self._plans[owner]

    def measure_extent(self, owner: Container) -> BoundingBox | None:
        return extent(owner, self)

    def style(self, item: CDXMLElement) -> DrawingStyle:
        if sheet(item) is not None:
            return self.page(item).style
        if self._defaults is None or self._defaults.issues:
            with self._published():
                self._defaults = DrawingStyle(item.document.root, coords=self.coords)
        return self._defaults

    def snapshot(self, page: Page) -> ResolvedPage:
        with self._published():
            plan = self.page(page)
            if not self._tracking or page in self._snapshots:
                return snapshot(page, plan, self._snapshots)
            # A read can use a different journal from the measurement that
            # produced its plan. Undo only snapshots actually created here.
            added: set[Page] = set()
            cached = self._snapshots

            def discard() -> None:
                for member in added:
                    cached.pop(member, None)
                added.clear()

            self._tracking[0].callback(discard)
            self._tracking[0].callback(discard)
            return snapshot(page, plan, cached, added)
