"""Evaluate a candidate, check its anchor and publish only the accepted pass."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from itertools import chain

from cdxml_om._generated.models import Node
from cdxml_om.core.errors import MutationError
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import ComponentCoordinate, GeometryModel, Role
from cdxml_om.geometry.coordinates.bindings import BOX, RUN_SIZE
from cdxml_om.geometry.coordinates.state import (
    Assignment,
    ComponentState,
    Control,
    Parameter,
    Placement,
    Source,
)
from cdxml_om.geometry.operations import GeometryEdit
from cdxml_om.geometry.operations.context import (
    FollowerTarget,
    GeometrySource,
    Relabel,
    RetainedRuns,
)
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.markers import (
    InferredFrame,
    NewMarker,
    moved_axes,
    moved_pose,
)
from cdxml_om.geometry.operations.poses import Pose
from cdxml_om.geometry.operations.relations import Reconnection
from cdxml_om.geometry.operations.transform import midpoint
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.page.measure import Container, extent
from cdxml_om.geometry.visibility import Scope

from ..plan import INCOMPLETE, Layout
from ..scene import FrameOrigin, Key, Rule, Scene
from .edits import on_control, on_field, on_parameters
from .frames import FramePass
from .motions import inherited_motion, on_geometry
from .position import compensate, residual
from .reflow import Reflow
from .solution import Explicit, Solution


@dataclass(frozen=True, slots=True)
class _Candidate:
    """A reflow and the local frames it will use if accepted."""

    request: Reflow | None
    edit: GeometryEdit | None = None
    poses: dict[Scope, Pose] = field(default_factory=dict[Scope, Pose])
    inherited: tuple[Scope, ...] = ()
    markers: tuple[Parameter | NewMarker, ...] = ()
    frames: tuple[InferredFrame, ...] = ()

    def measure(self, scene: Scene) -> tuple[Layout | None, FramePass]:
        references = FramePass(scene.origins, scene.poses, self.poses)
        result = self.request(references) if self.request is not None else None
        return result, references


@dataclass(slots=True)
class Solver:
    """Solve one edit inside the caller's rollback scope.

    The scheduler supplies point independence. It retains ownership of the
    command queue. The solver sees only the selected edit and published inputs.
    """

    scene: Scene
    state: ComponentState
    drawing: Drawing
    independent: Callable[[CDXMLElement], bool]
    placement: Callable[[CDXMLElement, Key, Rule], Placement]
    proposed: dict[tuple[CDXMLElement, str], Parameter] | None = field(default=None, init=False)
    create_markers: Callable[[tuple[NewMarker, ...], ExitStack], None] | None = None
    apply_relabels: Callable[[tuple[Relabel | RetainedRuns, ...], ExitStack], None] | None = None
    capture_frames: Callable[[Iterable[CDXMLElement]], tuple[InferredFrame, ...]] | None = None
    project_links: Callable[[set[Node], Reconnection | None, ExitStack], None] | None = None
    _native_metadata: bool = field(default=True, init=False)

    @property
    def native_metadata(self) -> bool:
        """The native editor owns markers, linked profile captions and crossings."""
        return self._native_metadata

    @contextmanager
    def metadata_owner(self, *, native: bool) -> Generator[None, None, None]:
        """Delegate those records to a canvas projection for exactly one scope.

        Physical companions such as charge symbols and replacement arrow shafts
        remain part of the same geometric motion in either mode.
        """
        with restore_writer(self, "_native_metadata"):
            self._native_metadata = native
            yield

    def fixed_frame(self, owner: Container) -> bool:
        """A manual frame fits every revision against the same saved rectangle.

        A tight frame transports signed edge residuals instead. An intermediate
        collapse or loss of ink can change those residuals irreversibly.
        """
        if owner in self.scene.origins:
            return True
        try:
            if saved := self.drawing.coords.box(owner):
                ink = extent(owner, self.drawing)
                if ink is not None:
                    return not FrameOrigin(
                        saved, ink, self.drawing.style(owner).line_width
                    ).follows_ink
        except INCOMPLETE:
            # Leave incomplete drawings to the ordered repair path.
            pass
        return False

    def parameter(self, owner: CDXMLElement, key: str) -> Parameter | None:
        """The candidate's pen settings are private to its measurement pass."""
        return self.proposed.get((owner, key)) if self.proposed is not None else None

    def assign_parameters(self, commands: tuple[Parameter, ...], undo: ExitStack) -> None:
        """Apply an ordered run of compatible local pen settings."""
        if request := on_parameters(self.drawing, commands):
            frames = self._frames(command.owner for command in commands)
            self._solve(_Candidate(request, frames=frames), undo, explicit=commands)
            return
        for command in commands:
            self.assign(command, undo)

    @contextmanager
    def _parameter(self, change: Explicit | None) -> Generator[None, None, None]:
        """Expose a candidate style only while measuring or binding the new result."""
        if not isinstance(change, (tuple, Parameter)):
            yield
            return
        with restore_writer(self, "proposed"):
            if isinstance(change, tuple):
                self.proposed = {
                    (item.owner, item.property_id): item
                    for item in change
                    if isinstance(item, Parameter)
                }
            else:
                self.proposed = {(change.owner, change.property_id): change}
            yield

    def styled_handles(
        self,
        parameters: Iterable[Parameter],
        placed: Iterable[CDXMLElement],
    ) -> Iterable[CDXMLElement]:
        """Keep directed boxes exact when only their ink changes in this pass."""
        styled = {parameter.owner for parameter in parameters}
        if styled:
            for owner in styled.difference(placed):
                if (
                    isinstance(owner, BOX.owners)
                    and self.drawing.coords.role(owner) is Role.HANDLES
                ):
                    yield owner

    def project(
        self,
        target: GeometryModel,
        parameters: tuple[Parameter, ...],
        undo: ExitStack,
        *,
        shared_effect: bool = False,
        joint: bool = False,
        followers: tuple[FollowerTarget, ...] = (),
    ) -> None:
        """Solve all handles of one logical target against the same prior view.

        For directed rectangles the box and both axes are one input. Reading
        an intermediate axis as a complete frame would introduce a false move.
        """
        edit = GeometryEdit(self.drawing.coords)
        edit.controls = target
        changes = tuple(target)
        if joint or followers:
            # One explicit rectangle must not disable a sibling arrow's frame
            # follower. A pen-only sibling also contributes ink to the refit.
            fixed = {c.owner for c in changes if c.slot is BOX}
            fixed.update(owner for follower in followers for owner in follower.owners)
            fixed.update(self.styled_handles(parameters, (c.owner for c in changes)))
            edit.fixed = frozenset((owner, BOX) for owner in fixed) | frozenset(
                (c.owner, c.slot) for c in changes if c.slot is RUN_SIZE
            )
            edit.strokes = parameters
            edit.followers = followers
            combined = on_geometry(edit, self.drawing, independent=self.independent)
            self._relabel(edit, combined, undo)
            self._solve(_Candidate(combined, edit), undo, explicit=(*changes, *parameters))
            return
        if not changes:
            first = parameters[0]
            self._solve(
                _Candidate(on_field(first.owner, first.property_id)), undo, explicit=parameters
            )
            return
        box = next((change for change in changes if change.slot is BOX), None)
        if shared_effect:
            # Sibling parts have declared a common measurement owner and binding.
            flow = on_field(changes[0].owner, changes[0].property_id)
            request = replace(flow, controls=target) if flow is not None else None
        else:
            request = on_geometry(edit, self.drawing, explicit=box, independent=self.independent)
        self._solve(_Candidate(request, edit), undo, explicit=(*changes, *parameters))

    def assign_controls(self, authored: tuple[Assignment, ...], undo: ExitStack) -> None:
        """Publish authored coordinates and pens in the original field order."""
        commands = tuple(c for c in authored if isinstance(c, Control))
        pens = tuple(c for c in authored if isinstance(c, Parameter))
        edit = GeometryEdit(self.drawing.coords, strokes=pens)
        for command in commands:
            edit.controls.propose(ComponentCoordinate(command.owner, command.slot, command.value))
        first = commands[0]
        request = on_geometry(
            edit,
            self.drawing,
            explicit=ComponentCoordinate(first.owner, first.slot, first.value),
            independent=self.independent,
        )
        frames = self._frames(c.owner for c in authored)
        self._solve(_Candidate(request, edit, frames=frames), undo, explicit=authored)

    def assign(self, command: Assignment, undo: ExitStack) -> None:
        if isinstance(command, Parameter):
            request = on_field(command.owner, command.property_id)
        else:
            request = on_control(
                command.owner,
                command.slot,
                command.value,
                companions=command.companions,
                independent=self.independent,
            )
        owners = (
            (command.owner, *command.companions)
            if isinstance(command, Control)
            else (command.owner,)
        )
        frames = self._frames(owners) if request and request.geometry_affected else ()
        self._solve(_Candidate(request, frames=frames), undo, explicit=command)

    def _frames(self, owners: Iterable[CDXMLElement]) -> tuple[InferredFrame, ...]:
        if not self.native_metadata or self.capture_frames is None:
            return ()
        return self.capture_frames(owners)

    def reflow(
        self, request: Reflow, undo: ExitStack, *, frames: tuple[InferredFrame, ...] = ()
    ) -> None:
        """Complete a measurement started before a membership or reference edit."""
        self._solve(_Candidate(request), undo)
        if frames:
            # The membership change has reached the tree, but its previous drawing
            # remains available until the enclosing change notification.
            with self.state.tracking(undo):
                self._publish_frames(frames, Layout(), None, undo)

    def _motion(self, edit: GeometryEdit, inherited: tuple[Scope, ...]) -> _Candidate:
        if inherited:
            poses = self.scene.poses.prepare(edit, self.drawing, deferred=True)
            request = inherited_motion(
                {scope: edit.transforms[scope] for scope in inherited},
                self.drawing,
                self.scene.trial(poses),
                verify=edit.goal is not None,
                placements=edit.placements,
            )
        else:
            poses = self.scene.prepare(edit, self.drawing)
            request = None
            # A pivot can stay stationary while its explicitly attached artwork
            # rotates. The companion projection must participate even then.
            if edit.transforms or edit.owners() or poses or edit.goal is not None:
                request = on_geometry(
                    edit,
                    self.drawing,
                    independent=self.independent,
                    native_metadata=self.native_metadata,
                )
        frames = self._frames(chain(edit.selected, edit.transforms))
        markers = (
            (*moved_axes(edit, self.drawing, frames), *moved_pose(edit))
            if self.native_metadata
            else ()
        )
        return _Candidate(request, edit, poses, inherited, markers, frames)

    def _relabel(self, edit: GeometryEdit, request: Reflow | None, undo: ExitStack) -> None:
        """Replace glyphs only after capturing the prior frames and contacts."""
        if not edit.followers:
            return
        relabels = tuple(
            row
            for target in edit.followers
            if (row := target.relabel) is not None and (isinstance(row, Relabel) or row.changes)
        )
        if relabels:
            if self.apply_relabels is None or request is None:
                raise MutationError("a retained label needs an active editor")
            self.apply_relabels(relabels, undo)

    def motion(
        self, edit: GeometryEdit, undo: ExitStack, *, inherited: tuple[Scope, ...] = ()
    ) -> None:
        poses = self.scene.poses
        if not inherited and poses.inherited:
            self.scene.expand(poses.inherited & edit.transforms.keys(), self.drawing, undo)
        candidate = self._motion(edit, inherited)
        self._relabel(edit, candidate.request, undo)
        if candidate.request is not None or candidate.markers or candidate.frames:
            self._solve(candidate, undo, explicit=edit.strokes or None)
        else:
            # Closed branches travel with their axes. No dependent needs measuring.
            for scope in inherited:
                poses.inherit(scope, candidate.poses[scope], undo)
                self.drawing.moved(scope)

    def _solve(
        self, candidate: _Candidate, undo: ExitStack, *, explicit: Explicit | None = None
    ) -> None:
        with self.state.tracking(undo), self.drawing.tracking(undo):
            self._evaluate(candidate, undo, explicit)

    def _evaluate(self, candidate: _Candidate, undo: ExitStack, explicit: Explicit | None) -> None:
        with self._parameter(explicit):
            result, references = candidate.measure(self.scene)
        edit = candidate.edit
        if edit is not None and (error := residual(edit, result or self.drawing)):
            # Retry against the same inputs, with new references and no effects
            # from the rejected frame measurements.
            edit = compensate(edit, self.drawing, error, inherited=bool(candidate.inherited))
            candidate = self._motion(edit, candidate.inherited)
            result, references = candidate.measure(self.scene)
            if residual(edit, result or self.drawing):
                raise MutationError("position cannot be represented at the measured precision")
        if result is not None:
            references.publish(undo)
            request = candidate.request
            if request and request.created is not None and (frame := result.box(request.created)):
                self.scene.poses.establish(request.created, midpoint(frame), undo)
        if isinstance(explicit, Control) and explicit.slot is BOX:
            owner = explicit.owner
            if isinstance(owner, Container) and (prior := self.scene.origins.pop(owner, None)):
                undo.callback(self.scene.origins.__setitem__, owner, prior)
        self._publish(candidate, result, explicit, undo)
        if candidate.frames:
            self._publish_frames(candidate.frames, self.drawing, candidate.edit, undo)

    def _publish_frames(
        self,
        frames: tuple[InferredFrame, ...],
        view: GeometrySource,
        edit: GeometryEdit | None,
        undo: ExitStack,
    ) -> None:
        for inferred in frames:
            for marker in inferred.changes(view, edit):
                owner, key, rule = self.scene.bind(marker, Source.TRANSFORM, view)
                self.scene.publish(owner, key, rule, undo)
                self.state.install(marker, Source.TRANSFORM, rule.inherited_spelling)

    def _publish(
        self,
        candidate: _Candidate,
        result: Layout | None,
        explicit: Explicit | None,
        undo: ExitStack,
    ) -> None:
        inherited = candidate.inherited
        solution = Solution.collect(candidate.request, result, explicit, candidate.edit, inherited)
        # An accepted frame travels with this exact motion (including any
        # position compensation). Its nonprinting metadata has no ink dependents.
        if candidate.markers:
            additions = tuple(m for m in candidate.markers if isinstance(m, NewMarker))
            if additions and self.create_markers is not None:
                self.create_markers(additions, undo)
            solution.writes.extend(
                (m, Source.TRANSFORM) for m in candidate.markers if isinstance(m, Parameter)
            )
        pinned = [self.placement(*entry) for entry in solution.preserved(self.scene)]
        view = result or self.drawing
        # Sparse targets inside a deferred translation are expressed in the
        # new sheet frame. Bind them in the proposed parent axes exactly once.
        changes = (
            candidate.poses
            if not inherited or (candidate.edit is not None and candidate.edit.placements)
            else None
        )
        with self._parameter(explicit):
            rules = [self.scene.bind(f, src, view, changes) for f, src in solution.writes]
            retained = [self.scene.bind(p.field, p.source, view, changes) for p in pinned]
        if inherited:
            for scope in inherited:
                self.scene.poses.inherit(scope, candidate.poses[scope], undo)
        elif changes:
            self.scene.poses.install(changes, undo)
        for item, key, rule in (*rules, *retained):
            self.scene.publish(item, key, rule, undo)
        for (value, kind), (_, _, rule) in zip(solution.writes, rules, strict=True):
            self.state.install(value, kind, rule.inherited_spelling)
        if not solution.invalidated:
            return
        # Verifying a position can measure a new page. Reuse it if available.
        plan = result.measured_page() if result is not None else None
        if inherited and not solution.drivers and plan is None:
            for scope in inherited:
                self.drawing.moved(scope)
        elif (
            plan is not None
            or candidate.frames
            or not (candidate.request and candidate.request.deferred_points)
        ):
            # Reading an inferred frame may have measured the old ink after an
            # independent point qualified for deferred placement.
            related = result.related_pages() if result is not None else ()
            self.drawing.replace(solution.invalidated, plan, related=related)
        if self.native_metadata and self.project_links is not None:
            nodes = {
                change.owner
                for change, _ in solution.writes
                if isinstance(change.owner, Node)
                and not isinstance(change, Parameter)
                and controls_for(change.owner).moves_atom(change.slot)
            }
            connection = candidate.request.reconnected if candidate.request is not None else None
            if nodes or connection is not None:
                self.project_links(nodes, connection, undo)
