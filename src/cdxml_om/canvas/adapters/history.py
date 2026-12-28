"""Sparse first-write origins for private, typed projections of canvas controls."""

from __future__ import annotations

from collections.abc import Callable, Collection, Generator, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from typing import TypeAlias

from cdxml_om._generated.enums import Justification
from cdxml_om._generated.models import Text, TextRun
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import BOX, Binding
from cdxml_om.geometry.coordinates.state import Control as NativeControl
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.operations.transform import Transform as Motion
from cdxml_om.geometry.primitives import Vec

from ..changes import Change, Control
from ..coordinates import Space, Transform
from ..observations import ProjectionInputs
from ..solve import Displacement
from .context import POINT_DIGITS, CaptionAlignment, Projection, point_motion, points
from .protocol import definitions
from .roles import Hint, Host

_Restore: TypeAlias = Callable[[ExitStack], None]
_Slot: TypeAlias = tuple[CDXMLElement, str | None]
_Entry: TypeAlias = tuple[CDXMLElement, str | None, _Restore]


def _shift(start: Vec, end: Vec) -> Motion:
    move = end - start
    return Motion(destination=Vec(points(move.x), points(move.y)), point_digits=POINT_DIGITS)


@dataclass(frozen=True, slots=True)
class _Turn:
    """First authored controls of a partial frame or a high-precision import."""

    angle: float
    zoom: float
    anchor: Vec
    local: tuple[LocalControl, ...]


@dataclass(slots=True)
class Amendments:
    """Sparse native inverses needed by this particular projection interval."""

    branches: list[Space] = field(default_factory=list[Space])
    refit: set[Space] = field(default_factory=set[Space])
    rescaled: set[Space] = field(default_factory=set[Space])
    fields: dict[Space, frozenset[str]] = field(default_factory=dict[Space, frozenset[str]])
    frame_drivers: dict[Space, bool] = field(default_factory=dict[Space, bool])
    inputs: ProjectionInputs | None = None
    previous: dict[Space, Transform] = field(default_factory=dict[Space, Transform])
    motions: dict[Space, Motion] = field(default_factory=dict[Space, Motion])

    def basis(self, item: Space, ctx: Projection) -> tuple[Transform, Vec, Motion]:
        """Recover the authored frame even when a previous drag moved only a parent.

        A parent translation doesn't visit its descendants. A child first observed
        later sees that offset, which must be removed before composing a turn.
        """
        assert self.inputs is not None
        previous = original = Transform()
        node = item
        while node.parent is not None and node is not item.definition:
            prior = self.previous.get(node, node.local)
            authored = self.inputs.authored(node)
            source = authored.pose if authored and authored.pose else node.local
            previous = prior.compose(previous)
            original = source.compose(original)
            node = node.parent

        def anchor(pose: Transform) -> Vec:
            origin = item.definition.world.apply(pose.origin) if item.definition else pose.origin
            return Vec(*ctx.point(item, origin))

        base = anchor(original)
        return original, base, _shift(base, anchor(previous))

    def motion(self, item: Space, ctx: Projection) -> Motion:
        """Compose surviving gestures parent-first, sharing each prefix across siblings."""
        assert self.inputs is not None
        chain: list[Space] = []
        node = item
        while node not in self.motions and node.parent is not None and node is not item.definition:
            chain.append(node)
            node = node.parent
        result = self.motions.get(node) or Motion()
        for current in reversed(chain):
            authored = self.inputs.authored(current)
            if authored and (step := Displacement.between(current, authored)):
                gesture = point_motion(step, ctx.point(item, step.start), ctx.point(item, step.end))
                result = result.then(gesture.transform())
            self.motions[current] = result
        return result

    def prepare(
        self,
        inputs: ProjectionInputs,
        requests: Mapping[int, Mapping[Space, Change]],
        origins: Origins,
    ) -> Mapping[int, Mapping[Space, Change]]:
        self.inputs = inputs
        amended: dict[int, Mapping[Space, Change]] = {}
        for number, edits in requests.items():
            changes: dict[Space, Change] = {}
            for item, change in edits.items():
                update = definitions[type(item)].update
                if not update.frame_inputs.isdisjoint(change.before):
                    authored = inputs.authored(item)
                    self.frame_drivers[item] = item in inputs.additions or bool(
                        authored and not update.frame_inputs.isdisjoint(authored.before)
                    )
                if original := inputs.baseline(item, change):
                    changes[item] = original
                    self.branches.append(item)
                if inputs.rescaled(item, change):
                    self.rescaled.add(item)
                if withdrawn := inputs.withdrawn(item, change):
                    active = inputs.authored(item)
                    fields, rebase = update.restoration(
                        item,
                        active,
                        withdrawn,
                        scaled=inputs.scaled(item),
                        reproject=inputs.transformed(item, pending=True),
                    )
                    if fields:
                        self.fields[item] = fields
                    if rebase and Control.ATTACH not in change:
                        before: dict[Control, object] = dict(change.before)
                        # The inverse supplies position only. Keep the pose notification
                        # for frame annotations and refresh surviving scale inputs.
                        if item in self.rescaled and active:
                            before.update(update.scale_drivers(active))
                        pose = active.pose if active else None
                        if pose is not None:
                            before[Control.POSE] = pose
                        changes[item] = Change(before, pose)
                    pending = changes.get(item, change)
                    if (
                        fields
                        and not pending.pose
                        and update.frame_inputs.isdisjoint(pending.before.keys() - withdrawn)
                    ):
                        self.refit.add(item)
                if (prior := changes.get(item, change).pose) is not None:
                    self.previous[item] = prior
            if changes:
                amended[number] = {**edits, **changes}
        for branch in self.rescaled:
            for owner in origins.affected(branch):
                if owner in inputs.additions or inputs.scaled(owner):
                    continue
                update = definitions[type(owner)].update
                if outputs := update.scale_fields(inputs.authored(owner)):
                    self.fields[owner] = self.fields.get(owner, frozenset()) | outputs
        return {**requests, **amended} if amended else requests


class Origins:
    """The projection owns native inverses. No logical handle retains a native row."""

    def __init__(self) -> None:
        self._entries: dict[Space, dict[_Slot, _Restore]] = {}
        self._branches: dict[Space, dict[Space, None]] = {}
        self._markers: dict[tuple[Host, Hint], str | None] = {}
        self._frame_users: dict[Host, set[Space]] = {}
        self._inherited_axes: dict[Space, set[Host]] = {}
        self._turns: dict[Space, _Turn] = {}
        self._own_palette: bool | None = None
        self._colors: dict[CDXMLElement, int | None] = {}
        self._alignments: dict[Text, tuple[CaptionAlignment, Justification | None]] = {}
        self._inherited: set[TextRun] = set()

    @property
    def retained(self) -> Collection[Space]:
        """Frames whose imported anchors also matter during an inherited translation."""
        return self._turns.keys()

    def affected(self, branch: Space) -> Iterator[Space]:
        """A changelist of this branch, independent of its unmodified siblings."""
        yield branch
        yield from self._branches.get(branch, ())

    def _axes(self, ctx: Projection, undo: ExitStack, plan: Amendments) -> None:
        """A draft axis survives until its last geometric driver is withdrawn."""
        withdrawn: set[Host] = set()
        # A gesture rebased to a translation no longer visits children that
        # needed an explicit local frame during an earlier turn or scale.
        for branch in plan.branches:
            withdrawn.update(self._inherited_axes.get(branch, ()))
        for driver, needed in plan.frame_drivers.items():
            item = driver
            while item.parent is not None:
                owner = ctx.objects.get(item)
                item = item.parent
                if not isinstance(owner, Host) or not ctx.relations.created(owner, Hint.AXES):
                    continue
                users = self._frame_users.get(owner)
                if users is None:
                    undo.callback(self._frame_users.pop, owner, None)
                    users = self._frame_users[owner] = set()
                if needed:
                    if driver not in users:
                        undo.callback(users.discard, driver)
                        users.add(driver)
                else:
                    if driver in users:
                        undo.callback(users.add, driver)
                        users.discard(driver)
                    withdrawn.add(owner)
        for owner in withdrawn | ctx.relations.inherited_axes:
            if self._frame_users.get(owner):
                continue
            # A carried turn can also require the local origin of a child
            # which has never had a direct edit of its own.
            source = ctx.logical.get(owner)
            if not isinstance(source, Space) or plan.inputs is None:
                continue
            frame = source.parent
            while frame is not None:
                active = plan.inputs.authored(frame)
                if (
                    active
                    and active.pose
                    and (
                        active.pose.angle != frame.local.angle
                        or not active.pose.same_zoom(frame.local)
                    )
                ):
                    retained = self._inherited_axes.get(frame)
                    if retained is None:
                        undo.callback(self._inherited_axes.pop, frame, None)
                        retained = self._inherited_axes[frame] = set()
                    if owner not in retained:
                        undo.callback(retained.discard, owner)
                        retained.add(owner)
                    break
                frame = frame.parent
            else:
                ctx.relations.release_axes(owner)

    def _reset(self, ctx: Projection, plan: Amendments) -> Iterator[_Entry]:
        visited: set[Space] = set()
        for item in plan.branches:
            for child in self.affected(item):
                if child in visited:
                    continue
                visited.add(child)
                if row := self._entries.get(child):
                    for (native, key), reset in row.items():
                        yield native, key, reset
        for item, fields in plan.fields.items():
            if item in visited or item not in self._entries:
                continue
            primary = ctx.objects[item]
            for key in fields:
                if restore := self._entries[item].get((primary, key)):
                    yield primary, key, restore

    @contextmanager
    def tracking(
        self, ctx: Projection, undo: ExitStack, plan: Amendments
    ) -> Generator[None, None, None]:
        def turn_origin(
            item: Space,
            slots: tuple[Binding, ...],
            drivers: frozenset[Control] | None,
            supplied: frozenset[str],
        ) -> tuple[NativeControl, ...]:
            """Return only the imported slots that the current expression cannot supply."""
            if plan.inputs is None or item in plan.inputs.additions:
                return ()
            owner = ctx.objects[item]
            if (first := self._turns.get(item)) is None:
                values = tuple(slot.read(owner) for slot in slots)
                if values[0] is None:
                    return ()
                source, anchor, shift = plan.basis(item, ctx)
                local = tuple(
                    LocalControl.bind(owner, slot, value, shift)
                    for slot, value in zip(slots, values, strict=True)
                )
                undo.callback(self._turns.pop, item, None)
                self._turns[item] = first = _Turn(source.angle, source.zoom, anchor, local)
                if shift.identity:
                    return ()
            # An explicit resize supersedes the entire partial frame. Fixed anchors
            # instead coexist with a separate endpoint or typography control.
            if drivers is not None and (current := plan.inputs.authored(item)):
                if not drivers.isdisjoint(current.before):
                    return ()
            turn = ctx.angle(item) != first.angle
            changed = turn or ctx.zoom(item) != first.zoom
            # A directed pair owns the complete pose, including both corners.
            # Only an inherited translation leaves the original pair authoritative.
            if drivers and Control.POSE in drivers and changed:
                return ()
            if turn and item not in ctx.relative_only:
                return ()
            pose = (
                plan.motion(item, ctx)
                if changed
                else _shift(first.anchor, Vec(*ctx.point(item, item.world.origin)))
            )
            return tuple(
                NativeControl(owner, slot, control.project(owner, slot, pose))
                for slot, control in zip(slots, first.local, strict=True)
                if slot.property_id not in supplied
                and (not changed or slot is not BOX or item not in ctx.relative_only)
                and (drivers is not None or control.value is not None)
            )

        def retain(owner: CDXMLElement, key: str | None, restore: _Restore) -> None:
            native: CDXMLElement | None = owner
            while native is not None:
                item = ctx.logical.get(native)
                if isinstance(item, Space):
                    if item not in self._entries:
                        undo.callback(self._entries.pop, item, None)
                        self._entries[item] = {}
                        frame = item.parent
                        while frame is not None and frame.parent is not None:
                            if frame not in self._branches:
                                undo.callback(self._branches.pop, frame, None)
                                self._branches[frame] = {}
                            branch = self._branches[frame]
                            undo.callback(branch.pop, item, None)
                            branch[item] = None
                            frame = frame.parent
                    slot = owner, key
                    row = self._entries[item]
                    if slot not in row:
                        undo.callback(row.pop, slot, None)
                        row[slot] = restore
                    return
                native = native.parent

        def original_color(_item: Space, owner: CDXMLElement, value: int | None) -> int | None:
            if owner not in self._colors:
                undo.callback(self._colors.pop, owner, None)
                self._colors[owner] = value
            return self._colors[owner]

        def caption_origin(
            text: Text, previous: CaptionAlignment
        ) -> tuple[CaptionAlignment, Justification | None]:
            if text not in self._alignments:
                undo.callback(self._alignments.pop, text, None)
                self._alignments[text] = (
                    previous,
                    text.justification if text.is_explicit(Text.justification) else None,
                )
            return self._alignments[text]

        def inherited_face(run: TextRun) -> bool:
            if run not in self._inherited and run.face is None:
                undo.callback(self._inherited.discard, run)
                self._inherited.add(run)
            return run in self._inherited

        if self._own_palette is None:
            self._own_palette = ctx.doc.color_table is None
        with (
            restore_writer(ctx, "ink_origin"),
            restore_writer(ctx, "caption_origin"),
            restore_writer(ctx, "inherited_face"),
            restore_writer(ctx, "restored"),
            restore_writer(ctx, "turn_origin"),
            ctx.doc.__cdxml_control_history__(
                undo, self._reset(ctx, plan), retain, {ctx.objects[s] for s in plan.refit}
            ),
            ctx.relations.provisional(self._markers, undo),
        ):
            ctx.restored = plan.fields
            ctx.turn_origin = turn_origin
            ctx.ink_origin = original_color
            ctx.caption_origin = caption_origin
            ctx.inherited_face = inherited_face
            if plan.inputs is not None:
                for item, needed in plan.frame_drivers.items():
                    if needed and item not in self._turns and item in ctx.objects:
                        if active := plan.inputs.authored(item):
                            definitions[type(item)].update.retain_frame(item, ctx, active)
            yield
            self._axes(ctx, undo, plan)
            if self._own_palette:
                ctx.retire_palette(undo)
