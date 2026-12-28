"""A compact hierarchy of local similarities, independent of any file format."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass

from cdxml_om._generated.models import Fragment, Group, Page
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.revisions import RevisionMap

from ..primitives import Vec
from ..visibility import Scope, containers, enclosing
from .changes import GeometryEdit
from .context import GeometrySource
from .range_check import ScaleBounds
from .selection import Selection
from .spaces import CoordinateSpace
from .transform import ZERO, Transform, point2

IDENTITY = Transform()


@dataclass(frozen=True, slots=True)
class Pose:
    """Map authored points to parent coordinates. The origin is in authored axes."""

    local: Transform
    origin: Vec | None = None


class InsertedScopes:
    """New subtrees that did not exist when an ancestor recorded its first turn.

    Keep only their roots. The next enclosing turn can seed their axes without
    visiting other branches. A branch that leaves the tree releases its path.
    """

    def __init__(self) -> None:
        self._paths: dict[Scope, tuple[Scope, ...]] = {}
        self._inside: dict[Scope, set[Scope]] = {}

    def __contains__(self, scope: Scope) -> bool:
        return scope in self._paths

    def _set(self, scope: Scope, path: tuple[Scope, ...]) -> None:
        for parent in self._paths.pop(scope, ()):
            members = self._inside[parent]
            members.remove(scope)
            if not members:
                del self._inside[parent]
        if path:
            self._paths[scope] = path
            for parent in path:
                self._inside.setdefault(parent, set()).add(scope)

    def register(self, scope: Scope, undo: ExitStack) -> None:
        undo.callback(self._set, scope, self._paths.get(scope, ()))
        self._set(scope, tuple(containers(scope)))

    def discard(self, scope: Scope, undo: ExitStack | None = None) -> None:
        if scope in self._paths:
            if undo is not None:
                undo.callback(self._set, scope, self._paths[scope])
            self._set(scope, ())

    def inside(self, scope: Scope) -> tuple[Scope, ...]:
        return tuple(self._inside.get(scope, ()))


class Poses:
    """Only a directly transformed scope needs a non-identity local map."""

    def __init__(self) -> None:
        self._local = RevisionMap[Scope, Transform]()
        # A source binding needs no explicit rule while it travels with these axes.
        self._inherited = RevisionMap[Scope, None]()
        self.inherited = self._inherited.keys()
        # A coordinate frame is an input independent of both the current
        # contents' extent and the presence of an actual local transform.
        self._origins: dict[Scope, Vec] = {}
        self._rebased: set[Scope] = set()
        # The pre-turn basis is sufficient until this branch is first measured
        # or one of the controls that defines its center is about to change.
        self._bases: dict[Scope, Transform] = {}
        self._inserted = InsertedScopes()
        self.scales = ScaleBounds()

    def changes(
        self,
    ) -> Callable[[], Iterator[tuple[Scope, Transform, bool, Callable[[ExitStack], None]]]]:
        """Retain just the first local pose and inheritance bit of moved frames."""
        local = self._local.changes()
        inherited = self._inherited.changes()

        def changes() -> Iterator[tuple[Scope, Transform, bool, Callable[[ExitStack], None]]]:
            prior = {scope: transform for scope, _, transform in local()}
            flags = {scope: existed for scope, existed, _ in inherited()}
            for scope in dict.fromkeys((*prior, *flags)):
                original = prior.get(scope, self._local.get(scope))
                passive = flags.get(scope, scope in self.inherited)
                if original == self._local.get(scope) and passive == (scope in self.inherited):
                    continue
                start = original or IDENTITY
                yield scope, start, passive, self._restore_pose(scope, Pose(start), passive)

        return changes

    def source_basis(
        self,
        scope: Scope | None,
        prior: dict[Scope, tuple[Transform, bool]] | None = None,
    ) -> Transform:
        """Map a local file input to the frame in which it was physically authored.

        Deferred parent translations already move file inputs. Only the remaining
        axes need a local binding when the same input becomes explicit.
        """
        world = inherited = IDENTITY
        while scope is not None:
            if prior is not None and scope in prior:
                pose, passive = prior[scope]
            else:
                pose = self._local.get(scope, IDENTITY)
                passive = scope in self.inherited
            world = world.then(pose)
            if passive:
                inherited = inherited.then(pose)
            scope = enclosing(scope)
        return world.then(inherited.inverse()) if world != inherited else IDENTITY

    def _restore_pose(self, scope: Scope, pose: Pose, passive: bool) -> Callable[[ExitStack], None]:
        def restore(undo: ExitStack) -> None:
            if passive:
                self.inherit(scope, pose, undo)
            else:
                self.expand(scope, undo)
                self.install({scope: pose}, undo)

        return restore

    def pin(self) -> Callable[[Poses, Callable[[CDXMLElement], CDXMLElement]], None]:
        """Pin only axes needed for reading. Edit pivots belong to the live session."""
        local = self._local.pin()
        inherited = self._inherited.pin()

        def restore(other: Poses, match: Callable[[CDXMLElement], CDXMLElement]) -> None:
            passive = inherited()
            for source, transform in local().items():
                target = match(source)
                assert isinstance(target, Scope)
                other._local[target] = transform
                if source in passive:
                    other._inherited[target] = None

        return restore

    @property
    def has_frames(self) -> bool:
        """A fixed origin also matters on a branch with an identity transform."""
        return bool(self._origins or self._local or self._bases)

    def __bool__(self) -> bool:
        return bool(self._local)

    def clear(self) -> None:
        self._local.clear()
        self._inherited.clear()
        self._origins.clear()
        self._rebased.clear()
        self._bases.clear()
        self._inserted = InsertedScopes()
        self.scales = ScaleBounds()

    def discard(self, owner: CDXMLElement, undo: ExitStack) -> None:
        if isinstance(owner, Scope):
            if owner in self._local:
                undo.callback(self._local.__setitem__, owner, self._local.pop(owner))
            self.scales.replace(owner, None, undo)
            self.expand(owner, undo)
            if owner in self._origins:
                undo.callback(self._origins.__setitem__, owner, self._origins.pop(owner))
            if owner in self._rebased:
                undo.callback(self._rebased.add, owner)
                self._rebased.remove(owner)
            if owner in self._bases:
                undo.callback(self._bases.__setitem__, owner, self._bases.pop(owner))
            self._inserted.discard(owner, undo)

    def source_map(
        self, scope: Scope | None, pending: dict[Scope, Pose] | None = None
    ) -> Transform:
        """Include the inherited axes of a committed or provisional translation."""
        result = IDENTITY
        if self.inherited or pending:
            while scope is not None:
                if pending and scope in pending:
                    result = result.then(pending[scope].local)
                elif scope in self.inherited:
                    result = result.then(self._local[scope])
                scope = enclosing(scope)
        return result

    def can_inherit(self, scope: Scope) -> bool:
        if scope in self._local and scope not in self.inherited:
            return False
        # An expanded ancestor can have independently transformed descendants.
        # A non-translating parent is safe only if all its sources share the map.
        parent = enclosing(scope)
        while parent is not None:
            if (pose := self._local.get(parent)) is not None and parent not in self.inherited:
                if pose.degrees or pose.factor != 1:
                    return False
            parent = enclosing(parent)
        return True

    def inherit(self, scope: Scope, pose: Pose, undo: ExitStack) -> None:
        self.install({scope: pose}, undo)
        if pose.local.identity:
            self.expand(scope, undo)
        elif scope not in self.inherited:
            undo.callback(self._inherited.pop, scope, None)
            self._inherited[scope] = None

    def expand(self, scope: Scope, undo: ExitStack) -> None:
        if scope in self.inherited:
            undo.callback(self._inherited.__setitem__, scope, None)
            del self._inherited[scope]

    def untransformed(self, owner: Scope | None) -> bool:
        """Even a previous translation can change cancellation on a later drag."""
        while owner is not None:
            if owner in self._local:
                return False
            owner = enclosing(owner)
        return True

    def world(self, owner: Scope | None, pending: dict[Scope, Pose] | None = None) -> Transform:
        result = IDENTITY
        if not self._local and not pending:
            return result
        while owner is not None:
            pose = pending[owner].local if pending and owner in pending else self._local.get(owner)
            if pose is not None:
                result = result.then(pose)
            owner = enclosing(owner)
        return result

    def shared(self, owners: tuple[CDXMLElement, ...]) -> Transform:
        """Return the map applied uniformly above the owners' local branches."""
        if not self._local or not owners:
            return IDENTITY
        path = tuple(containers(owners[0]))
        common = set(path)
        for owner in owners[1:]:
            common.intersection_update(containers(owner))
        return self.world(next((scope for scope in path if scope in common), None))

    def origin(self, scope: Scope) -> Vec | None:
        """Return the fixed origin in sheet coordinates, if one has been established."""
        if isinstance(scope, Page):
            return self.world(scope).apply(ZERO)
        if (origin := self._origins.get(scope)) is not None:
            return self.world(scope).apply(origin)
        return None

    def deferred_roots(self) -> set[Scope]:
        return set(self._bases)

    @property
    def unmeasured(self) -> bool:
        return bool(self._bases)

    def basis(self, scope: Scope) -> Transform | None:
        """Map the scope into the sheet as it was at the first inherited turn."""
        if self._bases:
            frame: Scope | None = scope
            result = IDENTITY
            while frame is not None:
                if frame in self._inserted:
                    return None
                if (saved := self._bases.get(frame)) is not None:
                    return result.then(saved)
                result = result.then(self._local.get(frame, IDENTITY))
                frame = enclosing(frame)
        return None

    def joining(self, scope: Scope, undo: ExitStack) -> None:
        """An inserted fragment inherits direction and scale, never an earlier pivot."""
        if self.basis(scope) is not None:
            self._inserted.register(scope, undo)

    def reparent(self, scope: Scope, undo: ExitStack) -> None:
        self.scales.replace(scope, self._local.get(scope), undo)
        if scope in self._inserted:
            self._inserted.register(scope, undo)

    def before_turn(self, scope: Scope, undo: ExitStack) -> None:
        for child in self._inserted.inside(scope):
            self.defer(child, undo)
        self.defer(scope, undo)

    def defer(self, scope: Scope, undo: ExitStack, *, basis: Transform | None = None) -> None:
        if scope not in self._bases:
            undo.callback(self._bases.pop, scope, None)
            self._bases[scope] = basis or self.basis(scope) or self.world(scope)
            self._inserted.discard(scope, undo)

    def establish(
        self,
        scope: Scope,
        pivot: Vec,
        undo: ExitStack | None = None,
        *,
        basis: Transform | None = None,
    ) -> None:
        if isinstance(scope, Page) or scope in self._origins:
            return
        if undo is not None:
            undo.callback(self._origins.pop, scope, None)
        self._origins[scope] = (basis or self.world(scope)).inverse().apply(pivot)

    def rebased(self, scope: Scope) -> bool:
        return scope in self._rebased

    def rebase(self, scope: Group | Fragment, pivot: Vec, undo: ExitStack | None = None) -> bool:
        """Choose a new reference for local edits without moving any control."""
        local = self.world(scope).inverse().apply(pivot)
        if self._origins.get(scope) == local and scope in self._rebased:
            return False
        if undo is not None:
            if scope not in self._rebased:
                undo.callback(self._rebased.discard, scope)
            if (previous := self._origins.get(scope)) is not None:
                undo.callback(self._origins.__setitem__, scope, previous)
            else:
                undo.callback(self._origins.pop, scope, None)
        self._rebased.add(scope)
        self._origins[scope] = local
        return True

    def space(self, scope: Scope, page: CoordinateSpace, pivot: Vec) -> CoordinateSpace:
        """Snapshot a fixed origin or the current sheet pivot without establishing it."""
        mapping = self.world(scope)
        if isinstance(scope, Page) or scope in self._origins:
            pivot = mapping.apply(self._origins.get(scope, ZERO))
        return CoordinateSpace(
            page.root, page.to_absolute(point2(pivot)), mapping.degrees, mapping.factor
        )

    def prepare(
        self, edit: GeometryEdit, view: GeometrySource, *, deferred: bool = False
    ) -> dict[Scope, Pose]:
        """Conjugate a sheet gesture into the parent's axes, exactly once per branch."""
        changes: dict[Scope, Pose] = {}
        for scope, motion in edit.transforms.items():
            if not isinstance(scope, Scope):
                continue
            parent = enclosing(scope)
            local = self._local.get(scope, IDENTITY)
            inherited = parent is not None and edit.transforms.get(parent) == motion
            # A translation commutes with measuring the center. Only a turn or
            # scale needs a previously unobserved origin before remeasurement.
            origin = None
            if (
                not deferred
                and (motion.degrees or motion.factor != 1)
                and not isinstance(scope, Page)
            ):
                if scope not in self._origins and (pivot := Selection((scope,), view).pivot()):
                    origin = self.world(scope).inverse().apply(pivot)
            if not inherited:
                outer = self.world(parent)
                # A nested explicit gesture already contains its parent's motion.
                # Enter through the published axes and leave through the proposed ones.
                proposed = self.world(parent, changes) if parent in edit.transforms else outer
                source = local.then(outer)
                if (
                    not source.identity
                    and not source.degrees
                    and source.factor == 1
                    and (motion.degrees or motion.factor != 1)
                ):
                    # Express an earlier drag about the final gesture's pivot.
                    # Carrying a zero pivot through the turn instead changes
                    # the rounding of every member of this frame.
                    pivot = source.inverse().apply(motion.origin, precise=True)
                    local = Transform(
                        pivot,
                        motion.destination,
                        motion.degrees,
                        motion.factor,
                        point_digits=motion.point_digits,
                    ).then(proposed.inverse())
                else:
                    local = source.then(motion).then(proposed.inverse())
            if not inherited or origin is not None:
                changes[scope] = Pose(local, origin)
        return changes

    def install(self, changes: dict[Scope, Pose], undo: ExitStack) -> None:
        for scope, pose in changes.items():
            if pose.origin is not None and scope not in self._origins:
                undo.callback(self._origins.pop, scope, None)
                self._origins[scope] = pose.origin
            previous = self._local.get(scope)
            if pose.local == previous:
                continue
            self.scales.replace(scope, pose.local, undo)
            if previous is not None:
                undo.callback(self._local.__setitem__, scope, previous)
            elif not pose.local.identity:
                undo.callback(self._local.pop, scope, None)
            if pose.local.identity:
                self.expand(scope, undo)
                self._local.pop(scope, None)
            else:
                self._local[scope] = pose.local

    def promoted(self, group: Group) -> dict[Scope, Pose]:
        """Keep nested groups and fragments in place when a group is removed."""
        if (removed := self._local.get(group)) is None:
            return {}
        return {
            child: Pose(self._local.get(child, IDENTITY).then(removed))
            for child in group.children
            if isinstance(child, (Fragment, Group))
        }
