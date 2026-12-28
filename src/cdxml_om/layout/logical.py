"""Document-local logical edits and their last resolved geometry, in points.

Authored values, transforms and relationships are the inputs. The most recent
derived placement of a component is a read-only result, never a second editor.
Projection to a particular file format belongs to the document adapter.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import replace
from enum import Enum, auto
from itertools import count

from cdxml_om._generated.models import Bond, CDXMLRoot, Fragment, Group, Node, Text, TextRun
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import ComponentCoordinate, GeometryModel
from cdxml_om.geometry.coordinates.bindings import (
    BOX,
    POSITION,
    RUN_SIZE,
    Binding,
    CoordinateValue,
    binding_for,
)
from cdxml_om.geometry.coordinates.inputs import Basis
from cdxml_om.geometry.coordinates.state import (
    ComponentState,
    Control,
    ControlKey,
    Field,
    Parameter,
    Placement,
    Query,
)
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations import Composition, GeometryEdit, Selection, Transform
from cdxml_om.geometry.operations.changes import PositionGoal
from cdxml_om.geometry.operations.controls import DEFAULT_CONSUMERS, controls_for
from cdxml_om.geometry.operations.controls.dependencies import MotionKind
from cdxml_om.geometry.operations.gestures import (
    CurvePoints,
    Endpoint,
    Motion,
    MotionBatch,
    MoveTo,
    PositionBasis,
)
from cdxml_om.geometry.operations.reference import ParentReference
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import Scope, containers

from .engine import Solver
from .scene import Key, LocalOrigins, Membership, Rule, Scene, savepoint
from .schedule import (
    Joint,
    MutationRead,
    Operation,
    Projection,
    Relationships,
    Request,
    Schedule,
    crossing_inputs,
)


class _View(Enum):
    """The controls visible to one nested measurement or editor read."""

    EDITOR = auto()
    PUBLISHED = auto()
    CONTROLS = auto()


class LogicalGeometry:
    """The live document model and one current drawing for each outer sheet.

    A component activates typed inputs on demand. Explicit edits,
    relative displacements and ordered similarities stay typed. At a read
    boundary we fold the operations into the affected components, retaining
    their controls and the solved placements without retaining old versions.
    """

    def __init__(self, relationships: Relationships, *, basis: Basis | None = None) -> None:
        self._revisions = count(1)
        self.version = 0
        self.scene = Scene(basis)
        self.inputs = self.scene.inputs
        self.poses = self.scene.poses
        self.axes = LocalOrigins(self.scene)
        self.drawing = Drawing(self._drawing_inputs)
        self.schedule = Schedule(relationships, self.scene)
        self._view = _View.EDITOR
        self._prior: dict[ControlKey, Field] | None = None
        self.state = ComponentState(self.scene.control_axes)
        self.origins = self.scene.origins
        self.solver = Solver(
            self.scene, self.state, self.drawing, self.schedule.independent_points, self._placement
        )
        self.membership = Membership(self.scene, self.state, self.drawing, self._placement)
        self._reading: set[tuple[CDXMLElement, Key]] = set()

    @property
    def pending(self) -> bool:
        return bool(self.schedule) and not self.reading

    @property
    def reading(self) -> bool:
        """Nested measurements must consume only the active candidate's inputs."""
        return self._view is not _View.EDITOR or bool(self._reading)

    def _drawing_inputs(self) -> AbstractContextManager[None]:
        """Keep the active solver view intact during nested measurements."""
        return self.published() if self.pending else nullcontext()

    @property
    def edited(self) -> bool:
        return (
            bool(self.scene)
            or self.solver.proposed is not None
            or self._view is _View.CONTROLS
            or self._prior is not None
        )

    def append(self, change: Operation) -> None:
        if self._view is not _View.EDITOR:
            raise MutationError("cannot edit the document while solving layout")
        revision = next(self._revisions)
        # Index writes against the same committed inputs used for read discovery.
        # A queued second endpoint can switch a graphic from box to 3D controls,
        # but the endpoint edit cannot use that mode before the switch is solved.
        with self.published():
            self.schedule.append(change, before=self.version, revision=revision)
        self.version = revision

    def advance(self) -> None:
        """Never issue a revision previously observed by a caller, even after rollback."""
        self.schedule.previews.clear()
        self.version = next(self._revisions)

    @contextmanager
    def published(self, *, controls: bool = False) -> Generator[None, None, None]:
        """A partial read can only populate shared caches from committed inputs.

        A page plan may inspect unselected siblings while resolving one member.
        Their queued parameters must remain invisible until their own requests run.
        """
        with restore_writer(self, "_view"):
            self._view = _View.CONTROLS if controls else _View.PUBLISHED
            yield

    def _current(self, owner: CDXMLElement, key: str) -> Field | None:
        if self._prior is not None or self.pending or self._view is _View.CONTROLS:
            if slot := binding_for(owner, key):
                pair = owner, slot
                field = (
                    self._prior.get(pair)
                    if self._prior is not None
                    else self.schedule.control(pair)
                )
                if field is not None:
                    return field
        if self.pending and (setting := self.schedule.input(owner, key)):
            return setting
        # Rebuilding an old baseline can itself measure a join. It must use the
        # committed pen width even when a candidate style is under evaluation.
        if not self._reading and (parameter := self.solver.parameter(owner, key)):
            return parameter
        return self.state.read(owner, key)

    def read(self, item: CDXMLElement, key: str) -> Field | None:
        if (field := self._current(item, key)) is not None:
            return field
        slot = binding_for(item, key) or key
        if rule := self.scene.get(item, slot):
            return self._placement(item, slot, rule).field
        return None

    def present(self, owner: CDXMLElement, key: str) -> bool | None:
        if (field := self._current(owner, key)) is not None:
            return field.value is not None
        rule = self.scene.get(owner, binding_for(owner, key) or key)
        return rule.present if rule else None

    def _placement(self, owner: CDXMLElement, key: Key, rule: Rule) -> Placement:
        if placement := self.state.cached(owner, key):
            return placement
        entry = owner, key
        if entry in self._reading:
            raise MutationError(f"cyclic geometry dependency on {type(owner).__name__}")
        with ExitStack() as reading:
            reading.callback(self._reading.discard, entry)
            self._reading.add(entry)
            placement = self.scene.resolve(owner, key, rule, self.drawing)
            self.state.cache(owner, key, placement)
            # Release before handing the value to the caller. The context
            # still owns the cleanup if cancellation interrupts this line.
            reading.close()
            return placement

    def fields(self, item: CDXMLElement | None = None) -> Iterator[Placement]:
        for owner, key, rule in self.scene.entries(item):
            yield self._placement(owner, key, rule)
        yield from self.scene.inherited(item, state=self.state)

    def evict(self) -> None:
        if self.reading:
            raise MutationError("cannot discard geometry while solving layout")
        self.schedule.previews.clear()
        self.state.clear()
        self.drawing.invalidate()

    def changed(
        self,
        pages: set[Scope] | None = None,
        *,
        measured: bool = False,
    ) -> None:
        """Membership, references and inherited resources can affect other sheets."""
        self.advance()
        # Source partitions publish their own typed link changes, independently
        # of which sheets require new ink measurements.
        if measured:
            # Local reflows already installed the changed fields and rebound
            # stationary followers. Their siblings still have valid placements.
            return
        if pages is None:
            self.state.clear()
        else:
            self.state.invalidate(pages)
        self.drawing.invalidate(pages)

    def clear(self) -> None:
        self.axes.clear()
        self.scene.clear()
        self.state.clear()
        self.schedule.clear()
        self.drawing.invalidate()

    def discard(self, owner: CDXMLElement, undo: ExitStack) -> None:
        if isinstance(owner, Scope):
            self.axes.discard(owner, undo)
        self.scene.discard(owner, undo)
        self.state.discard(owner, undo)

    def _selection(
        self, items: tuple[CDXMLElement, ...], undo: ExitStack | None = None
    ) -> Selection:
        return Selection(
            items,
            self.drawing,
            poses=self.poses,
            undo=undo,
            independent_frame=self.axes.independent,
        )

    def _closed(self, scope: Scope, kind: MotionKind, *, uniform: bool = False) -> bool:
        if not self.scene.can_inherit(scope, kind):
            return False
        if uniform or self.scene.restrictions.needs_uniform(scope):
            kind |= MotionKind.UNIFORM
        return self.schedule.topology.uniform(scope, kind)

    def _inherit_drags(self, batch: MotionBatch, undo: ExitStack) -> bool:
        """Keep independent translations local even with shared outer frames."""
        if batch.parents:
            return False
        moves: dict[Scope, Transform] = {}
        for command in batch.commands:
            if (
                len(command.targets) != 1
                or command.companions
                or command.strokes
                or command.degrees
                or command.factor != 1
                or not command.bounded
            ):
                return False
            scope = command.targets[0]
            if (
                not isinstance(scope, Scope)
                or scope in moves
                or not self._closed(scope, MotionKind.DRAG)
            ):
                return False
            moves[scope] = command.translation()
        if any(p in moves and p is not s for s in moves for p in containers(s)):
            return False
        # Partial shafts still need their adapters to follow the saved frame.
        boxed = {c.owner for c in batch.controls if c.slot is BOX and c.value is not None}
        for binding in batch.controls:
            owner = binding.owner
            policy = controls_for(owner).inheritance
            if (
                owner not in boxed
                or policy is None
                or policy.fixed_frame is not BOX
                or binding.slot not in policy.slots
                or owner in moves
                or (
                    owner not in batch.independent
                    and not any(parent in moves for parent in containers(owner))
                )
                or owner.__cdxml_has_children__()
            ):
                return False
        edit = GeometryEdit(self.drawing.coords)
        edit.placements = tuple(
            ComponentCoordinate(c.owner, c.slot, c.value)
            for c in batch.controls
            if c.value is not None or c.slot.explicit(c.owner)
        )
        for scope, delta in moves.items():
            self.axes.before_motion(scope, False, undo)
            edit.transforms[scope] = delta
        self.solver.motion(edit, undo, inherited=tuple(moves))
        return True

    def _inherit(self, command: Motion | MoveTo, undo: ExitStack) -> bool:
        """Project a closed branch by a single local transform."""
        if len(command.targets) != 1 or command.companions:
            return False
        kind = MotionKind.DRAG
        if isinstance(command, Motion):
            if command.degrees:
                kind |= MotionKind.TURN
            if command.factor != 1:
                kind |= MotionKind.SCALE
        scope = command.targets[0]
        if not isinstance(scope, Scope) or not self._closed(
            scope, kind, uniform=isinstance(command, MoveTo)
        ):
            return False
        edit = GeometryEdit(self.drawing.coords)
        selection = self._selection(command.targets, undo)
        if isinstance(command, MoveTo):
            target = command.point(selection)
            if (anchor := selection.pivot()) is None:
                return False
            if anchor == target:
                return True
            motion = Motion(command.targets, delta=target - anchor)
            edit.goal = PositionGoal(command.targets, target, motion.translation())
        else:
            motion = command
        if motion.strokes or not motion.bounded:
            return False
        self.axes.before_motion(scope, kind != MotionKind.DRAG, undo)
        if kind == MotionKind.DRAG:
            edit.transforms[scope] = motion.translation()
        else:
            edit = Composition(selection).transform(motion.transform(selection), inherited=True)
        self.solver.motion(edit, undo, inherited=(scope,))
        return True

    def _project(
        self, request: Request, prior: dict[ControlKey, Field] | None = None
    ) -> Projection:
        """Prepare intrinsic controls and reuse the edit only when its inputs are complete."""
        assert request.writes is not None
        command = request.command
        if isinstance(command, Control):
            return Projection(command, {(command.owner, command.slot): command})
        assert not isinstance(command, Parameter)
        with restore_writer(self, "_prior"):
            self._prior = request.inputs() if prior is None else prior
            selection = self._selection(command.targets)
            if request.point_trial:
                assert isinstance(command, Motion)
                change = command.project_points(selection)
            else:
                change = command.project(selection)
            values: dict[ControlKey, Field] = {
                (item, slot): Control(item, slot, change.controls.value(item, slot))
                for item, slot in request.writes
            }
            return Projection(None if request.point_trial else change, values)

    def crossing_read(
        self, bond: Bond, incident: Callable[[Node], Iterable[Bond]], original: Iterable[Bond]
    ) -> MutationRead:
        """A moving stroke can enter a stationary one before an XML edge exists."""
        host = bond.parent
        if not self.schedule or not isinstance(host, (Fragment, Group)) or len(host.bonds) < 2:
            return MutationRead((bond,))
        with self.published():
            members = crossing_inputs(
                bond,
                self.schedule.moving_vertices,
                incident,
                self.drawing,
                self._project,
                original,
                previews=self.schedule.previews,
                sweep=self.schedule.sweep,
            )
        return MutationRead(tuple(members))

    def _prepare_axes(self, command: Operation, undo: ExitStack) -> bool:
        """A coupled measurement needs the old centers. A vertex can retain its inputs."""
        if not self.poses.unmeasured:
            return False
        targets: tuple[CDXMLElement, ...]
        if isinstance(command, (Control, Parameter)):
            targets = (command.owner,)
            point = (
                isinstance(command, Control)
                and command.slot is POSITION
                and command.value is not None
            )
        else:
            targets = command.targets
            point = isinstance(command, (MoveTo, Motion)) and (
                isinstance(command, MoveTo) or not command.degrees and command.factor == 1
            )
        if not isinstance(command, Parameter) and command.companions:
            targets = (*targets, *command.companions)
            point = False
        if point and self.axes.preserve_points(targets, self.schedule.independent_points, undo):
            return True
        self.axes.before_edit(targets, undo)
        return False

    def _finish(self, request: Request | Joint, undo: ExitStack) -> None:
        if isinstance(request, Joint):
            self._joint(request, undo)
            return
        if (
            request.projection is None
            or request.projection.edit is None
            or not request.projection.reusable(joint=False)
        ):
            self.apply(request.command, undo)
            return
        prepared = request.projection.edit
        self._prepare_axes(request.command, undo)
        if isinstance(prepared, Control):
            self.solver.assign(prepared, undo)
        else:
            if self.schedule.predates_batch(request):
                # Projection through a hierarchy can rebase controls and add
                # companion motions. Leave the parent's staged edit intact.
                trial = prepared
                prepared = replace(
                    trial,
                    transforms=trial.transforms.copy(),
                    caption_moves=trial.caption_moves.copy(),
                    stationary=trial.stationary.copy(),
                )
                prepared.controls = GeometryModel(source=trial.controls)
            self.solver.motion(prepared, undo)

    def _joint(self, step: Joint, undo: ExitStack) -> None:
        """Reuse the component's ordinary projection for each final control."""
        commands = step.commands
        pens = tuple(c for c in commands if isinstance(c, Parameter))
        affected = dict.fromkeys(
            c.owner if isinstance(c, (Control, Parameter)) else c.targets[0] for c in commands
        )
        self.axes.before_edit(tuple(affected), undo)
        if len(commands) == len(pens):
            self.solver.assign_parameters(pens, undo)
            return
        authored = tuple(c for c in commands if isinstance(c, (Control, Parameter)))
        if len(authored) == len(commands):
            self.solver.assign_controls(authored, undo)
            return
        targets = tuple(
            dict.fromkeys(
                c.targets[0]
                for c in commands
                if isinstance(c, (MoveTo, Motion, Endpoint, CurvePoints))
            )
        )
        group = Composition(self._selection(targets, undo))
        group.edit.strokes = pens
        for row, command in zip(step.requests, commands, strict=True):
            if isinstance(command, Parameter):
                continue
            if (
                row.projection
                and row.projection.reusable(joint=True)
                and isinstance(prepared := row.projection.edit, GeometryEdit)
            ):
                for change in prepared.controls.changes():
                    group.edit.controls.propose(change)
                group.edit.transforms.update(prepared.transforms)
            elif isinstance(command, CurvePoints):
                group.set_points(command.points)
            elif isinstance(command, Endpoint):
                controls_for(command.targets[0]).set_endpoint(
                    group, command.head, command.destination
                )
            else:
                self.apply(command, undo, group=group)
        self.solver.motion(group.edit, undo)

    def project_motions(self, batch: MotionBatch, undo: ExitStack) -> None:
        """Resolve the final transform and typed inputs once per affected member."""
        commands, controls = batch.commands, batch.controls
        if not batch.followers and not batch.parameters:
            if len(commands) == 1 and not controls:
                if self._inherit(commands[0], undo):
                    return
            elif self._inherit_drags(batch, undo):
                return
        owners = tuple(dict.fromkeys(owner for command in commands for owner in command.targets))
        self.axes.before_edit((*owners, *batch.independent), undo)
        selection = self._selection(owners, undo)
        if len(commands) == 1:
            edit = commands[0].project(selection)
        else:
            moves: dict[CDXMLElement, Transform] = {}
            resolved: list[Transform] = []
            for index, command in enumerate(commands):
                motion = command.transform(selection)
                if index in batch.parents:
                    motion = resolved[batch.parents[index]].then(motion)
                resolved.append(motion)
                # Physical containment need not match the logical parent, e.g.
                # a level's sibling caption or a charge stored beside its atom.
                for owner in command.targets:
                    moves[owner] = selection.local_motion(owner, motion)
            edit = Composition(selection, include_external_vertices=False).compose(moves)
            edit.strokes = tuple(
                field
                for command in commands
                for target in command.pen_targets
                for field in target.assignments()
            )
        if batch.parameters:
            edit.strokes = (*edit.strokes, *batch.parameters)
            independent_strokes = {
                param.owner
                for param in batch.parameters
                if param.owner in edit.transforms
                and controls_for(param.owner).effect(param.property_id) & Effect.DRAWING
            }
            edit.refit |= frozenset(
                frame for owner in independent_strokes for frame in containers(owner)
            )
        edit.followers = tuple(batch.followers)
        directed = {(c.owner, c.slot) for c in controls}
        for follower in edit.followers:
            for owner in follower.owners:
                follower_host = (
                    owner.parent
                    if isinstance(owner, Text) and isinstance(owner.parent, Node)
                    else owner
                )
                if (follower_host not in edit.transforms and owner not in batch.independent) or (
                    owner,
                    BOX,
                ) in directed:
                    raise MutationError("a gesture must own each finalized placement exactly once")
                directed.add((owner, BOX))
        if batch.independent and batch.parameters:
            # An independent stroke has not inherited a transform. Its
            # directed handles obey the same rule as a field-only batch.
            styled = (
                p
                for p in batch.parameters
                if p.owner in batch.independent and p.owner not in edit.transforms
            )
            handles = self.solver.styled_handles(styled, (c.owner for c in controls))
            directed.update((owner, BOX) for owner in handles)
        edit.fixed = frozenset(directed)
        for control in controls:
            node, point = control.owner, control.value
            host = node.parent if isinstance(node, TextRun) and control.slot is RUN_SIZE else node
            if (host not in edit.transforms and node not in batch.independent) or (
                host is not node and not isinstance(host, Text)
            ):
                raise MutationError("a control cannot leave the selected gesture")
            # Only a planar anchor redirects the vertex and its attached
            # labels. A companion spatial point has its own depth control.
            if (
                not isinstance(node, Node)
                or control.slot is not POSITION
                or node not in edit.transforms
            ):
                edit.controls.propose(ComponentCoordinate(node, control.slot, point, edit.controls))
                continue
            assert isinstance(point, Point2D)
            if edit.controls.anchor(node) != point:
                start = edit.before.anchor(node)
                if start is None:
                    raise MutationError("a moving vertex needs a prior anchor")
                # A separately resized vertex no longer follows the fragment's
                # rigid motion. Its own final move drives all attached marks.
                move = edit.transforms[node]
                edit.transforms[node] = Transform(
                    Vec.of(start), Vec.of(point), move.degrees, move.factor
                )
                edit.controls.set(node, POSITION, point)
        if self.poses.unmeasured:
            self.axes.before_edit(edit.transforms, undo)
        self.solver.motion(edit, undo)

    def project_parts(
        self,
        slot: Binding,
        assignments: tuple[tuple[CDXMLElement, CoordinateValue], ...],
        undo: ExitStack,
    ) -> None:
        """One geometry pass for the related parts of a single logical component."""
        owners = tuple(item for item, _ in assignments)
        target = GeometryModel()
        moves: list[MoveTo] = []
        parent = owners[0].parent
        for owner, value in assignments:
            part = controls_for(owner).part_target(slot, value)
            if part is None or parent is None or owner.parent is not parent:
                raise MutationError(f"invalid {slot.name} assignment to a composite component")
            if isinstance(part, Vec):
                moves.append(MoveTo((owner,), part))
            else:
                target.propose(part)
        self.axes.before_edit(owners, undo)
        if moves:
            if len(moves) != len(owners):
                raise MutationError("a composite assignment needs a single kind of target")
            group = Composition(self._selection(owners, undo))
            for command in moves:
                self.apply(command, undo, group=group)
            self.solver.motion(group.edit, undo)
        elif next(iter(target), None) is not None:
            self.solver.project(target, (), undo, shared_effect=True)

    def apply(
        self,
        command: Operation,
        undo: ExitStack,
        *,
        stage: Request | None = None,
        series: Operation | None = None,
        group: Composition | None = None,
    ) -> None:
        if group is not None:
            assert isinstance(command, (MoveTo, Motion)) and len(command.targets) == 1
            if isinstance(command, Motion):
                group.visit(command.targets[0], command.transform(group.selection))
            else:
                controls_for(command.targets[0]).place(group, command.point(group.selection))
            return
        if stage is not None:
            trial = stage if series is None else replace(stage, command=series, previous={})
            result = self._project(trial)
            result.has_predecessor = bool(stage.previous)
            result.series = series
            self.schedule.stage(stage, result)
            return
        if isinstance(command, (Control, Parameter)):
            if isinstance(command.owner, CDXMLRoot) and command.property_id != BOX.property_id:
                effect = controls_for(command.owner).effect(command.property_id)
                self.axes.before_edit(DEFAULT_CONSUMERS.members(command.owner, effect), undo)
            else:
                self._prepare_axes(command, undo)
            self.solver.assign(command, undo)
            return
        if isinstance(command, MoveTo) and command.basis is PositionBasis.PARENT:
            if parent := ParentReference.of(command.targets).axes:
                self.axes.resolve(parent, undo)
        if isinstance(command, (Motion, MoveTo)) and self._inherit(command, undo):
            return
        deferred = self._prepare_axes(command, undo)
        edit = command.project(self._selection(command.targets, undo))
        if self.poses.unmeasured and not deferred:
            self.axes.before_edit(edit.transforms, undo)
        self.solver.motion(edit, undo)

    def _rollback(self, batch: list[Request]) -> None:
        """Only undoing an exact suffix restores a previously published state.

        A read may have committed a later, independent operation already. Its
        combination with a rejected predecessor has no previous revision.
        """
        version = self.version
        for request in reversed(batch):
            if request.order != version or request.before is None:
                self.advance()
                return
            version = request.before
        self.version = version

    def resolve(
        self, owner: Query | MutationRead = None, *, transaction: ExitStack | None = None
    ) -> None:
        """Resolve each ordered operation once, including intermediate pivots."""
        if not self.pending:
            return
        # Dependency discovery must also see committed inputs. A newly queued
        # handle cannot make itself independent of the slot it is replacing.
        with self.published():
            selection = self.schedule.take(owner)
        batch = selection.requests
        if not batch:
            return
        step: Request | Joint | tuple[Parameter, ...] | None = None
        try:
            with (
                savepoint(transaction) as undo,
                self.published(),
                self.state.tracking(undo),
                self.drawing.tracking(undo),
            ):
                # The eligibility proof can inspect existing frame measurements.
                # Give it the same isolation and rollback as the actual solve.
                work = self.schedule.work(
                    selection, self.solver.fixed_frame, native=self.solver.native_metadata
                )
                if transaction is not None:
                    if not selection.defer_followers:
                        self.schedule.release(batch)
                    undo.callback(self._rollback, batch)
                if selection.defer_followers:
                    for request in work.requests:
                        step = request
                        self.apply(
                            request.command, undo, stage=request, series=work.trials.get(request)
                        )
                else:
                    for step in work.steps():
                        if isinstance(step, (Request, Joint)):
                            first = step.requests[0] if isinstance(step, Joint) else step
                            # Earlier native commands still own their frames
                            # and references, even inside a canvas commit.
                            metadata = (
                                self.solver.metadata_owner(native=True)
                                if self.schedule.predates_batch(first)
                                else nullcontext()
                            )
                            with self.schedule.publishing(first), metadata:
                                self._finish(step, undo)
                        else:
                            self.axes.before_edit(tuple(dict.fromkeys(c.owner for c in step)), undo)
                            self.solver.assign_parameters(step, undo)
                step = None
        except BaseException as exc:
            if transaction is None:
                with self.published():
                    rejected = self.schedule.rejected(batch, step)
                self.schedule.release(rejected)
                self._rollback(rejected)
            elif selection.defer_followers:
                self.schedule.release(batch)
            if isinstance(exc, MutationError) or not isinstance(exc, Exception):
                raise
            raise MutationError("geometry solve failed; logical edits rolled back") from exc
        if transaction is None and not selection.defer_followers:
            self.schedule.release(batch)
