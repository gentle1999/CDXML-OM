"""Control reads and writes on an ordered queue of logical operations."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field
from operator import attrgetter
from typing import TypeAlias, TypeVar

from cdxml_om._generated.models import Node, Table
from cdxml_om.core.geometry import Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import POSITION
from cdxml_om.geometry.coordinates.state import (
    Assignment,
    Control,
    ControlKey,
    ControlRead,
    Field,
    Handle,
    Parameter,
)
from cdxml_om.geometry.operations.changes import GeometryEdit
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.controls.dependencies import IndependentInput
from cdxml_om.geometry.operations.gestures import (
    CurvePoints,
    Endpoint,
    Gesture,
    Motion,
    MoveTo,
    PositionBasis,
)
from cdxml_om.geometry.operations.relations import PendingFields
from cdxml_om.geometry.operations.selection import control_inputs
from cdxml_om.geometry.operations.spaces import cell_inputs
from cdxml_om.geometry.operations.transform import point2
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import Scope

Operation: TypeAlias = Assignment | Gesture
_Key = TypeVar("_Key")


def anchor_write(command: Operation) -> tuple[CDXMLElement, Point2D] | None:
    """Find a single candidate anchor. Its adapter must still prove independence."""
    if isinstance(command, Control):
        if (
            not command.companions
            and command.slot is POSITION
            and isinstance(command.value, Point2D)
        ):
            return command.owner, command.value
    elif isinstance(command, MoveTo):
        if (
            len(command.targets) == 1
            and not command.companions
            and command.basis is not PositionBasis.PARENT
        ):
            return command.targets[0], point2(command.destination)
    elif isinstance(command, Endpoint):
        # A molecular endpoint delegates to the same atom placement as MoveTo.
        # A shaft's own 3D endpoint has separate depth and frame semantics.
        keys = outputs(command)
        if keys and keys[0][1] is POSITION:
            return keys[0][0], point2(command.destination)
    return None


@dataclass(slots=True)
class Projection:
    """Typed writes ready for a point query. Followers still run in document order."""

    edit: Control | GeometryEdit | None
    values: dict[ControlKey, Field]
    # A transaction can release the original writer index before publication.
    # A sparse trial from a checkpoint spans the entire series, while an
    # ordinary projection spans only its last step. With no predecessor the
    # same edit can be reused in either publication plan.
    has_predecessor: bool = False
    series: Operation | None = None

    def reusable(self, *, joint: bool) -> bool:
        return not self.has_predecessor or (self.series is not None) == joint


@dataclass(slots=True, eq=False)
class Request:
    order: int
    sheet: Scope | None
    command: Operation
    components: frozenset[CDXMLElement]
    writes: tuple[ControlKey, ...] | None
    # Removing a nonadjacent overwrite can leave no previous revision for
    # the surviving combination of independent edits.
    before: int | None
    followers: frozenset[CDXMLElement] = frozenset()
    parents: tuple[Scope, ...] = ()
    previous: dict[ControlKey, Request] = field(default_factory=dict[ControlKey, "Request"])
    projection: Projection | None = None
    accepts: Callable[[Vec], bool] | None = None
    independent: IndependentInput | None = None

    @property
    def affected(self) -> frozenset[CDXMLElement]:
        """Ordered publication includes placements beyond the intrinsic writers."""
        return self.components | self.followers if self.followers else self.components

    @property
    def point_trial(self) -> bool:
        """Turns and scales also affect ink whose input revision must be preserved."""
        return (
            self.writes is not None
            and isinstance(self.command, Motion)
            and (self.command.degrees != 0 or self.command.factor != 1)
        )

    def pen(self) -> Parameter | None:
        """An authored, component-local pen setting with no control dependency."""
        setting = self.command
        if (
            isinstance(setting, Parameter)
            and setting.value is not None
            and self.writes == ()
            and setting.property_id in controls_for(setting.owner).pen_inputs
        ):
            return setting
        return None

    def replacement(self, command: Operation) -> tuple[ControlKey, Vec, Vec] | None:
        """Two absolute writes of the same kind to exactly one typed point.

        An endpoint preserves depth. A raw 3D assignment supplies its own, so
        changing between those operations must retain the first assignment.
        """
        if not self.writes or len(self.writes) != 1:
            return None
        (key,) = self.writes
        first = self.command
        if isinstance(first, Control) and isinstance(command, Control):
            if (
                (command.owner, command.slot) == key
                and isinstance(first.value, (Point2D, Point3D))
                and isinstance(command.value, (Point2D, Point3D))
            ):
                return key, Vec.of(first.value), Vec.of(command.value)
        elif isinstance(first, Endpoint) and isinstance(command, Endpoint):
            if (
                command.targets == (key[0],)
                and first.targets == command.targets
                and (first.head == command.head)
            ):
                return key, first.destination, command.destination
        return None

    def inputs(self) -> dict[ControlKey, Field]:
        """Only predecessors in this command's revision may supply its inputs."""
        return {
            key: prior.projection.values[key]
            for key, prior in self.previous.items()
            if prior.projection is not None
        }


@dataclass(frozen=True, slots=True)
class Joint:
    """Final point writers sharing a single placement of their dependants."""

    requests: tuple[Request, ...]
    commands: tuple[Operation, ...]

    @classmethod
    def final(cls, rows: list[Request]) -> Joint:
        return cls(tuple(rows), tuple(r.command for r in rows))


@dataclass(slots=True)
class Batch:
    requests: list[Request]
    defer_followers: bool = False

    groups: dict[Request, Joint] = field(default_factory=dict[Request, Joint])
    trials: dict[Request, Operation] = field(default_factory=dict[Request, Operation])

    def steps(self) -> Iterator[Request | Joint | tuple[Parameter, ...]]:
        """Keep the rollback log intact while sharing a safe pen measurement.

        No repeated field, skipped revision, selection change or gesture may
        disappear inside one candidate. The solver still checks for frames
        that need individual measurements.
        """
        index = 0
        while index < len(self.requests):
            request = self.requests[index]
            index += 1
            if combined := self.groups.get(request):
                yield combined
                continue
            if not (first := request.pen()):
                yield request
                continue
            group = {(first.owner, first.property_id): first}
            while index < len(self.requests):
                following = self.requests[index]
                if (
                    following.before != self.requests[index - 1].order
                    or following.components != request.components
                    or not (pen := following.pen())
                    or (pen.owner, pen.property_id) in group
                ):
                    break
                group[pen.owner, pen.property_id] = pen
                index += 1
            yield tuple(group.values()) if len(group) > 1 else request


def outputs(command: Operation) -> tuple[ControlKey, ...] | None:
    """Identify intrinsic writes. Keep aggregate and non-rigid edits as barriers.

    No topology, page measurement or coordinate read is needed to index a write.
    A field can also change derived placements, handled by the enclosing branch.
    """
    if not isinstance(command, Parameter) and command.companions:
        return None
    if isinstance(command, (Control, Parameter)):
        return controls_for(command.owner).assignment_keys(command)
    if isinstance(command, CurvePoints):
        return controls_for(command.targets[0]).control_keys(Handle.CURVE, write=True)
    if isinstance(command, Endpoint):
        key = Handle.HEAD if command.head else Handle.TAIL
        return controls_for(command.targets[0]).control_keys(key, write=True)
    if not isinstance(command, (MoveTo, Motion)):
        return None
    if isinstance(command, Motion) and (
        not command.bounded or command.strokes or command.pen_targets
    ):
        return None
    keys: list[ControlKey] = []
    for owner in command.targets:
        adapter = controls_for(owner)
        if adapter.atom is None or not adapter.point_inputs:
            return None
        keys.extend((owner, key) for key in adapter.point_inputs)
    return tuple(keys)


def molecular_drivers(command: Operation, pending: PendingFields) -> Iterator[Node | Scope | Table]:
    """Find potential vertex motion from the same controls that project the edit."""
    if not isinstance(command, Parameter):
        for companion in command.companions:
            if isinstance(companion, Node):
                yield companion
    if isinstance(command, Control):
        adapter = controls_for(command.owner)
        if adapter.atom is not None and adapter.moves_atom(
            command.slot, pending.get(command.owner, ())
        ):
            yield adapter.atom
    elif isinstance(command, Endpoint):
        for item in command.drivers:
            if isinstance(item, Node):
                yield item
    elif isinstance(command, (Motion, MoveTo)):
        for item in command.targets:
            if isinstance(item, Scope | Table):
                yield item
            elif (vertices := controls_for(item).skeleton()) is not None:
                yield from vertices


def discard_request(
    index: dict[_Key, set[Request]] | dict[_Key, dict[Request, None]],
    key: _Key,
    request: Request,
) -> None:
    """Remove one writer, including a row left half registered by cancellation."""
    row = index.get(key)
    if row is None:
        return
    if isinstance(row, set):
        row.discard(request)
    else:
        row.pop(request, None)
    if not row:
        del index[key]


class ControlHistory:
    """Index each writer by slot. Shared operations join their predecessor chains."""

    def __init__(self) -> None:
        self._writers: dict[ControlKey, dict[Request, None]] = {}
        self._barriers: dict[CDXMLElement, set[Request]] = {}
        self._ordered: dict[CDXMLElement, set[Request]] = {}
        self._point_trials: dict[CDXMLElement, set[Request]] = {}
        self._staged: dict[CDXMLElement, set[Request]] = {}

    def clear(self) -> None:
        self._writers.clear()
        self._barriers.clear()
        self._ordered.clear()
        self._point_trials.clear()
        self._staged.clear()

    def append(self, request: Request, *, restoring: bool = False) -> None:
        keys = request.writes
        reads = keys or ()
        command = request.command
        if not restoring and reads and isinstance(command, (MoveTo, Motion)):
            # The pivot and each local transform use the selection's shared
            # sheet. A later change of cell origin must not change this pivot.
            outer = isinstance(command, MoveTo) and command.basis is PositionBasis.ABSOLUTE
            reads += tuple(cell_inputs(command.targets, outer=outer))
        # A motion can couple several slots. A read through any one of them
        # must see every input to that motion in its original order.
        # An assignment discards the old value but still has a publication
        # predecessor. A different slot of an earlier gesture may need both.
        if not restoring:
            request.previous = {
                key: next(reversed(row)) for key in reads if (row := self._writers.get(key))
            }
        for key in keys or ():
            writers = self._writers.setdefault(key, {})
            writers[request] = None
            if restoring and len(writers) > 1:
                self._writers[key] = dict.fromkeys(sorted(writers, key=attrgetter("order")))
        points = keys and all(key in controls_for(item).point_inputs for item, key in keys)
        for member in request.components:
            if keys is None:
                self._barriers.setdefault(member, set()).add(request)
            elif request.point_trial:
                self._point_trials.setdefault(member, set()).add(request)
                self._ordered.setdefault(member, set()).add(request)
            elif not points:
                self._ordered.setdefault(member, set()).add(request)

    def remove(self, request: Request, *, retain: bool = False) -> None:
        if not retain:
            request.previous.clear()
        for key in request.writes or ():
            discard_request(self._writers, key, request)
        self.unstage(request, keep_projection=True)
        for component in request.components:
            if request.point_trial:
                discard_request(self._point_trials, component, request)
            if request.writes is None:
                discard_request(self._barriers, component, request)
            else:
                discard_request(self._ordered, component, request)

    def coupled(self, branch: CDXMLElement) -> bool:
        return branch in self._barriers

    def stage(self, request: Request, projection: Projection) -> None:
        request.projection = projection
        for member in request.components:
            self._staged.setdefault(member, set()).add(request)

    def unstage(self, request: Request, *, keep_projection: bool = False) -> None:
        if not keep_projection:
            request.projection = None
        for component in request.components:
            discard_request(self._staged, component, request)

    def value(self, key: ControlKey) -> Field | None:
        last = self.latest(key)
        if last is not None and last.projection is not None:
            return last.projection.values[key]
        return None

    def latest(self, key: ControlKey) -> Request | None:
        """Find the most recent pending write without projecting its value."""
        writers = self._writers.get(key)
        return next(reversed(writers)) if writers else None

    def writers(
        self,
        query: ControlRead,
        starts: set[CDXMLElement],
        direct: dict[CDXMLElement, dict[Request, None]],
        independent: Callable[[CDXMLElement], bool],
        *,
        preserve_ink: bool,
        defaults: Collection[Request],
    ) -> Batch | None:
        """Separate the control dataflow from the chronology of dependent ink.

        A read cannot publish an operation ahead of an earlier writer of the
        same slot, or ahead of another operation on a shared, history-sensitive
        measurement. In that case retain just the projected inputs until the
        ordered batch is ready. Repeated reads stop at an already prepared writer.
        """
        if query.measure_bounds and (
            any(not isinstance(item, Node) for item in query.items)
            or preserve_ink
            or defaults
            or any(
                member in self._ordered or member in self._staged or not independent(member)
                for member in starts
            )
        ):
            return None
        if not (keys := control_inputs(query)):
            return None
        if any(member in self._point_trials for member in starts) and any(
            (adapter := controls_for(owner)).atom is None or slot not in adapter.point_inputs
            for owner, slot in keys
        ):
            # A label, pen or attachment still depends on the complete motion.
            return None
        by_owner: dict[CDXMLElement, set[Request]] = {}
        for key in keys:
            if (last := self.latest(key)) is None:
                continue
            (owner,) = last.components
            if owner not in starts:
                return None
            ready = by_owner.setdefault(owner, set())
            pending = direct[owner]
            history = [last]
            while history:
                current = history.pop()
                if current in ready or current not in pending or current.projection:
                    continue
                ready.add(current)
                if not isinstance(current.command, Control):
                    history.extend(current.previous.values())

        selected: set[Request] = set()
        prepared: set[Request] = set()
        defer = preserve_ink
        for member, ready in by_owner.items():
            if not ready:
                continue
            selected.update(ready)
            earlier = self._staged.get(member, set())
            count = len(ready) + len(earlier)
            if defaults and len(direct[member]) > count:
                # A later inherited pen cannot supply an earlier point's ink.
                # Its other consumers need not join this publication either.
                end = max(r.order for r in ready | earlier)
                count += sum(r.order > end and r in direct[member] for r in defaults)
            if len(direct[member]) == count:
                prepared.update(earlier)
            elif earlier or member in self._ordered or not independent(member):
                defer = True
            elif any(
                previous in direct[member] and previous not in ready
                for request in ready
                for previous in request.previous.values()
            ):
                # A direct assignment overwrites its previous input but the
                # previous writer can still contribute to intermediate ink.
                defer = True
        if defer and query.measure_bounds:
            # Page measurements consume published ink, never a point trial.
            return None
        if not defer:
            selected.update(prepared)
        return Batch(sorted(selected, key=lambda r: r.order), defer)
