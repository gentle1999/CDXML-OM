"""Containment and reference edges shared by scheduling and inherited transforms."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from typing import Protocol

from cdxml_om._generated.models import (
    Bond,
    ColoredMolecularArea,
    Fragment,
    Group,
    Node,
    Page,
    Table,
)
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.controls.dependencies import Branch, MotionKind
from cdxml_om.geometry.operations.relations import (
    Link,
    LinkDelta,
    LinkObserver,
    Relation,
    ancestors,
    carries_vertices,
    structural_nodes,
)
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.visibility import Scope, containers, sheet

from .graph import CleanupStep, Contribution, Dependency, DependencyGraph, Path


class Relationships(Protocol):
    def observe(self, observer: LinkObserver) -> None: ...
    def finish_batch(self) -> None: ...
    def links(self) -> Iterable[Link]: ...
    def uniform(self, scope: Scope, kind: MotionKind = MotionKind.DRAG) -> bool: ...
    def component(self, member: CDXMLElement, parent: Fragment) -> CDXMLElement: ...
    def cleanup(self, fragment: Fragment) -> Iterable[Node]: ...


def _hosts(member: Scope, *, through_cells: bool = True) -> Iterator[Scope | Table]:
    """All transforms capable of carrying a participant, including its outer table."""
    owner: CDXMLElement | None = member
    while isinstance(owner, Scope | Table):
        if isinstance(owner, Table) and not through_cells:
            break
        yield owner
        owner = owner.parent


class Topology(DependencyGraph):
    """Compile containment and reference declarations into control and ink paths."""

    def __init__(self, relationships: Relationships) -> None:
        super().__init__()
        self._sources = relationships
        self._ready = False

    def branch(self, item: CDXMLElement, root: Scope) -> CDXMLElement:
        """Use the smallest independent drawing, molecule, or table."""
        if item is root:
            return item
        first: CDXMLElement | None = None
        current = item
        while (parent := current.parent) is not None:
            boundary = controls_for(current).branch
            if isinstance(parent, Fragment) and boundary is Branch.MOLECULE:
                first = self._sources.component(current, parent)
            elif isinstance(parent, (Fragment, Group)) and boundary is Branch.ANNOTATION:
                first = parent
            elif boundary is Branch.TABLE or (
                first is None and isinstance(parent, (Fragment, Group))
            ):
                # A fragment can also own free captions, diagrams and graphics.
                # Only the molecular controls share its connectivity index.
                first = current
            if parent is root:
                return first or current
            current = parent
        return item

    @staticmethod
    def point_scope(member: CDXMLElement) -> Scope | None:
        """A private definition or a cell can have a controller on another sheet."""
        scope = member.parent
        if not isinstance(scope, Fragment):
            return None
        while isinstance(scope.parent, Group):
            scope = scope.parent
        parent = scope.parent
        if isinstance(parent, Page) and outer_sheet(parent) is parent:
            return scope
        return None

    def clear(self) -> None:
        super().clear()
        self._ready = False

    def cleanup(self, fragment: Fragment) -> Iterator[Node]:
        """The same candidate set drives ordered writes and the actual cleanup."""
        self.ensure()
        yield from self._sources.cleanup(fragment)
        yield from self.remote_cleanup(fragment)

    def link_inputs(
        self, members: tuple[CDXMLElement, ...], *, rebinding: bool
    ) -> Iterator[CDXMLElement]:
        """Select the components whose keys or placements can change with a link."""
        if rebinding and len(members) > 1:
            host = members[0].parent
            if isinstance(host, Fragment) and all(
                member.parent is host and controls_for(member).branch is Branch.MOLECULE
                for member in members
            ):
                # The writer still belongs to its old component. Its proposed
                # endpoints identify the other components that could merge.
                # A cleanup rule can also move a disconnected caption.
                yield from members
                yield from self.cleanup(host)
                return
        # An external controller can change the partition of an entire fragment.
        for member in members:
            parent = member.parent
            yield parent if isinstance(parent, Fragment) else member

    def remote_cleanup(self, owner: Scope | Table, *, through_cells: bool = True) -> Iterator[Node]:
        """A container already owns its local labels. Only external writes extend it."""
        self.ensure()
        seen: set[Fragment] = set()
        for step in self._remote.get(owner, ()):
            if not through_cells and owner not in step.local:
                continue
            for other, hosts in step.targets.items():
                if owner not in hosts and other not in seen:
                    seen.add(other)
                    yield from self._sources.cleanup(other)

    def placements(
        self,
        drivers: Iterable[Node | Scope | Table],
        *,
        through_cells: bool,
        include_external_vertices: bool,
    ) -> Iterator[CDXMLElement]:
        """Index label writes at the branch that owns their baselines and frames."""
        fragments: set[Fragment] = set()
        targets: set[Node] = set()
        for owner in drivers:
            if isinstance(owner, Node):
                if isinstance(owner.parent, Fragment):
                    fragments.add(owner.parent)
            else:
                targets.update(self.remote_cleanup(owner, through_cells=through_cells))
                if not include_external_vertices:
                    continue
                # Composition expands these controllers even when the moving
                # group has no fragment children. Look up only the chosen hosts.
                for controller in self._controllers.get(owner, ()):
                    if not through_cells and sheet(controller) is not sheet(owner):
                        continue
                    try:
                        for atom in structural_nodes(controller):
                            if isinstance(atom.parent, Fragment):
                                fragments.add(atom.parent)
                    except (CodecError, MutationError, ReferenceResolutionError):
                        # Preserve the normal deferred rejection and rollback
                        # of a damaged controller when the gesture is solved.
                        continue
        for fragment in fragments:
            targets.update(self.cleanup(fragment))
        for node in targets:
            if (page := outer_sheet(node)) is not None:
                yield self.branch(node, page)

    def _reaction(self, step: CDXMLElement, members: set[Fragment]) -> Contribution:
        """A label correction stops at the first reaction step, without moving its atom."""
        # Even without cleanup targets, editing this step must observe old motions.
        readers = [step, *(parent for parent in ancestors(step) if parent.parent is not None)]
        participants = tuple((reader, member) for reader in readers for member in members)
        if len(members) < 2:
            return Contribution(participants=participants)
        targets = {
            member: frozenset(_hosts(member))
            for member in members
            if next(iter(self._sources.cleanup(member)), None) is not None
        }
        if not targets:
            return Contribution(participants=participants)
        # A common enclosing group already contains every follower.
        paths = iter(targets.values())
        common = next(paths).intersection(*paths)
        owners = {owner for member in members for owner in _hosts(member)} - common
        local = frozenset(
            owner for member in members for owner in _hosts(member, through_cells=False)
        )
        cleanup = CleanupStep(targets, local)
        return Contribution(
            participants=participants,
            cleanups=tuple((owner, cleanup) for owner in owners),
            crossed=tuple(owner for owner in owners if isinstance(owner, Scope)),
        )

    def _connection(
        self, source: CDXMLElement, relation: Relation, target: CDXMLElement
    ) -> Contribution | None:
        if not relation.connects(source, target):
            return None
        parent = source.parent
        controllers: tuple[tuple[Scope | Table, Bond | ColoredMolecularArea], ...] = ()
        if (
            relation is Relation.SHARED
            and isinstance(parent, Scope)
            and carries_vertices(source, parent)
        ):
            controllers = tuple((owner, source) for owner in _hosts(parent))
        a, b = outer_sheet(source), outer_sheet(target)
        left, right = set(containers(source)), set(containers(target))
        crossed = tuple(left ^ right)
        if a is None or b is None:
            return Contribution(crossed=crossed, controllers=controllers)
        if a is not b:
            left.add(a)
            right.add(b)
        start, end = self.branch(source, a), self.branch(target, b)
        paths: list[Path] = []
        controls = relation.carries_controls(source, target)
        if start is end and controls and relation is Relation.REPLACEMENT:
            paths.append(Path(start, end, Dependency.CONTROL))
        elif start is not end:
            shared = relation is Relation.SHARED
            test = relation.ink_test(source, target)
            forward = Dependency.CONTROL if controls else Dependency.INK
            if test is not None:
                forward = Dependency.CONDITIONAL
            reverse = Dependency.CONTROL if shared else Dependency.FOLLOWER
            # A group can move externally owned endpoints even when the child
            # carrying this link has no queued operation of its own.
            paths.extend(Path(item, end, forward, test) for item in {start, *(left - right)})
            paths.extend(Path(item, start, reverse) for item in {end, *(right - left)})
        return Contribution(
            paths=tuple(paths),
            pages=(a, b) if a is not b else (),
            crossed=crossed,
            controllers=controllers,
        )

    def _compile(self, links: Iterable[Link]) -> Iterator[tuple[Link, Contribution | None]]:
        steps: dict[CDXMLElement, set[Fragment]] = {}
        for link in links:
            source, relation, target = link
            if relation is Relation.REACTION_MEMBER and isinstance(target, Fragment):
                steps.setdefault(source, set()).add(target)
            else:
                yield link, self._connection(source, relation, target)
        for step, members in steps.items():
            yield (step, Relation.REACTION_MEMBER, step), self._reaction(step, members)

    def ensure(self) -> None:
        # A private batch can move many members between these calls. Resolve
        # each dirty source region once before using its links or followers.
        self._sources.finish_batch()
        if self._ready:
            return
        for key, entry in self._compile(self._sources.links()):
            self.replace(key, entry)
        self._ready = True

    def refresh(self, delta: LinkDelta, undo: ExitStack | None) -> bool:
        """Patch only changed source regions. Return false for a still cold graph."""
        if not self._ready:
            return False
        removed = {
            (source, kind, source if kind is Relation.REACTION_MEMBER else target)
            for source, kind, target in delta.before
        }
        for key, entry in self._compile(delta.after):
            removed.discard(key)
            self.replace(key, entry, undo)
        for key in removed:
            self.replace(key, None, undo)
        return True

    def crossing(self, source: Bond, target: Bond, *, add: bool) -> None:
        """Calculated contact rows contribute the same paths as imported references."""
        if self._ready:
            key = source, Relation.CROSSING, target
            self.replace(key, self._connection(*key) if add else None)

    def uniform(self, owner: Scope, kind: MotionKind = MotionKind.DRAG) -> bool:
        return self._sources.uniform(owner, kind) and self.independent(owner)

    def independent(self, owner: Scope) -> bool:
        self.ensure()
        return owner not in self.crossed
