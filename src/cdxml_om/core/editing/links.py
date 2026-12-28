"""Commit derived bond references in the same rollback scope as the moved points."""

from __future__ import annotations

from collections.abc import Generator, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from functools import partial

from cdxml_om._generated.models import Bond, CDXMLRoot, Fragment, Group, Node, Page, Table
from cdxml_om.core.errors import MutationError
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.coordinates.state import ControlRead, Query
from cdxml_om.geometry.operations.relations import Reconnection, ancestors
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.structure.crossings import crossing_updates
from cdxml_om.geometry.structure.network import Network
from cdxml_om.geometry.visibility import Scope, containers, sheet
from cdxml_om.layout.scene import savepoint
from cdxml_om.layout.schedule import MutationRead

from .crossings import CROSSINGS, CrossingEdit, CrossingHints
from .projection import CDXMLProjection
from .sources import SourceIndex

_ENDPOINTS = {Bond.begin.property_id, Bond.end.property_id}


class LinkProjection:
    """A point read need not construct the entire graph to discover new crossings."""

    def __init__(
        self, objects: ObjectRegistry, projection: CDXMLProjection, sources: SourceIndex
    ) -> None:
        self.objects = objects
        self.projection = projection
        self.sources = sources
        self._cold: dict[Scope, set[Bond]] = {}
        self.hints = CrossingHints(objects, projection.model)
        self._point = False

    def __bool__(self) -> bool:
        return bool(self._cold)

    def clear(self) -> None:
        self.hints.clear()
        self._cold.clear()

    def incident(self, node: Node) -> Iterator[Bond]:
        """Both the index and the pending query use the same endpoint relation."""
        for ref in self.objects.__cdxml_references_to__(node):
            link = ref.source
            if not isinstance(link, Bond) or ref.property_id not in _ENDPOINTS:
                continue
            parent = link.parent
            if (
                isinstance(parent, (Fragment, Group))
                and link.id is not None
                and sheet(link) is sheet(node)
                and len(parent.bonds) > 1
            ):
                yield link

    @contextmanager
    def reading(self, query: Query | MutationRead) -> Generator[None, None, None]:
        """A native control read can defer cold contacts until ink or commit.

        Public flush and commit both resolve document links in the same undo
        journal. A private adapter only commits a subset of the old operations.
        """
        previous, self._point = (
            self._point,
            self.projection.model.solver.native_metadata
            and isinstance(query, ControlRead)
            and (query.handle is not None or query.slot is not None and query.slot is not BOX),
        )
        try:
            if self._cold and not self._point:
                self._flush(query)
            yield
        finally:
            self._point = previous

    def _scopes(self, query: Query | MutationRead) -> set[Scope]:
        """A page consumes all its ink. A structural edit only owns its branches."""
        if query is None:
            return set(self._cold)
        if isinstance(query, MutationRead):
            members = set(query.members)
            for request in query.requests:
                members.update(request.affected)
            if isinstance(query.parent, (Fragment, Group)):
                members.add(query.parent)
        elif isinstance(query, ControlRead):
            members = set(query.items)
        else:
            page = outer_sheet(query)
            return {host for host in self._cold if outer_sheet(host) is page}
        selected: set[Scope] = set()
        parents: set[CDXMLElement] = set()
        for item in members:
            if isinstance(item, CDXMLRoot):
                return set(self._cold)
            if isinstance(item, (Group, Fragment, Page, Table)):
                parents.add(item)
            elif isinstance(item, Node):
                for edge in self.incident(item):
                    parent = edge.parent
                    if isinstance(parent, Scope) and parent in self._cold:
                        selected.add(parent)
            selected.update(scope for scope in containers(item) if scope in self._cold)
        if parents:
            selected.update(
                host for host in self._cold if any(item in parents for item in ancestors(host))
            )
        return selected

    def _flush(self, query: Query | MutationRead) -> None:
        if not (selected := self._scopes(query)):
            return
        try:
            model = self.projection.model
            with (
                savepoint(self.objects.__cdxml_transaction__) as undo,
                model.published(),
                model.state.tracking(undo),
                model.drawing.tracking(undo),
            ):
                self._apply((bond for scope in selected for bond in self._cold[scope]), undo)
                rows = {scope: self._cold.pop(scope) for scope in selected}
                undo.callback(self._cold.update, rows)
        except MutationError:
            raise
        except Exception as exc:
            raise MutationError("crossing projection failed; previous links restored") from exc

    def _edits(self, bonds: Iterable[Bond]) -> Iterator[CrossingEdit]:
        drawing = self.projection.model.drawing
        pending: dict[Network, set[Bond]] = {}
        for link in bonds:
            graph = drawing.page(link).graph
            if graph.has_segment(link):
                pending.setdefault(graph, set()).add(link)
        for graph, dirty in pending.items():
            authored = partial(self.hints.authored, graph)
            for bond, targets in crossing_updates(
                graph, dirty, authored=authored, peers=self.hints.peers
            ):
                yield self.hints.row(bond, targets)

    def _refresh(self, edits: tuple[CrossingEdit, ...], *, restore: bool = False) -> None:
        model = self.projection.model
        for change in edits:
            before, after = change.before, change.after
            if restore:
                before, after = after, before
            if not restore:
                model.state.discard(change.bond)
                self.objects.project_references(unwrap(change.bond), CROSSINGS, after)
            for add, targets in (
                (False, set(before) - set(after)),
                (True, set(after) - set(before)),
            ):
                for target in targets:
                    if isinstance(target, Bond):
                        self.sources.crossing(change.bond, target, add=add)
                        model.schedule.topology.crossing(change.bond, target, add=add)
            if not restore:
                model.drawing.repaint(change.bond)
        self.projection.invalidate()

    def __call__(self, nodes: set[Node], connection: Reconnection | None, undo: ExitStack) -> None:
        active: set[Bond] = set()
        if connection is not None:
            bond = connection.bond
            owner = bond.parent
            if (
                isinstance(owner, (Fragment, Group))
                and bond.id is not None
                and len(owner.bonds) > 1
            ):
                self.hints.reconnect(connection, undo)
                active.add(bond)
        for node in nodes:
            for bond in self.incident(node):
                owner = bond.parent
                if (
                    isinstance(owner, Scope)
                    and self._point
                    and not self.projection.model.drawing.has_plan(bond)
                ):
                    waiting = self._cold.setdefault(owner, set())
                    if bond not in waiting:
                        waiting.add(bond)
                        undo.callback(self._forget, owner, bond)
                else:
                    active.add(bond)
        self._apply(active, undo)

    def _forget(self, owner: Scope, bond: Bond) -> None:
        remaining = self._cold[owner]
        remaining.remove(bond)
        if not remaining:
            del self._cold[owner]

    def _apply(self, bonds: Iterable[Bond], undo: ExitStack) -> None:
        if edits := tuple(self._edits(bonds)):
            with self.objects.__cdxml_indexing__(undo):
                undo.callback(self._refresh, edits, restore=True)
                for change in edits:
                    self.hints.publish(change, undo)
                self._refresh(edits)
