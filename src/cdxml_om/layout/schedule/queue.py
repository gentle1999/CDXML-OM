"""Index ordered requests by sheet, component and enclosing selection."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from math import copysign, isfinite
from operator import attrgetter

from cdxml_om._generated.models import Arrow, Bond, CDXMLRoot, Fragment, Group, Node, Page
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION, XYZ, Binding
from cdxml_om.geometry.coordinates.state import (
    Assignment,
    Control,
    ControlKey,
    ControlRead,
    Field,
    Parameter,
    Query,
)
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations.controls import DEFAULT_CONSUMERS, TableControls, controls_for
from cdxml_om.geometry.operations.controls.dependencies import IndependentInput, MotionKind
from cdxml_om.geometry.operations.gestures import Endpoint, Motion, MoveTo, PositionBasis
from cdxml_om.geometry.operations.local import difference
from cdxml_om.geometry.operations.markers import pose_candidates
from cdxml_om.geometry.operations.reference import ParentReference
from cdxml_om.geometry.operations.relations import LinkDelta
from cdxml_om.geometry.operations.transform import ZERO
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import Scope, containers, enclosing, sheet

from ..scene import Scene
from .crossings import CrossingPreviews
from .graph import Dependency
from .history import (
    Batch,
    ControlHistory,
    Joint,
    Operation,
    Projection,
    Request,
    anchor_write,
    discard_request,
    molecular_drivers,
    outputs,
)
from .reduction import compose_drags, continues, reduce_writes
from .topology import Relationships, Topology


@dataclass(frozen=True, slots=True)
class MutationRead:
    """Old controls needed before editing a link, member or indexed field."""

    members: tuple[CDXMLElement, ...]
    parent: CDXMLElement | None = None
    inserted: type[CDXMLElement] | None = None
    effect: Effect = Effect.NONE
    links: bool = False
    requests: tuple[Request, ...] = ()


class Schedule:
    """Find a transitive closure through pending selections and stable document links."""

    def __init__(self, relationships: Relationships, scene: Scene) -> None:
        self._relationships = relationships
        self.topology = Topology(relationships)
        self.shared_frame: Callable[[Group], bool] | None = None
        self._scene = scene
        self._poses = scene.poses
        self._requests: dict[Request, None] = {}
        self._ordered = True
        self._direct: dict[CDXMLElement, dict[Request, None]] = {}
        self._history = ControlHistory()
        self._inside: dict[Scope, set[Request]] = {}
        self._inputs: dict[CDXMLElement, dict[str, Assignment]] = {}
        self._strokes: dict[CDXMLElement, set[Request]] = {}
        self._marker_requests: dict[CDXMLElement, set[Request]] = {}
        self._defaults: dict[Request, None] = {}
        self._cutoff: int | None = None
        self._undo: ExitStack | None = None
        self._suspended: set[Request] = set()
        self._placements: frozenset[CDXMLElement] | None = None
        self.previews = CrossingPreviews()
        relationships.observe(self.topology_changed)

    def __bool__(self) -> bool:
        return len(self._requests) > len(self._suspended)

    @contextmanager
    def publishing(self, request: Request) -> Generator[None, None, None]:
        """Bind the declared placement set to this candidate and any retry."""
        with restore_writer(self, "_placements"):
            self._placements = request.affected
            yield

    def cleanup(self, fragment: Fragment) -> Iterator[Node]:
        """An older motion cannot acquire a newly enabled label follower."""
        admitted = self._placements
        for node in self.topology.cleanup(fragment):
            if admitted is None or any(scope in admitted for scope in containers(node)):
                yield node
            elif (root := outer_sheet(node)) is not None:
                if self.topology.branch(node, root) in admitted:
                    yield node

    def topology_changed(
        self, delta: LinkDelta | None = None, undo: ExitStack | None = None
    ) -> None:
        self.previews.clear()
        undo = undo or self._undo
        if delta is not None and self.topology.refresh(delta, undo):
            return
        if undo is None:
            self.topology.clear()
        else:
            undo.callback(setattr, self, "topology", self.topology)
            self.topology = Topology(self._relationships)

    def _reset_queue(self) -> None:
        self.previews.clear()
        self._suspended.clear()
        self._requests.clear()
        self._ordered = True
        self._direct.clear()
        self._history.clear()
        self._inside.clear()
        self._inputs.clear()
        self._strokes.clear()
        self._marker_requests.clear()
        self._defaults.clear()

    def clear(self) -> None:
        self._reset_queue()
        self.topology_changed()

    @contextmanager
    def isolate(
        self, revision: int, undo: ExitStack, *, links: bool
    ) -> Generator[Callable[[], None], None, None]:
        """Keep older requests lazy across an exclusively owned layout batch.

        Index each inverse at the corresponding tree revision. No untouched
        request needs to be visited, even when a partially solved batch aborts.
        """
        outer, cutoff = self._undo, self._cutoff
        suspended = self._suspended

        def commit() -> None:
            # A nested writer releases its own undo stack to the parent.
            # The suspension belongs to that stack until the outer commit.
            if outer is not None:
                return
            # Keep the chronological slots intact through every context exit.
            # A late abort can still restore each writer at its original index.
            for request in suspended:
                del self._requests[request]

        # Release ownership even if the first cleanup is interrupted while
        # unwinding a failed child. Do not leave this guard on the parent's
        # undo stack, where a later rollback could reactivate a closed writer.
        with ExitStack() as closing:
            closing.callback(self._end_isolation, outer, cutoff)
            try:
                self._cutoff = revision if self._requests or links else None
                self._undo = undo
                yield commit
            finally:
                self._end_isolation(outer, cutoff)
                closing.pop_all()

    def _end_isolation(self, outer: ExitStack | None, cutoff: int | None) -> None:
        self.previews.clear()
        if outer is None:
            self._suspended = set()
        self._undo = outer
        self._cutoff = cutoff

    def _preserve_inputs(self, owner: CDXMLElement) -> None:
        """Keep the touched owner's authored order, even across several flushes."""
        if self._undo is None:
            return
        if row := self._inputs.get(owner):
            self._undo.callback(self._inputs.__setitem__, owner, row.copy())
        else:
            self._undo.callback(self._inputs.pop, owner, None)

    def _undo_append(self, request: Request) -> None:
        if request in self._requests:
            self._remove(request)

    def _restore(self, request: Request) -> None:
        # The detached slot retains its parent's point trial. A trial made
        # inside this scope has a separate undo that will unstage it later.
        self._suspended.discard(request)
        if request not in self._requests:
            # The inner adapter already released this chronological slot when
            # its caller rejected the projection. A full read must order the
            # restored requests. Sparse reads already order their selected set.
            self._ordered = False
        self._index(request, restoring=True)
        if request.projection is not None:
            self._history.stage(request, request.projection)

    def predates_batch(self, request: Request) -> bool:
        return self._cutoff is not None and request.order <= self._cutoff

    def boundary(self, parent: Scope | None = None) -> MutationRead | None:
        """Commit new commands together, including just their real predecessors."""
        if self._cutoff is None:
            return None
        requests: list[Request] = []
        for request in reversed(self._requests):
            if self.predates_batch(request):
                break
            if request not in self._suspended:
                requests.append(request)
        return MutationRead((), parent=parent, requests=tuple(requests))

    def input(self, owner: CDXMLElement, key: str) -> Assignment | None:
        row = self._inputs.get(owner)
        return row.get(key) if row else None

    def assignments(self, owner: CDXMLElement) -> tuple[Assignment, ...]:
        """The latest value of each local input, in authored insertion order."""
        return tuple(row.values()) if (row := self._inputs.get(owner)) else ()

    def has_input(self, owner: CDXMLElement) -> bool:
        return owner in self._inputs

    def moving_vertices(self, scope: Scope) -> Iterator[tuple[Node, Request]]:
        """Potential writers to local bond crossings, independent of current intersection."""
        self.topology.ensure()
        requests = set(self._inside.get(scope, ()))
        for other, dependency in self.topology.neighbors.get(scope, {}).items():
            if dependency is Dependency.CONTROL:
                requests.update(self._direct.get(other, ()))
                if isinstance(other, Scope):
                    requests.update(self._inside.get(other, ()))
        for request in requests:
            for item in molecular_drivers(request.command, self._inputs):
                if isinstance(item, Node):
                    yield item, request
                elif isinstance(item, Scope):
                    # A group can store a stroke whose endpoints live inside
                    # a different fragment. A turn of that fragment moves it.
                    for controller in self.topology.neighbors.get(item, {}):
                        if isinstance(controller, Bond) and controller.parent is scope:
                            yield controller.begin, request
                            yield controller.end, request

    def scales_strokes(self, owner: CDXMLElement) -> bool:
        """A scaled pen can be owned by the mark or by one of its containers."""
        if not self._strokes:
            return False
        return owner in self._strokes or any(p in self._strokes for p in containers(owner))

    def marker_read(self, owner: CDXMLElement | None) -> MutationRead | None:
        """Only a turn or scale of an explicit target can add a pose annotation."""
        if not self._marker_requests or isinstance(owner, Group):
            return None
        if owner is None:
            requests = {r for entries in self._marker_requests.values() for r in entries}
        else:
            requests = set(self._marker_requests.get(owner, ()))
            # An equilibrium group stores the pair's local pose on its shaft.
            if isinstance(owner, Arrow) and isinstance(parent := owner.parent, Group):
                requests.update(self._marker_requests.get(parent, ()))
        return MutationRead((), requests=tuple(requests)) if requests else None

    def append(self, command: Operation, *, before: int, revision: int) -> None:
        baseline: int | None = before
        independent: IndependentInput | None = None
        if self._requests:
            previous = next(reversed(self._requests))
            if (
                previous.order == before
                and previous not in self._suspended
                and previous.projection is None
                and not self.predates_batch(previous)
                and (combined := self._replacement(previous, command)) is not None
            ):
                if isinstance(combined, Control) and not isinstance(previous.command, Control):
                    # An explicit assignment owns the spelling and the input
                    # index. Replace the wider gesture's complete write set.
                    self._remove(previous)
                    baseline, command = previous.before, combined
                else:
                    self.previews.retire(previous)
                    if isinstance(combined, Control):
                        self._inputs[combined.owner][combined.property_id] = combined
                    previous.command = combined
                    previous.order = revision
                    self._preview(previous)
                    return
            elif previous.order == before and (pair := self._disjoint_write(command, previous)):
                prior, command = pair
                # The source point remains unchanged until this run publishes.
                # Keep its numeric checks while revalidating live relations.
                independent = prior.independent
                self._remove(prior)
                baseline = None
        owners: tuple[CDXMLElement, ...]
        if isinstance(command, (Control, Parameter)):
            self._preserve_inputs(command.owner)
            self._inputs.setdefault(command.owner, {})[command.property_id] = command
            owners = (command.owner,)
        else:
            owners = command.targets
        root = outer_sheet(owners[0])
        needs_origin = False
        if isinstance(command, MoveTo) and command.basis is PositionBasis.PARENT:
            # The first local write fixes the origin at its place in the queue.
            # Earlier sibling edits can affect that measurement.
            parent = ParentReference.of(owners).axes
            if parent is not None and self._poses.origin(parent) is None:
                owners = (*owners, parent)
                # A parent and its child can share one branch inside a table.
                # Its first measurement still needs the earlier sibling edits.
                needs_origin = True
        if not isinstance(command, Parameter) and command.companions:
            # A sibling annotation can have an independently readable baseline.
            # Its full transform belongs to this request, outside pivot selection.
            owners = (*owners, *command.companions)
        if isinstance(command, Motion) and command.pen_targets:
            # A level moves three nodes but owns two independently readable pens.
            owners = (*owners, *command.strokes)
        if isinstance(command, Motion) and not command.bounded:
            # Preserve atomic rollback of the containing frame if squared
            # distances may overflow during evaluation, even for isolated atoms.
            owners = (*owners, *(parent for o in owners if (parent := enclosing(o)) is not None))
        if isinstance(command, (Control, Parameter)) and isinstance(command.owner, CDXMLRoot):
            # Sheetless settings have no drawing consumers. A default reaches
            # just the components that inherit it. A crop encloses every page.
            document = command.owner
            if command.property_id == BOX.property_id:
                members: frozenset[CDXMLElement] = frozenset(document.pages)
                keys: tuple[ControlKey, ...] | None = None
            else:
                effect = controls_for(document).effect(command.property_id)
                members = frozenset(
                    self.topology.branch(item, page)
                    for item in DEFAULT_CONSUMERS.members(document, effect)
                    if (page := outer_sheet(item)) is not None
                )
                # A new stroke or font changes the measured ink. Its clients'
                # intrinsic points still have their own ordered writers.
                keys = ()
        elif (
            isinstance(command, Control)
            and command.owner is root
            and controls_for(command.owner).fixed_attributes
            and self._uncropped(command.owner)
            and self.input(command.owner.document.root, BOX.property_id) is None
        ):
            # Keep the paper assignment in the sheet index for output and
            # deletion. It is not a gesture on all the descendants. With an
            # authored crop paper_frame() can depend on the previous dimensions.
            members = frozenset()
            keys = ()
        else:
            members = frozenset(
                self.topology.branch(o, page) if (page := outer_sheet(o)) is not None else o
                for o in owners
            )
            keys = outputs(command) if root and len(members) == 1 and not needs_origin else None
        request = Request(revision, root, command, members, keys, baseline, independent=independent)
        if root is not None:
            drivers = molecular_drivers(command, self._inputs)
            cells = isinstance(command, Motion) and TableControls.moves_contents(
                command.degrees, command.factor
            )
            placements = self.topology.placements(
                drivers,
                through_cells=cells,
                include_external_vertices=isinstance(command, (Motion, MoveTo))
                and command.include_external_vertices,
            )
            request.followers = frozenset(placements) - members
        # Reversal must use the original index keys. Ancestors can have
        # changed since enqueue, and a discarded transaction can be finalized
        # after the document's weak wrapper cache has been cleared.
        parents = {parent for member in request.affected for parent in containers(member)}
        if root is not None:
            parents.add(root)
        request.parents = tuple(parents)
        if self._undo is not None:
            self._undo.callback(self._undo_append, request)
        self._index(request)

    def _preview(self, request: Request) -> None:
        """An isolated vertex can change swept extents only inside its own fragment."""
        if not self.previews.domains:
            return
        if (
            not request.writes
            or request.followers
            or any(member in self.topology.neighbors for member in request.components)
        ):
            self.previews.clear()
            return
        nodes: dict[Node, None] = {}
        scope: Fragment | None = None
        for item, slot in request.writes:
            if (
                not isinstance(item, Node)
                or slot not in (POSITION, XYZ)
                or not isinstance(parent := item.parent, Fragment)
                or (scope is not None and parent is not scope)
            ):
                self.previews.clear()
                return
            scope = parent
            nodes[item] = None
        if scope is not None:
            self.previews.append(scope, request, tuple(nodes))

    def _index(self, request: Request, *, restoring: bool = False) -> None:
        if restoring:
            self.previews.clear()
        else:
            self._preview(request)
        command, root = request.command, request.sheet
        # Keep this slot until every secondary index has been removed. An
        # interrupted insertion or release can then undo just this request.
        self._requests[request] = None
        if isinstance(command, Motion):
            for owner in command.strokes:
                self._strokes.setdefault(owner, set()).add(request)
        if isinstance(command, Motion) and (command.degrees or command.factor != 1):
            for owner in pose_candidates(command.targets):
                self._marker_requests.setdefault(owner, set()).add(request)
        if root is None:
            self._defaults[request] = None
        self._history.append(request, restoring=restoring)
        for member in request.affected:
            self._direct.setdefault(member, {})[request] = None
        for parent in request.parents:
            self._inside.setdefault(parent, set()).add(request)

    def _rigid(self, previous: Request, following: Motion, combined: Motion) -> bool:
        """Do not fuse partial molecular motion or inversions of rotated local axes."""
        move = previous.command
        if not isinstance(move, Motion) or len(move.targets) != 1 or previous.sheet is None:
            return False
        if previous.followers:
            return False
        target = move.targets[0]
        if isinstance(target, Scope):
            # Only an inherited translation composes without individually
            # rounding points, captions or enclosing frames between gestures.
            kind = MotionKind.DRAG | MotionKind.UNIFORM
            return (
                len(self._inside[previous.sheet]) == 1
                and target.parent is previous.sheet
                and not target.annotations
                and self._poses.untransformed(target)
                and self._scene.can_inherit(target, kind)
                and self.topology.uniform(target, kind)
                and self._uncropped(target)
            )
        if move.origin != ZERO or following.origin != ZERO:
            return False
        source = self._independent_input(previous, target, POSITION)
        if source is None or source.point is None:
            return False
        # Rounding and large offsets can change the result of regrouping.
        # Use the component's actual point projection, including signed zero.
        step = move.translation().point(source.point)
        ordered = following.translation().point(step)
        final = combined.translation().point(source.point)
        return (
            source.accepts(step)
            and source.accepts(final)
            and ordered == final
            and difference(ordered, final) is None
        )

    def _isolated(self, prior: Request, owner: CDXMLElement) -> bool:
        if (
            prior.sheet is None
            or prior.followers
            or not self._poses.untransformed(enclosing(owner))
            or any(len(self._direct[c]) > 1 for c in prior.components)
            or any(p in self._direct for p in containers(owner))
        ):
            return False
        self.topology.ensure()
        return owner not in self.topology.neighbors and all(
            c not in self.topology.neighbors for c in prior.components
        )

    def _independent_input(
        self, prior: Request, owner: CDXMLElement, slot: Binding
    ) -> IndependentInput | None:
        if prior.independent is not None:
            return prior.independent
        adapter = controls_for(owner)
        try:
            if source := adapter.independent_input(slot):
                mark = adapter.layout_owner
                if self._isolated(prior, mark) and (
                    self.independent_points(mark)
                    if adapter.atom is not None
                    else mark.parent is prior.sheet and self._uncropped(mark)
                ):
                    prior.independent = source
                    return source
        except CodecError:
            # A direct write can repair a malformed imported field.
            pass
        return None

    def _replacement(self, prior: Request, command: Operation) -> Operation | None:
        """Preserve the input revision, observed controls and XML spelling of a run."""
        if self.shared_frame is not None and any(
            isinstance(scope, Group) and self.shared_frame(scope) for scope in prior.parents
        ):
            # Each intermediate pivot contributes to the retained marker spelling.
            return None
        first = prior.command
        if isinstance(command, Motion):
            combined = compose_drags(first, command)
            return combined if combined and self._rigid(prior, command, combined) else None
        if self._overwrites(prior, command) or (
            (points := prior.replacement(command)) and self._replaceable(prior, *points)
        ):
            return command
        if not isinstance(first, (MoveTo, Endpoint)) and not isinstance(
            command, (MoveTo, Endpoint)
        ):
            return None
        old, new = anchor_write(first), anchor_write(command)
        if old is None or new is None or old[0] is not new[0]:
            return None
        owner, target = new
        source = self._independent_input(prior, owner, POSITION)
        if (
            source is None
            or source.point is None
            or not source.accepts(old[1])
            or not source.accepts(target)
            # A motion to the same coordinates is a no-op, including
            # when only the sign of a zero would otherwise change.
            or any(
                v == 0 and copysign(1.0, v) < 0
                for p in (source.point, old[1], target)
                for v in (p.x, p.y)
            )
        ):
            return None
        if isinstance(first, Control):
            # Once an input was assigned explicitly, later gestures continue
            # to use the field codec's spelling instead of the imported one.
            return Control(owner, POSITION, target)
        return command

    def _disjoint_write(
        self, command: Operation, last: Request
    ) -> tuple[Request, Operation] | None:
        """Use the same replacement proof across intervening independent branches.

        No scope, dependency or previously observed projection may read the old
        placement. Check the live indexes even when the adapter has already
        certified the input range of an earlier adjacent run.
        """
        if isinstance(command, (Control, Parameter)):
            target = command.owner
        elif len(command.targets) == 1:
            target = command.targets[0]
        else:
            return None
        if isinstance(target, (Scope, CDXMLRoot)):
            return None
        root = outer_sheet(target)
        if root is None:
            return None
        branch = self.topology.branch(target, root)
        pending = self._direct.get(branch)
        if pending is None or len(pending) != 1:
            return None
        prior = next(iter(pending))
        if (
            prior is last
            or self.predates_batch(prior)
            or prior.projection is not None
            or prior.previous
            or prior.components != frozenset((branch,))
            or not self._isolated(prior, branch)
        ):
            return None
        # An intervening fragment member can observe contacts with this
        # vertex even if the connectivity index names a different component.
        if isinstance(host := branch.parent, Fragment) and len(self._inside[host]) > 1:
            return None
        combined = self._replacement(prior, command)
        return (prior, combined) if combined is not None else None

    def _overwrites(self, prior: Request, command: Operation) -> bool:
        """Retain the final absolute input when no intermediate placement can escape."""
        first = prior.command
        return (
            prior.accepts is None
            and isinstance(first, Control)
            and isinstance(command, Control)
            and first.owner is command.owner
            and first.slot is command.slot
            # Point assignments have their own reversible frame policy.
            and first.slot not in controls_for(first.owner).point_inputs
            and (source := self._independent_input(prior, first.owner, first.slot)) is not None
            and source.accepts(first.value)
            and source.accepts(command.value)
        )

    def _replaceable(self, prior: Request, key: ControlKey, first: Vec, last: Vec) -> bool:
        """Keep the original rollback revision and the final value of an unobserved drag."""
        if not isfinite(last.dot(last)):
            return False
        if prior.accepts is not None:
            return prior.accepts(last)
        owner, slot = key
        if not isfinite(first.dot(first)):
            return False
        adapter = controls_for(owner)
        if slot not in adapter.point_inputs or not self._isolated(prior, owner):
            return False
        # Never read a previously derived frame just to optimize an append.
        # The component may certify that a stored frame follows reversibly.
        try:
            if adapter.atom is not None and self.independent_points(owner):
                return True
            margins = self._scene.frame_margins(owner)
            if margins is None and self._scene.get(owner, BOX) is not None:
                return False
            if (
                owner.parent is prior.sheet
                and self._uncropped(owner)
                and (accepts := adapter.replacement_check(slot, margins=margins))
                and accepts(first)
                and accepts(last)
            ):
                prior.accepts = accepts
                return True
        except CodecError:
            # A command can itself be repairing a malformed legacy input.
            pass
        return False

    def independent_points(self, member: CDXMLElement) -> bool:
        """No captions, external links, containing frames or document crop."""
        branch = self.topology.point_scope(member)
        if branch is not None:
            if not self.topology.uniform(branch, MotionKind.POINT):
                return False
            if not self._scene.can_inherit(branch, MotionKind.POINT):
                return False
        elif (
            not controls_for(member).independent_handles
            or member in self.topology.neighbors
            or outer_sheet(member) is not member.parent
        ):
            return False
        return self._uncropped(member)

    def _uncropped(self, member: CDXMLElement) -> bool:
        root = member.document.root
        if crop := self._scene.get(root, BOX):
            return not crop.present
        if current := self._scene.inputs.get(root, BOX):
            return current.value is None
        try:
            return BOX.input(root) is None
        except CodecError:
            return False

    def stage(self, request: Request, projection: Projection) -> None:
        if self._undo is not None and self.predates_batch(request):
            self._undo.callback(self._history.unstage, request)
        self._history.stage(request, projection)

    def control(self, key: ControlKey) -> Field | None:
        return self._history.value(key)

    def _shared_writers(self, scope: Scope) -> bool:
        """Do multiple operations contribute to the same inferred pivot?"""
        return (
            isinstance(scope, Group)
            and self.shared_frame is not None
            and len(self._inside.get(scope, ())) > 1
            and self.shared_frame(scope)
        )

    def _controls(self, query: ControlRead, starts: set[CDXMLElement]) -> Batch | None:
        """Resolve exact writers, preserving the prefix for shared placements.

        A later change to a neighbour may alter ink, never an intrinsic point.
        A shared gesture, unresolved parent frame or external controller still
        needs the complete dependency closure, including its rollback scope.
        """
        preserve_ink = False
        for branch in starts:
            if self._history.coupled(branch) or (
                isinstance(branch, Scope)
                and len(self._inside.get(branch, ())) > len(self._direct.get(branch, ()))
            ):
                return None
            for scope in containers(branch):
                if scope is not branch and scope in self._direct:
                    return None
                # A point can be read independently, but the frame corrections
                # for siblings must be committed in their original order.
                preserve_ink |= self._shared_writers(scope)
            for other, dependency in self.topology.neighbors.get(branch, {}).items():
                if (
                    other in self._direct
                    or (isinstance(other, Scope) and other in self._inside)
                    or any(p in self._direct for p in containers(other))
                ):
                    if dependency is Dependency.CONTROL:
                        return None
                    # Keep shared ink chronological even when the points on
                    # either side of a crossing are observed out of order.
                    preserve_ink = True
        batch = self._history.writers(
            query,
            starts,
            self._direct,
            self.independent_points,
            preserve_ink=preserve_ink,
            defaults=self._defaults,
        )
        if (
            batch is not None
            and not batch.defer_followers
            and any(request.followers for request in batch.requests)
            and self._closure(starts).difference(batch.requests)
        ):
            # The intrinsic point is readable now. Its label writes must stay
            # in order with the other branch's controls and enclosing motions.
            return Batch([r for r in batch.requests if r.projection is None], True)
        return batch

    def _published_members(self, request: Request) -> Iterator[CDXMLElement]:
        """A dormant style consumer cannot affect an ancestor's pivot."""
        if request.sheet is not None or request.writes is None:
            yield from request.affected
            return
        for item in request.affected:
            if (
                len(self._direct[item]) == 1
                and item not in self.topology.neighbors
                and not self.scales_strokes(item)
            ):
                try:
                    if not controls_for(item).measures_defaults():
                        continue
                except CodecError:
                    # An unreadable visibility flag cannot prove independence.
                    pass
            yield item

    def _closure(
        self, starts: set[CDXMLElement], included: set[Request] | None = None
    ) -> set[Request]:
        ready: set[Request] = included if included is not None else set()
        visited: set[tuple[CDXMLElement, bool]] = set()
        shared: set[Scope] = set()
        # Reading ink follows only outgoing dependencies. A queued operation
        # can also move its readers, which join the same rollback boundary.
        pending = [(item, False) for item in starts]
        pending.extend(
            (item, True) for request in ready for item in self._published_members(request)
        )
        while pending:
            current, publishing = pending.pop()
            if (current, publishing) in visited:
                continue
            visited.add((current, publishing))
            pending.extend(
                (other, publishing)
                for other in self.topology.dependencies(current, publishing, self._inputs)
            )
            # A child depends on a gesture on its parents, but need not pull in
            # siblings unless the parent itself is being edited or observed.
            linked = set(self._direct.get(current, ()))
            for scope in containers(current):
                linked.update(self._direct.get(scope, ()))
                if publishing and scope not in shared and self._shared_writers(scope):
                    shared.add(scope)
                    linked.update(self._inside[scope])
            if isinstance(current, Scope):
                linked.update(self._inside.get(current, ()))
            for request in linked - ready:
                ready.add(request)
                pending.extend((item, True) for item in self._published_members(request))
        return ready

    def _remove(self, request: Request, *, retain: bool = False) -> None:
        self.previews.retire(request)
        if retain:
            # Keep the chronological slot until commit, independently of all
            # active writer indexes. Undo can restore it without moving siblings.
            self._suspended.add(request)
        self._history.remove(request, retain=retain)
        if isinstance(command := request.command, (Control, Parameter)):
            row = self._inputs.get(command.owner)
            if row is not None and row.get(command.property_id) is command:
                del row[command.property_id]
                if not row:
                    del self._inputs[command.owner]
        elif isinstance(command, Motion):
            if command.degrees or command.factor != 1:
                for owner in pose_candidates(command.targets):
                    discard_request(self._marker_requests, owner, request)
            for owner in command.strokes:
                discard_request(self._strokes, owner, request)
        if request.sheet is None:
            self._defaults.pop(request, None)
        for component in request.affected:
            discard_request(self._direct, component, request)
        for parent in request.parents:
            discard_request(self._inside, parent, request)
        if not retain:
            del self._requests[request]

    def stable_axes(self, scope: Scope) -> bool:
        """A child's placement cannot move an established parent origin."""
        if outer_sheet(scope) is not sheet(scope):
            return False
        return not any(owner in self._direct for owner in containers(scope))

    def waiting(self, query: CDXMLElement | ControlRead) -> bool:
        """Avoid looking up any requests while reading an untouched sheet."""
        owner = query.items[0] if isinstance(query, ControlRead) else query
        if (root := outer_sheet(owner)) is None or root in self._inside:
            return True
        self.topology.ensure()
        return root in self.topology.pages

    def _mutation(self, read: MutationRead) -> set[Request]:
        """Resolve the old participants while their original links still exist."""
        self.topology.ensure()
        included = set(read.requests)
        starts: set[CDXMLElement] = set()
        if read.links and read.members and read.inserted is None:
            for fragment in self.topology.participants.get(read.members[0], ()):
                if (root := outer_sheet(fragment)) is not None:
                    starts.add(self.topology.branch(fragment, root))
        members = (
            self.topology.link_inputs(read.members, rebinding=read.parent is None)
            if read.links
            else read.members
        )
        for member in members:
            root = outer_sheet(member)
            starts.add(self.topology.branch(member, root) if root else member)
        parent = read.parent
        if parent is not None and not isinstance(parent, CDXMLRoot):
            root = outer_sheet(parent)
            if isinstance(parent, (Page, Group)) and root is sheet(parent):
                # A transform on the old container must finish before an
                # incoming member can join it. Siblings remain independent.
                for ancestor in containers(parent):
                    included.update(self._direct.get(ancestor, ()))
            else:
                starts.add(self.topology.branch(parent, root) if root else parent)
        if read.inserted is not None and self._defaults:
            inherited = DEFAULT_CONSUMERS.incoming(read.inserted, parent)
            for request in self._defaults:
                command = request.command
                if isinstance(command, (Control, Parameter)) and (
                    inherited & controls_for(command.owner).effect(command.property_id)
                ):
                    included.add(request)
        if read.effect and read.members:
            for member in DEFAULT_CONSUMERS.members(read.members[0].document.root, read.effect):
                if (root := outer_sheet(member)) is not None:
                    starts.add(self.topology.branch(member, root))
        return self._closure(starts, included)

    def take(self, query: Query | MutationRead) -> Batch:
        """Select pending requests without disturbing their chronology.

        An implicit read may span several independent transactions. Keep their
        slots until the solve succeeds so rejection can discard only the
        failing dependency closure, without rebuilding untouched indexes.
        """
        if isinstance(query, MutationRead):
            return self._batch(self._mutation(query))
        owner = query.items[0] if isinstance(query, ControlRead) else query
        current = outer_sheet(owner) if owner is not None else None
        if current is None and isinstance(query, ControlRead) and owner is not None:
            slot = query.slot
            # Only the actual crop observes the union of all sheets. Reading
            # a setting or a resource's own attributes has no such dependency.
            crop = (
                isinstance(owner, CDXMLRoot)
                and slot in (None, BOX)
                and (
                    self.input(owner, BOX.property_id) is not None
                    or (bool(self._inside) and not self._uncropped(owner))
                )
            )
            if not crop:
                selected = {
                    request
                    for request in self._defaults
                    if isinstance(command := request.command, (Control, Parameter))
                    and command.owner is owner
                    and (slot is None or slot.property_id == command.property_id)
                }
                if any(request.affected for request in selected):
                    self.topology.ensure()
                    self._closure(set(), selected)
                return self._batch(selected)
        if current is None:
            batch = (
                [r for r in self._requests if r not in self._suspended]
                if self._suspended
                else list(self._requests)
            )
            if not self._ordered:
                batch.sort(key=attrgetter("order"))
            return Batch(batch)
        self.topology.ensure()
        starts: set[CDXMLElement]
        if isinstance(query, ControlRead) and current not in query.items:
            starts = {self.topology.branch(o, outer_sheet(o) or current) for o in query.items}
            direct = self._controls(query, starts)
            if direct is not None:
                return direct
        else:
            # A page reads all of its own branches. A link leaving this sheet
            # carries only the corresponding remote controls and placements.
            starts = {current}
        return self._batch(self._closure(starts))

    @staticmethod
    def _batch(needed: set[Request]) -> Batch:
        return Batch(sorted(needed, key=attrgetter("order")))

    def _stationary_cleanup(
        self, scope: Fragment, followers: frozenset[CDXMLElement], count: int
    ) -> bool:
        """A fixed reaction partner may receive one centering correction.

        A pending edit of the partner, a linked driver or an enclosing pivot
        can observe its previous baseline and therefore requires ordering.
        """
        for node in self.topology.cleanup(scope):
            root = outer_sheet(node)
            if root is None:
                return False
            member = self.topology.branch(node, root)
            if (
                member not in followers
                or len(self._direct[member]) != count
                or member in self.topology.neighbors
                or not self._poses.untransformed(enclosing(node))
                or not controls_for(node).stationary_cleanup
            ):
                return False
            for host in containers(node):
                if host in self._direct or host in self.topology.neighbors:
                    return False
                if isinstance(host, (Fragment, Group)) and (
                    host.object_tags or self._shared_writers(host)
                ):
                    return False
        return True

    def _closed(
        self,
        branch: CDXMLElement,
        requests: list[Request],
        fixed: Callable[[Group | Fragment | CDXMLRoot], bool] | None,
        *,
        native: bool,
    ) -> bool:
        """Only a publishing pass must prove that enclosing frames are stable."""
        trial = fixed is None
        if isinstance(branch, Scope):
            return False
        active = self._direct[branch]
        followers = requests[0].followers
        if any(row.followers != followers for row in requests):
            return False
        if followers and (
            len(requests[0].components) != 1 or not trial and len(active) != len(requests)
        ):
            return False
        if len(active) != len(requests):
            # A sparse point read sees a full writer chain for the selected
            # controls only. Do not cross a motion on a different slot or
            # discard an already staged input from an earlier projection.
            if self._history.coupled(branch) or any(not r.writes for r in requests):
                return False
            selected = set(requests)
            if any(
                previous not in selected
                and not (trial and previous in active and continues(row, previous))
                for row in requests
                for previous in row.previous.values()
            ):
                return False
        sheet = requests[0].sheet
        if sheet is None or not self._poses.untransformed(enclosing(branch)):
            return False
        if not native and any(self.predates_batch(row) for row in requests):
            # Earlier native commands still own the original metadata rules
            # when a canvas projection temporarily delegates its own markers.
            return False
        self.topology.ensure()
        if branch in self.topology.neighbors:
            return False

        def point(command: Operation) -> bool:
            if isinstance(command, Motion):
                return (
                    len(command.targets) == 1
                    and isinstance(command.targets[0], Node)
                    and not command.degrees
                    and command.factor == 1
                )
            anchor = anchor_write(command)
            return anchor is not None and isinstance(anchor[0], Node)

        def stable(owner: CDXMLRoot | Fragment | Group) -> bool:
            # A trial exposes only intrinsic points. It must not measure a
            # frame just to decide whether that frame can skip revisions.
            # Publication checks the saved reference against the old ink and
            # replays in order when an intermediate edge could change it.
            return (
                isinstance(branch, Node)
                and all(point(row.command) for row in requests)
                and (fixed is None or fixed(owner))
            )

        if followers and not all(point(row.command) for row in requests):
            return False
        if not self._uncropped(branch) and not stable(branch.document.root):
            return False
        for scope in containers(branch):
            if scope in self._direct or scope in self.topology.neighbors:
                return False
            if scope is sheet:
                return True
            if (
                not isinstance(scope, (Fragment, Group))
                or scope.object_tags
                or self._shared_writers(scope)
                or (BOX.explicit(scope) and not stable(scope))
            ):
                return False
            # A point trial never cleans a label or consumes its old placement.
            if (
                not trial
                and isinstance(scope, Fragment)
                and not self._stationary_cleanup(scope, followers, len(requests))
            ):
                return False
        return False

    def work(
        self, batch: Batch, fixed: Callable[[Group | Fragment | CDXMLRoot], bool], *, native: bool
    ) -> Batch:
        """Plan only the selected writes, sharing each frame proof for this pass."""
        frames: dict[Group | Fragment | CDXMLRoot, bool] = {}

        def stable(owner: Group | Fragment | CDXMLRoot) -> bool:
            if owner not in frames:
                frames[owner] = (
                    not isinstance(owner, CDXMLRoot) or len(owner.pages) == 1
                ) and fixed(owner)
            return frames[owner]

        check = None if batch.defer_followers else stable
        return reduce_writes(
            batch, lambda branch, rows: self._closed(branch, rows, check, native=native)
        )

    def sweep(self, requests: list[Request]) -> dict[Request, tuple[Point2D, Operation | None]]:
        """Return exact intermediate vertices and complete final point trials.

        Unrelated stationary strokes need the swept envelope, not every
        displacement of labels and spatial controls. Leave the final writer
        of each point intact so a later relative edit can read both p and xyz.
        """
        if len(requests) < 2:
            return {}
        owners: set[CDXMLElement] = set()
        for row in requests:
            if not row.writes or row.projection is not None:
                return {}
            owner, first = row.writes[0]
            if (
                not isinstance(owner, Node)
                or first is not POSITION
                or any(
                    item is not owner or slot not in (POSITION, XYZ) for item, slot in row.writes
                )
            ):
                return {}
            owners.add(owner)
        if len(owners) == len(requests):
            return {}
        path: dict[Request, Point2D] = {}
        plan = reduce_writes(
            Batch(requests, defer_followers=True),
            lambda member, rows: self._closed(member, rows, None, native=False),
            path=path,
        )
        if len(plan.requests) == len(requests):
            return {}
        return {row: (point, plan.trials.get(row)) for row, point in path.items()}

    def rejected(
        self, batch: list[Request], step: Request | Joint | tuple[Parameter, ...] | None
    ) -> list[Request]:
        """Keep unconnected edits pending when a combined read rejects one step.

        The implicit read has already undone all candidate effects. Reuse the
        same closure as publication, excluding requests outside this read.
        Failures in a shared observer have no identifiable single writer.
        """
        if step is None or len(batch) == 1:
            return batch
        if isinstance(step, Joint):
            step = step.requests[0]
        failed = (
            step if isinstance(step, Request) else next(r for r in batch if r.command is step[0])
        )
        self.topology.ensure()
        related = self._closure(set(), {failed})
        return [request for request in batch if request in related]

    def release(self, batch: list[Request]) -> None:
        if self._undo is None and len(batch) == len(self._requests):
            self._reset_queue()
        else:
            for request in batch:
                retain = self._undo is not None and self.predates_batch(request)
                if self._undo is not None and retain:
                    self._undo.callback(self._restore, request)
                    if isinstance(command := request.command, (Control, Parameter)):
                        self._preserve_inputs(command.owner)
                self._remove(request, retain=retain)
