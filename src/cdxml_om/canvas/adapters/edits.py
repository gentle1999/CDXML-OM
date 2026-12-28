"""Submit compact parent-first control changes to the native layout session."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from cdxml_om._generated.models import Bond
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.gestures import Motion, MotionBatch
from cdxml_om.geometry.operations.pens import PenTarget

from ..changes import Change, Control
from ..coordinates import Space
from ..drawing import Surface
from ..observations import ProjectionInputs
from ..solve import Displacement, solve
from ..structure import Molecule
from .context import Delta, Projection, point_motion
from .dependencies import NONE
from .graph import project_contacts, reconnect
from .graph.captions import update_labels
from .illustrations import sectors
from .illustrations.attachments import update_body_offsets
from .protocol import definitions, drivers, followers, revise


def _pens(ctx: Projection, pending: Mapping[Space, Delta]) -> dict[Space, list[PenTarget]]:
    """Send each stroke to its closest scaling gesture, once at the final zoom."""
    result: dict[Space, list[PenTarget]] = {}
    for item, delta in pending.items():
        spec = definitions[type(item)]
        if delta.replaces_motion and delta.scale_source is item:
            # Its joint field target includes the final pen as well as the frame.
            continue
        if delta.scale_source is not None and spec.pens:
            if (restored := ctx.restored.get(item)) and not spec.update.scale_fields().isdisjoint(
                restored
            ):
                continue
            group = result.setdefault(delta.scale_source, [])
            with ctx.projecting(NONE, item=item, reads=spec.pen_reads):
                for pen in spec.pens(item, ctx):
                    ctx.require_selection(pen.owner)
                    group.append(pen)
    return result


def _gesture(
    ctx: Projection,
    item: Space,
    move: Displacement,
    transfers: Mapping[CDXMLElement, Space],
    *,
    override: bool,
) -> Motion | None:
    start = ctx.point(item, move.start)
    end = ctx.point(item, move.end)
    if not override and start == end and not move.turn and move.factor == 1:
        # Unit conversion can change a local origin without moving the page
        # anchor. An empty selection cannot carry absolute field targets.
        return None
    with ctx.projecting(NONE, item=item, reads=definitions[type(item)].driver_reads):
        targets = tuple(drivers(item, ctx))
        for target in targets:
            ctx.require_selection(target)
    if transfers:
        # Only the destination frame owns an explicitly reparented label.
        targets = tuple(target for target in targets if transfers.get(target, item) is item)
    return point_motion(move, start, end, targets)


def _gestures(
    ctx: Projection,
    pending: dict[Space, Delta],
    transfers: Mapping[CDXMLElement, Space],
    inputs: ProjectionInputs | None,
) -> dict[tuple[Space, Space | None], MotionBatch]:
    """Accumulate nested gestures before any controller is visited or published."""
    # Each call covers one sheet. A condensed fragment owns its own plane,
    # while siblings on the same plane may share frames and molecular contacts.
    planes: dict[Space | None, MotionBatch] = {}
    ancestors: dict[Space, tuple[Space, int] | None] = {}
    direct: dict[Space, int] = {}
    roots: list[Surface] = []
    for item, delta in pending.items():
        # A transferred caption still lives beside the rail in the native
        # group. Displacement.between already includes the destination rail's
        # motion, but starts in the transformed frame of the former parent.
        frame = delta.change.before.get(Control.ATTACH, item.parent)
        assert frame is None or isinstance(frame, Space)
        while frame is not None and frame not in ancestors:
            frame = frame.parent
        parent = ancestors.get(frame) if frame is not None else None
        if parent is not None and parent[0].definition is not item.definition:
            parent = None
        # A zero final transform can be intentional. An independently edited
        # symbol may cancel its atom's implicit motion in this same batch.
        override = Control.OFFSET in delta.change and item.definition in planes
        if (
            (move := delta.displacement)
            and (
                not delta.replaces_motion
                or (parent is not None and (move.turn or move.factor != 1))
            )
            and (gesture := _gesture(ctx, item, move, transfers, override=override))
        ):
            if (batch := planes.get(item.definition)) is None:
                batch = planes[item.definition] = MotionBatch()
            index = direct[item] = len(batch.commands)
            if parent is None:
                root = item
                if isinstance(root, Surface):
                    roots.append(root)
            else:
                root, batch.parents[index] = parent
            batch.commands.append(gesture)
            ancestors[item] = root, index
            if delta.replaces_motion:
                pending[item] = replace(delta, replaces_motion=False)
        else:
            ancestors[item] = parent
    if not planes:
        return {}
    for driver, group in _pens(ctx, pending).items():
        commands = planes[driver.definition].commands
        index = direct[driver]
        commands[index] = replace(
            commands[index], strokes=tuple(p.owner for p in group), pen_targets=tuple(group)
        )
    for item, delta in pending.items():
        if (frame_info := ancestors[item]) is None:
            continue
        root, _ = frame_info
        batch = planes[root.definition]
        update = definitions[type(item)].update
        if item in direct or isinstance(root, Surface):
            combined = replace(delta, carried=True)
            if controls := update.carried_inputs(
                item,
                ctx,
                combined,
                motion=batch,
                authored=inputs.authored(item) if inputs is not None else None,
            ):
                batch.controls.extend(controls)
                delta = combined
            if (parameters := update.carried_parameters(item, ctx, delta)) is not None:
                batch.parameters.extend(parameters)
                delta = replace(delta, parameterized=True)
        if follower := update.follow(item, ctx, delta):
            batch.followers.append(follower)
            batch.parameters.extend(follower.parameters)
            delta = replace(delta, followed=True)
        if parts := update.motion_controls(item, ctx, delta):
            batch.controls.extend(parts)
            delta = replace(delta, positioned=True)
        pending[item] = delta
    if inputs is not None:
        for scope in roots:
            _resnap(ctx, planes[scope.definition], inputs, scope, pending)
    sheet = next(iter(pending)).sheet
    return {(sheet, plane): batch for plane, batch in planes.items()}


def _resnap(
    ctx: Projection,
    batch: MotionBatch,
    inputs: ProjectionInputs,
    root: Space,
    pending: Mapping[Space, Delta],
) -> None:
    """Reproject only earlier absolute targets that move with this frame.

    An untouched member inherits the transform. A member with authored endpoints
    uses the same final rounding grid as a single projection of all gestures.
    """
    for item in inputs.placed(root):
        if item in ctx.decorated:
            continue
        current = pending.get(item)
        if current is not None and (current.placement or current.displacement or current.carried):
            continue
        update = definitions[type(item)].update
        authored = inputs.authored(item)
        inherited = not authored and item not in inputs.additions and not inputs.transformed(item)
        if inherited or item in ctx.relative_only or not update.can_place(item, None):
            target = replace(current or Delta(), carried=True)
            batch.controls.extend(update.carried_inputs(item, ctx, target, authored=authored))
        elif update.can_place(item, authored):
            target = replace(current or Delta(), carried=True, placement=True)
            batch.controls.extend(update.carried_inputs(item, ctx, target))


def _preserve_origins(ctx: Projection, edits: Mapping[Space, Change]) -> None:
    """Follow the ancestor paths of changed geometry, visiting each frame once."""
    visited: set[Space] = set()
    for item, change in edits.items():
        if definitions[type(item)].update.frame_inputs.isdisjoint(change.before):
            continue
        owner: Space | None = item
        while owner is not None and owner not in visited:
            visited.add(owner)
            if anchor := definitions[type(owner)].anchor:
                anchor(owner, ctx)
            owner = owner.parent


class Submission:
    """Resolve forward references after all participating pages have identities."""

    def __init__(self, ctx: Projection, inputs: ProjectionInputs | None = None) -> None:
        self.ctx = ctx
        self.inputs = inputs
        self._network: dict[Space, Delta] = {}
        self._contacts: set[Bond] = set()
        self._added: list[Space] = []
        self._transformed: set[Space] = set()
        self._sectors: set[Space] = set()

    def apply(self, edits: Mapping[Space, Change], *, initial: bool) -> None:
        ctx = self.ctx

        def children(item: Space) -> tuple[Space, ...]:
            if definitions[type(item)].followers is None:
                return ()
            with ctx.projecting(NONE, item=item, reads=NONE):
                return tuple(followers(item))

        pending = solve(
            edits,
            initial=initial,
            materialized=ctx.objects.keys(),
            follows=children,
            provisional=self.inputs.additions if self.inputs else (),
        )
        _preserve_origins(ctx, edits)
        for item, delta in pending.items():
            update = definitions[type(item)].update
            if self.inputs is not None and (delta.angle or delta.scale != 1):
                self.inputs.placement(item)
            if item not in ctx.relative_only and update.places(item, delta):
                # Publish all coordinates, including simultaneous direct assignments,
                # as a single target. Never add an offset to rounded preview values.
                pending[item] = replace(
                    delta, placement=True, replaces_motion=update.replaces_motion(item, delta, ctx)
                )
        transfers = {
            ctx.objects[item]: item
            for item, change in edits.items()
            if Control.ATTACH in change and item in ctx.objects
        }
        motions = _gestures(ctx, pending, transfers, self.inputs)
        if motions:
            self._contacts.update(project_contacts(ctx, pending, motions))
        for item, delta in pending.items():
            if item in ctx.sector_tags and (
                delta.displacement
                or Control.LENGTH in delta.change
                or Control.LINKS in delta.change
            ):
                self._sectors.add(item)
            if item in ctx.body_tags and (move := delta.displacement):
                if move.turn or move.factor != 1:
                    self._transformed.add(item)
        start = ctx.stage
        with ctx.component_fields(motions):
            for item, delta in pending.items():
                revise(item, ctx, delta)
                if definitions[type(item)].update.follows_links(delta):
                    self._network[item] = delta
        # Sheet headers can predate the first request for their contents.
        if initial:
            self._added.extend(pending)
        self._added.extend(
            item for item in ctx.added_since(start) if isinstance(item, (Surface, Molecule))
        )

    def finish(self) -> None:
        if self._added or self._network or self.ctx.moved:
            reconnect(self.ctx, self._network, tuple(self._added), self._contacts)
        # Initial imports synchronize captions after the composite parts exist.
        retained = {item: delta for item, delta in self._network.items() if not delta.initial}
        if retained:
            update_labels(self.ctx, retained)
        if self._sectors:
            tags = {
                tag: row
                for item in self._sectors
                for tag, row in self.ctx.sector_tags[item].items()
            }
            for tag, row in tags.items():
                sectors.align(self.ctx, tag, row)
        if self._transformed:
            update_body_offsets(self.ctx, self._transformed)
