"""Compile logical inputs to typed native targets and ordered dependent actions."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import astuple, dataclass, replace
from enum import IntFlag
from functools import partial
from types import MappingProxyType
from typing import Generic, TypeAlias, TypeVar, cast

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import (
    BOX,
    POSITION,
    RUN_SIZE,
    Binding,
    Coordinate,
    CoordinateValue,
    binding_for,
)
from cdxml_om.geometry.coordinates.state import Control as NativeControl
from cdxml_om.geometry.coordinates.state import Parameter
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations.context import FollowerTarget
from cdxml_om.geometry.operations.gestures import MotionBatch

from ..changes import Change, Control
from ..coordinates import Space
from ..observations import InputPlan, PlacementPlan
from ..solve import Delta
from .context import Projection
from .dependencies import AXES, MARKERS, NONE, SELF, Dependencies, Ports, Property, Relation, ports
from .frames import TurnFrame

S = TypeVar("S", bound=Space)
C = TypeVar("C", bound=CoordinateValue)
T = TypeVar("T", bound=Space, contravariant=True)
Handler: TypeAlias = Callable[[S, Projection, Delta], None]
Calculate: TypeAlias = Callable[[S, Projection, Delta], Mapping[str, object]]
MotionControls: TypeAlias = Callable[[S, Projection, Delta], tuple[NativeControl, ...]]
Follow: TypeAlias = Callable[[S, Projection, Delta], FollowerTarget | None]
_LOCAL_READS = frozenset((Relation.SELF, Relation.LABELS, Relation.RESOURCES))
_JOURNAL = MARKERS | ports(Relation.LINKS)


class Motion(IntFlag):
    """World changes that need work beyond the enclosing transform."""

    NONE = 0
    TURN = 1
    SCALE = 2
    BOTH = TURN | SCALE


@dataclass(frozen=True, slots=True)
class Rule(Generic[T]):
    handler: Handler[T] | Calculate[T]
    inputs: frozenset[Control]
    motion: Motion
    dependencies: Dependencies
    outputs: Mapping[str, str]
    part: Binding | None = None
    assignment: bool = False
    placement: Callable[[T], bool] | None = None
    placement_motion: bool | Callable[[T, Delta], bool] = False
    turn_frame: TurnFrame[T] | None = None
    refit: frozenset[Control] = frozenset()
    motion_controls: MotionControls[T] | None = None
    follow: Follow[T] | None = None
    when: Callable[[T, Delta], bool] | None = None
    barrier_inputs: frozenset[Control] | None = None

    def __post_init__(self) -> None:
        if frame := self.turn_frame:
            slots = frozenset(slot.property_id for slot in frame.slots)
            outputs = self.dependencies.writes.fields
            if not self.placement or not slots or not slots <= outputs:
                raise TypeError("a frame must declare its placement inputs")
            if frame.recover is None and slots != outputs:
                raise TypeError("a promoted frame must declare its full placement")
            if frame.recover and BOX.property_id not in outputs:
                raise TypeError("a measured frame must own its bounding box")
        if self.barrier_inputs is not None:
            if self.outputs or self.part or self.follow or not self.barrier_inputs <= self.inputs:
                raise TypeError("a field barrier must name the action's own inputs")
            if self.dependencies.effects & Effect.TOPOLOGY and self.barrier_inputs != self.inputs:
                raise TypeError("structural inputs must finish the preceding field batch")
        if self.motion_controls is not None and self.part not in (POSITION, RUN_SIZE):
            raise TypeError("a motion needs declared point or run-size targets")
        if self.assignment:
            writes = self.dependencies.writes
            if writes.relations or writes.members or self.dependencies.prior.fields:
                raise TypeError("a direct assignment cannot own members or depend on old fields")
        if self.placement_motion and self.placement is None:
            raise TypeError("motion replacement requires an absolute placement")
        if self.placement is not None and not self.outputs:
            raise TypeError("an absolute placement must supply a joint field target")
        if not self.inputs and not self.motion and self.placement is None:
            raise TypeError("a rule needs an input or a motion")
        if self.outputs and frozenset(self.outputs.values()) != self.dependencies.writes.fields:
            raise TypeError("field outputs must match the projection contract")
        if self.part and self.part.property_id not in self.dependencies.writes.fields:
            raise TypeError("undeclared part output")

    @property
    def paint_only(self) -> bool:
        return not self.dependencies.effects & ~(Effect.PAINT | Effect.GLYPH_COLOR)

    def needs_prior_projection(self) -> bool:
        """Flush before a nonlocal reader or a structural edit.

        Indexed paint, axis markers and contact tracking can run in order
        after the accepted target. None supplies another mark's geometry.
        """
        deps = self.dependencies
        if self.outputs:
            return not deps.reads.relations <= _LOCAL_READS
        if self.barrier_inputs is not None:
            return bool(self.barrier_inputs)
        if self.paint_only or deps == AXES:
            return False
        return not (
            _JOURNAL.includes(deps.writes)
            and deps.reads.relations <= {Relation.MARKERS, Relation.RAILS, Relation.PARENT}
        )


def on(
    handler: Handler[S],
    *inputs: Control,
    depends: Dependencies,
    motion: Motion = Motion.NONE,
    assignment: bool = False,
    follow: Follow[S] | None = None,
    when: Callable[[S, Delta], bool] | None = None,
    barrier_inputs: frozenset[Control] | None = None,
) -> Rule[S]:
    """A dependent operation, e.g. attach a caption, replace a subtree or extend a graph."""
    return Rule(
        handler,
        frozenset(inputs),
        motion,
        depends,
        MappingProxyType({}),
        assignment=assignment,
        follow=follow,
        when=when,
        barrier_inputs=barrier_inputs,
    )


def distribute(
    project: Callable[[S, Projection, Delta], tuple[tuple[CDXMLElement, C], ...]],
    *inputs: Control,
    writes: Coordinate[C],
    reads: Ports,
    effects: Effect,
    assignment: bool = False,
    in_motion: Callable[[S, Delta], bool] | None = None,
    when: Callable[[S, Delta], bool] | None = None,
) -> Rule[S]:
    """One input supplies the same typed control on a set of bound parts."""
    slot = cast(Binding, writes)

    def targets(item: S, ctx: Projection, delta: Delta) -> tuple[tuple[CDXMLElement, C], ...]:
        with ctx.projecting(NONE):
            assignments = tuple(project(item, ctx, delta))
        for owner, _ in assignments:
            if ctx.logical.get(owner) is not item and owner.parent is not ctx.objects[item]:
                raise ValueError("a projection can only assign parts of its logical owner")
        return assignments

    def controls(item: S, ctx: Projection, delta: Delta) -> tuple[NativeControl, ...]:
        if in_motion is None or not in_motion(item, delta):
            return ()
        return tuple(
            NativeControl(owner, slot, value) for owner, value in targets(item, ctx, delta)
        )

    def apply(item: S, ctx: Projection, delta: Delta) -> None:
        if assignments := targets(item, ctx, delta):
            ctx.doc.__cdxml_project_parts__(slot, assignments)

    dependency = Dependencies(reads, ports(slot), effects)
    return Rule(
        apply,
        frozenset(inputs),
        Motion.NONE,
        dependency,
        MappingProxyType({}),
        slot,
        assignment=assignment,
        motion_controls=controls if in_motion is not None else None,
        when=when,
    )


def derive(
    calculate: Calculate[S],
    *inputs: Control,
    writes: tuple[Property, ...],
    reads: Ports = SELF,
    effects: Effect = Effect.FRAME | Effect.DRAWING,
    motion: Motion = Motion.NONE,
    assignment: bool = False,
    placement: Callable[[S], bool] | None = None,
    placement_motion: bool | Callable[[S, Delta], bool] = False,
    turn_frame: TurnFrame[S] | None = None,
    refit: tuple[Control, ...] = (),
) -> Rule[S]:
    """The same field expression supplies the creation record and subsequent revisions."""
    if not writes:
        raise TypeError("a field rule needs output bindings")
    names = {PROPERTY_METADATA[p.property_id].name: p.property_id for p in writes}
    if len(names) != len(writes):
        raise TypeError("conflicting field names in a projection")
    dependency = Dependencies(reads, ports(*writes), effects, prior=reads)
    return Rule(
        calculate,
        frozenset(inputs),
        motion,
        dependency,
        MappingProxyType(names),
        assignment=assignment,
        placement=placement,
        placement_motion=placement_motion,
        turn_frame=turn_frame,
        refit=frozenset(refit),
    )


@dataclass(frozen=True, slots=True)
class Owned(Generic[T]):
    """An ordered value whose physical parts are constructed by the enclosing item."""

    kind: type[object]
    control: Control
    verify: Callable[[T, Projection, int], None]
    reads: Ports


def _ordered(rules: tuple[Rule[S], ...]) -> tuple[Rule[S], ...]:
    """Compile the order once. Only selected actions are visited during a solve.

    Field expressions read the old state and commit one joint target. Actions
    consume that target and each other's fields, members and relations.
    A reverse edge has to be explicitly identified as a prior-state read
    if the two actions intentionally operate on different revisions.
    """
    fields = tuple(rule for rule in rules if rule.outputs)
    actions = tuple(rule for rule in rules if not rule.outputs)
    incoming: dict[int, set[int]] = {i: set() for i in range(len(actions))}
    for i, first in enumerate(actions):
        a = first.dependencies
        if any(
            # A placement-only expression runs exclusively on a rigid drag.
            (field.inputs or field.motion or Control.POSE in first.inputs)
            and a.prior.intersects(field.dependencies.writes)
            for field in fields
        ):
            raise TypeError("an action cannot read a prior value after the joint field target")
        for j in range(i + 1, len(actions)):
            b = actions[j].dependencies
            if a.precedes(b):
                incoming[j].add(i)
            if b.precedes(a):
                incoming[i].add(j)
    ordered = list(fields)
    while incoming:
        ready = next((i for i, deps in incoming.items() if not deps), None)
        if ready is None:
            names = ", ".join(actions[i].handler.__name__ for i in incoming)
            raise TypeError(f"cyclic native projection dependencies among {names}")
        ordered.append(actions[ready])
        del incoming[ready]
        for deps in incoming.values():
            deps.discard(ready)
    return tuple(ordered)


@dataclass(frozen=True, slots=True)
class Update(Generic[S]):
    controls: frozenset[Control]
    rules: tuple[Rule[S], ...]
    owned: tuple[Owned[S], ...]
    frame_inputs: frozenset[Control]
    boundary: bool
    link_inputs: frozenset[Control]
    _index: Mapping[Control | Motion, int]
    _fields: int
    _placement: int
    _translation: PlacementPlan | None
    _distributed: int
    _follower: int
    _barriers: int
    _conditions: tuple[tuple[int, Callable[[S, Delta], bool]], ...]

    @classmethod
    def compile(
        cls, controls: set[Control], rules: tuple[Rule[S], ...], owned: tuple[Owned[S], ...]
    ) -> Update[S]:
        """One bit per rule keeps order and deduplicates rules with several inputs."""
        rules = _ordered(rules)
        index: dict[Control | Motion, int] = dict.fromkeys(controls, 0)
        index[Motion.TURN] = index[Motion.SCALE] = 0
        fields = placement = distributed = follower = 0
        barriers = 0
        conditions: list[tuple[int, Callable[[S, Delta], bool]]] = []
        translation = None
        frames = {Control.POSE} & controls
        boundary = False
        links: set[Control] = set()
        for i, rule in enumerate(rules):
            bit = 1 << i
            if rule.when is not None:
                conditions.append((bit, rule.when))
            if rule.outputs:
                fields |= bit
            if rule.needs_prior_projection():
                barriers |= bit
            if rule.follow is not None:
                if follower or rule.outputs:
                    raise TypeError("a gesture can replace a single dependent action")
                follower = bit
            if rule.motion_controls is not None:
                if distributed or Control.POSE not in controls:
                    raise TypeError("a motion needs a single set of absolute part controls")
                distributed = bit
            if rule.placement is not None:
                if placement or Control.POSE not in controls:
                    raise TypeError("a placed component needs a single complete position target")
                placement = bit
                # Paint, pen adjustments and joint endpoints must not switch a
                # drag back to incremental offsets. Only a consumer requiring
                # the former position (or a frame transfer) excludes it.
                compatible = controls - {Control.ATTACH}
                for candidate in rules:
                    if candidate is not rule and candidate.dependencies.prior.intersects(
                        rule.dependencies.writes
                    ):
                        compatible.difference_update(candidate.inputs)
                translation = PlacementPlan(
                    frozenset(compatible),
                    cast(Callable[[Space], bool], rule.placement),
                    rule.inputs | rule.refit | {Control.POSE},
                    bool(rule.refit or (rule.turn_frame and not rule.turn_frame.recover)),
                )
            if not rule.inputs <= controls:
                raise TypeError("undeclared triggering control")
            if rule.dependencies.effects & Effect.FRAME:
                frames.update(rule.inputs)
            if Relation.LINKS in rule.dependencies.reads.relations:
                boundary = True
                if rule.dependencies.effects & Effect.ATOM_LABEL:
                    links.update(rule.inputs)
                if rule.dependencies.effects & Effect.TOPOLOGY and Control.LINKS in rule.inputs:
                    links.add(Control.LINKS)
            for control in rule.inputs:
                index[control] |= bit
            for motion in (Motion.TURN, Motion.SCALE):
                if rule.motion & motion:
                    index[motion] |= bit
        return cls(
            frozenset(controls),
            rules,
            owned,
            frozenset(frames),
            boundary,
            frozenset(links),
            MappingProxyType(index),
            fields,
            placement,
            translation,
            distributed,
            follower,
            barriers,
            tuple(conditions),
        )

    def input_plan(self) -> InputPlan:
        """Compile logical query and preview dependencies from the same actions.

        A paint-only write has no geometric dependents. An absolute assignment
        computes its complete output from the new logical inputs.
        """
        contacts = {
            key: frozenset({key})
            for key in self.controls
            if key in self.link_inputs or key in (Control.POSE, Control.ATTACH)
        }
        paint: set[Control] = set()
        for rule in self.rules:
            if Control.LINKS in rule.inputs and rule.dependencies.effects & Effect.TOPOLOGY:
                contacts[Control.LINKS] = rule.inputs
        for key in self.controls:
            mask = self._index[key]
            if mask and all(
                rule.paint_only for i, rule in enumerate(self.rules) if mask & (1 << i)
            ):
                paint.add(key)
        # A replacement is safe only if every operation driven by this input
        # computes its complete target from the final logical value.
        assignments = frozenset(
            key
            for key in self.controls
            if key not in contacts
            and self._index[key]
            and all(rule.assignment for rule in self.rules if key in rule.inputs)
        )
        return InputPlan(
            MappingProxyType(contacts),
            frozenset(paint),
            assignments,
            self._translation,
        )

    def scale_drivers(self, active: Change) -> dict[Control, object]:
        """Inputs whose own target survives a reversal of the draft scale."""
        scaled = self._index[Motion.SCALE] & self._fields
        return {key: old for key, old in active.before.items() if self._index[key] & scaled}

    def scale_fields(self, active: Change | None = None) -> frozenset[str]:
        """Select only scale-driven fields with no outstanding authored input."""
        mask = self._index[Motion.SCALE] & self._fields
        if active:
            for key in active.before:
                mask &= ~self._index[key]
        fields: set[str] = set()
        while mask:
            bit = mask & -mask
            mask ^= bit
            fields.update(self.rules[bit.bit_length() - 1].outputs.values())
        return frozenset(fields)

    def restoration(
        self,
        item: S,
        original: Change | None,
        withdrawn: frozenset[Control],
        *,
        scaled: bool,
        reproject: bool,
    ) -> tuple[frozenset[str], bool]:
        """Return fields no surviving input owns and whether their pose must be rebased."""
        active: Mapping[Control, object] = original.before if original else {}
        removed = 0
        retained = self._index[Motion.SCALE] if scaled else 0
        for key in withdrawn:
            removed |= self._index[key]
            if key in (Control.POSE, Control.ATTACH):
                # Restoring only the primary fields would lose the inverse
                # gesture needed by dependent parts, e.g. arrow captions.
                retained |= self._index[key] & self._placement
        for key in active:
            retained |= self._index[key]
        if reproject and self._placement:
            rule = self.rules[self._placement.bit_length() - 1]
            if rule.turn_frame and self.can_place(item, original):
                retained |= self._placement
        reset = removed & self._fields & ~retained
        fields: set[str] = set()
        if Control.COLOR in withdrawn:
            for rule in self.rules:
                if Control.COLOR in rule.inputs:
                    fields.update(rule.dependencies.writes.fields)
        # A component with a distributed placement (e.g. divider vertices)
        # continues to use its part rules, never the primary object's fields.
        if reset & self._placement:
            rule = self.rules[self._placement.bit_length() - 1]
            if (
                self._distributed
                and self.rules[self._distributed.bit_length() - 1].part is POSITION
                and rule.placement is not None
                and not rule.placement(item)
            ):
                reset &= ~self._placement
        rebase = bool(reset & self._placement)
        while reset:
            bit = reset & -reset
            reset ^= bit
            fields.update(self.rules[bit.bit_length() - 1].outputs.values())
        if rebase and not self.frame_inputs.isdisjoint(active.keys() - {Control.POSE}):
            # A surviving pen or decoration owns the ink envelope. Restore
            # its anchors and leave the frame following the amended ink.
            frame = self.rules[self._placement.bit_length() - 1].turn_frame
            if frame and frame.measured(item):
                fields.discard(BOX.property_id)
        return frozenset(fields), rebase

    def can_place(self, item: Space, change: Change | None) -> bool:
        """A fresh absolute target can replace a staged pose without moving it twice."""
        return self._translation is not None and self._translation.accepts(item, change)

    def places(self, item: S, delta: Delta) -> bool:
        """Compute both ends on one grid, even if an enclosing gesture was required."""
        if not self.can_place(item, delta.change):
            return False
        rule = self.rules[self._placement.bit_length() - 1]
        if delta.draft_placement or not rule.inputs.isdisjoint(delta.change.before):
            return True
        return delta.displacement is not None or bool(delta.angle) or delta.scale != 1

    def replaces_motion(self, item: S, delta: Delta, ctx: Projection) -> bool:
        """Check the joint target also covers the other effects of a gesture."""
        if not (move := delta.displacement):
            return False
        turn_or_scale = bool(move.turn or move.factor != 1)
        if turn_or_scale and item in ctx.decorated:
            # An attached tag has its own oriented baseline and run sizes.
            return False
        covers = self.rules[self._placement.bit_length() - 1].placement_motion
        if callable(covers):
            return covers(item, delta)
        return covers or not turn_or_scale

    def needs_gesture(self, item: S, ctx: Projection) -> bool:
        """Certify an import once, before permitting absolute drag replacements.

        A partial frame or extra precision may have no exact counterpart in
        the field expression. A gesture carries those logical controls intact.
        """
        if not self.can_place(item, None):
            return False
        rule = self.rules[self._placement.bit_length() - 1]
        _, values = self._target(item, ctx, Delta(placement=True), self._placement)
        native = ctx.objects[item]
        with ctx.projecting(NONE, item=item, reads=SELF | rule.dependencies.writes):
            for name, value in values.items():
                if not (slot := binding_for(native, rule.outputs[name])):
                    continue
                prior = slot.read(native)
                if isinstance(value, tuple) and isinstance(prior, (Point2D, Point3D, BoundingBox)):
                    if astuple(prior) != value:
                        return True
                elif prior != value:
                    return True
        return False

    def follows_links(self, delta: Delta) -> bool:
        """Inherited motion and direct changes to labels can affect external contacts."""
        return self.boundary and (
            delta.displacement is not None
            or bool(delta.angle)
            or delta.scale != 1
            or not self.link_inputs.isdisjoint(delta.change.before)
        )

    def retain_frame(self, item: S, ctx: Projection, change: Change) -> None:
        """Bind a partial frame before an assignment can replace its original slots."""
        if not self._placement or ctx.turn_origin is None:
            return
        rule = self.rules[self._placement.bit_length() - 1]
        if rule.turn_frame and not rule.inputs.isdisjoint(change.before):
            rule.turn_frame.anchors(item, ctx, rule.inputs, rule.dependencies.writes)

    def carried_inputs(
        self,
        item: S,
        ctx: Projection,
        delta: Delta,
        *,
        motion: MotionBatch | None = None,
        authored: Change | None = None,
    ) -> tuple[NativeControl, ...]:
        """Supply only the targets owned by this gesture and surviving edits."""
        if not self._placement:
            return ()
        rule = self.rules[self._placement.bit_length() - 1]
        # The projection cursor may already have consumed a resize or endpoint.
        # Its expression still owns the corresponding handles after a later drag.
        project = delta.placement or not rule.inputs.isdisjoint(delta.change.before)
        if (
            not delta.placement
            and authored
            and (item in ctx.relative_only or not self.can_place(item, authored))
        ):
            if not rule.inputs.isdisjoint(authored.before):
                project = True
                delta = replace(delta, change=authored)
        if not delta.placement and (
            rule.refit
            and rule.refit.isdisjoint(delta.change.before)
            and not delta.angle
            and delta.scale == 1
        ):
            # An actual type or size change refits the box in its own action.
            project = True
        # A whole restored frame supersedes a simultaneous field assignment.
        frame = rule.turn_frame
        if frame and ctx.turn_origin:
            held = frame.anchors(
                item,
                ctx,
                rule.inputs,
                rule.dependencies.writes,
                delta,
                absolute=self.can_place(item, None),
            )
            if held:
                return held
        inputs: tuple[NativeControl, ...] = ()
        fields: frozenset[str] = frozenset()
        if project:
            fields, values = self._target(item, ctx, delta, self._placement)
            inputs, settings = ctx.doc.__cdxml_motion_inputs__(ctx.objects[item], fields, values)
            if settings:
                if motion is None or not inputs:
                    return ()
                motion.parameters.extend(settings)
        if (
            not frame
            or not frame.recover
            or frame.paired(item)
            or ctx.turn_origin is None
            or delta.placement
            or item not in ctx.relative_only
        ):
            return inputs
        with ctx.projecting(NONE, item=item, reads=SELF | rule.dependencies.writes | frame.reads):
            held = ctx.turn_origin(item, frame.slots, None, fields)
            if (
                held
                and motion is not None
                and (
                    delta.angle or (delta.scale == 1 and rule.refit.isdisjoint(delta.change.before))
                )
            ):
                if follower := frame.recover(item, ctx, delta):
                    motion.followers.append(follower)
        return inputs + held

    def carried_parameters(
        self, item: S, ctx: Projection, delta: Delta
    ) -> tuple[Parameter, ...] | None:
        """Consume drawing settings only when all are local, typed motion inputs."""
        independent = self._fields & ~self._placement
        if not independent or item in ctx.decorated:
            return None
        mask = self._select(item, delta) & independent
        if not mask or mask & self._barriers:
            return None
        fields, values = self._target(item, ctx, delta, mask)
        if not values:
            return ()
        inputs, parameters = ctx.doc.__cdxml_motion_inputs__(ctx.objects[item], fields, values)
        return None if inputs else parameters

    def motion_controls(self, item: S, ctx: Projection, delta: Delta) -> tuple[NativeControl, ...]:
        """Apply final typed member values during their host gesture."""
        if not self._distributed or item in ctx.decorated:
            return ()
        rule = self.rules[self._distributed.bit_length() - 1]
        if rule.inputs.isdisjoint(delta.change.before):
            return ()
        assert rule.motion_controls is not None
        with ctx.projecting(rule.dependencies.writes, item=item, reads=rule.dependencies.reads):
            return rule.motion_controls(item, ctx, delta)

    def follow(self, item: S, ctx: Projection, delta: Delta) -> FollowerTarget | None:
        """Bind a selected dependent action to the private, final motion geometry."""
        if not self._follower or not self._select(item, delta) & self._follower:
            return None
        target = self._bind_follower(item, ctx, delta)
        if target:
            rule = self.rules[self._follower.bit_length() - 1]
            with ctx.projecting(rule.dependencies.writes, item=item, reads=rule.dependencies.reads):
                ctx.require_follower(item, target)
        return target

    def _bind_follower(self, item: S, ctx: Projection, delta: Delta) -> FollowerTarget | None:
        rule = self.rules[self._follower.bit_length() - 1]
        assert rule.follow is not None
        with ctx.projecting(NONE, item=item, reads=rule.dependencies.reads):
            return rule.follow(item, ctx, delta)

    def _select(self, item: S, delta: Delta) -> int:
        mask = self._placement if delta.placement else 0
        if delta.angle:
            mask |= self._index[Motion.TURN]
        if delta.scale != 1:
            mask |= self._index[Motion.SCALE]
        for control in delta.change.before:
            if control not in self.controls:
                raise TypeError(f"{type(item).__name__} cannot apply {control.name}")
            mask |= self._index[control]
        if delta.carried:
            mask &= ~self._placement
        if delta.parameterized:
            mask &= ~(self._fields & ~self._placement)
        if delta.followed:
            mask &= ~self._follower
        for bit, when in self._conditions:
            if mask & bit and not when(item, delta):
                mask &= ~bit
        return mask & ~self._distributed if delta.positioned else mask

    def _target(
        self,
        item: S,
        ctx: Projection,
        delta: Delta,
        mask: int,
        anchors: tuple[NativeControl, ...] = (),
    ) -> tuple[frozenset[str], dict[str, object]]:
        values: dict[str, object] = {}
        fields: set[str] = set()
        if anchors:
            placement = self.rules[self._placement.bit_length() - 1]
            for anchor in anchors:
                name = anchor.slot.name
                if (
                    anchor.owner is not ctx.objects[item]
                    or placement.outputs.get(name) != anchor.property_id
                ):
                    raise TypeError(f"undeclared anchor {type(item).__name__}.{name}")
                if anchor.value is not None or anchor.slot.explicit(anchor.owner):
                    fields.add(anchor.property_id)
                    values[name] = anchor.value
        restored = ctx.restored.get(item)
        while mask:
            bit = mask & -mask
            mask ^= bit
            rule = self.rules[bit.bit_length() - 1]
            if (
                restored
                and rule.dependencies.writes.fields <= restored
                and not (bit == self._placement and delta.placement)
            ):
                continue
            with ctx.projecting(NONE, item=item, reads=rule.dependencies.reads):
                row = rule.handler(item, ctx, delta)
                # A calculation may return a lazy mapping backed by document reads.
                if row is None:
                    raise TypeError("a field rule must supply a target")
                for name, value in row.items():
                    if name not in rule.outputs:
                        raise TypeError(f"undeclared output {type(item).__name__}.{name}")
                    if name in values and values[name] != value:
                        raise ValueError(f"conflicting targets for {type(item).__name__}.{name}")
                    fields.add(rule.outputs[name])
                    values[name] = value
        return frozenset(fields), values

    def initial(self, item: S, ctx: Projection) -> dict[str, object]:
        return self._target(item, ctx, Delta(initial=True), self._fields)[1]

    def verify(self, item: S, ctx: Projection, change: Change | None = None) -> None:
        for value in self.owned:
            if change is None or value.control in change:
                start = change.start(value.control, 0) if change else 0
                with ctx.projecting(NONE, item=item, reads=value.reads):
                    value.verify(item, ctx, start)

    def __call__(self, item: S, ctx: Projection, delta: Delta) -> None:
        held: tuple[NativeControl, ...] = ()
        if self._placement and ctx.collecting and ctx.turn_origin and not delta.carried:
            rule = self.rules[self._placement.bit_length() - 1]
            if rule.turn_frame:
                held = rule.turn_frame.anchors(
                    item,
                    ctx,
                    rule.inputs,
                    rule.dependencies.writes,
                    delta,
                    absolute=self.can_place(item, None),
                )
                if held:
                    delta = replace(delta, carried=True)
        mask = self._select(item, delta)
        deferred = 0
        if (
            ctx.collecting
            and mask & self._follower
            and (
                delta.replaces_motion
                or (not delta.displacement and not delta.angle and delta.scale == 1)
            )
            and item not in ctx.decorated
            and (follower := self._bind_follower(item, ctx, replace(delta, carried=True)))
        ):
            # An established, non-structural follower can consume an absolute
            # target without constructing a synthetic motion. Remaining actions
            # (for instance retiring an old attachment) see the accepted target.
            rule = self.rules[self._follower.bit_length() - 1]
            with ctx.projecting(rule.dependencies.writes, item=item, reads=rule.dependencies.reads):
                ctx.stage_follower(item, follower)
            # A retained follower also establishes the identity of its parts.
            # Resolve their final controls before publishing the shared target.
            deferred = mask & ~(self._follower | self._fields | self._distributed)
            mask &= self._fields | self._distributed
            delta = replace(delta, followed=True)
        if (
            ctx.collecting
            and self._distributed
            and mask & self._barriers == self._distributed
            and item not in ctx.decorated
        ):
            rule = self.rules[self._distributed.bit_length() - 1]
            assert rule.motion_controls is not None
            with ctx.projecting(rule.dependencies.writes, item=item, reads=rule.dependencies.reads):
                if ctx.stage_parts(item, rule.motion_controls(item, ctx, delta)) or delta.followed:
                    mask &= ~self._distributed
                    delta = replace(delta, positioned=True)
        local = not self._blocked(mask, delta)
        if not local:
            ctx.flush_fields()
        selected = mask & self._fields
        if selected or held:
            fields, values = self._target(item, ctx, delta, selected, held)
            if values:
                ctx.project_fields(item, fields, values, local=local)
        actions = deferred | (mask & ~self._fields)
        if actions or self.owned:
            ctx.after_fields(partial(self._actions, item, ctx, delta, actions))

    def _blocked(self, mask: int, delta: Delta) -> bool:
        """A gesture can share a handler with a structural membership change."""
        pending = mask & self._barriers
        while pending:
            bit = pending & -pending
            inputs = self.rules[bit.bit_length() - 1].barrier_inputs
            if inputs is None or not inputs.isdisjoint(delta.change.before):
                return True
            pending ^= bit
        return False

    def _actions(self, item: S, ctx: Projection, delta: Delta, mask: int) -> None:
        while mask:
            bit = mask & -mask
            mask ^= bit
            rule = self.rules[bit.bit_length() - 1]
            with ctx.projecting(rule.dependencies.writes, item=item, reads=rule.dependencies.reads):
                rule.handler(item, ctx, delta)
        self.verify(item, ctx, delta.change)
