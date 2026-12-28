"""Reduce a closed, unobserved control history without editing its undo journal."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from math import isfinite

from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import POSITION, Binding, CoordinateValue
from cdxml_om.geometry.coordinates.state import Control, Parameter
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.controls.dependencies import IndependentInput
from cdxml_om.geometry.operations.gestures import (
    CurvePoints,
    Endpoint,
    Motion,
    MoveTo,
    PositionBasis,
)
from cdxml_om.geometry.operations.transform import ZERO, point2

from .history import Batch, Joint, Operation, Request, anchor_write


def compose_drags(first: Operation, next_move: Motion) -> Motion | None:
    """Combine monotone drags of the same selection, never turns or changes of pivot."""
    if not isinstance(first, Motion):
        return None
    if not first.bounded or not next_move.bounded or first.companions or next_move.companions:
        return None
    if first.include_external_vertices != next_move.include_external_vertices:
        return None
    if first.targets != next_move.targets or any(
        move.degrees or move.factor != 1 or move.origin is None or move.strokes
        for move in (first, next_move)
    ):
        return None
    a, b = first.delta, next_move.delta
    if a.x * b.x < 0 or a.y * b.y < 0:
        return None
    if any(v != round(v, 8) for v in (a.x, a.y, b.x, b.y)):
        return None
    total = a + b
    if not isfinite(total.dot(total)):
        return None
    return replace(first, delta=total.cleaned())


def continues(row: Request, previous: Request) -> bool:
    """A projected prefix is a checkpoint only for the same intrinsic edit."""
    if (
        previous.projection is None
        or row.writes != previous.writes
        or row.components != previous.components
    ):
        return False
    if isinstance(row.command, CurvePoints):
        return isinstance(previous.projection.series, CurvePoints)
    return isinstance(row.command, (Motion, MoveTo, Endpoint)) and isinstance(
        previous.projection.series, (Motion, MoveTo, Endpoint)
    )


def _drag(command: Motion) -> CDXMLElement | None:
    """A pure shift has neither a moving origin nor its own authored style."""
    if (
        len(command.targets) != 1
        or command.origin != ZERO
        or command.degrees
        or command.factor != 1
        or command.companions
        or command.strokes
        or command.pen_targets
        or command.carried
        or not IndependentInput.on_grid(point2(command.delta))
    ):
        return None
    return command.targets[0]


def _displace(prefix: Operation | None, drag: Motion) -> Motion | Endpoint | MoveTo | None:
    if prefix is None:
        return drag
    if isinstance(prefix, (MoveTo, Endpoint)):
        # The absolute handle already superseded all earlier translations.
        destination = prefix.destination.displaced(drag.delta)
        return replace(prefix, destination=destination)
    return compose_drags(prefix, drag)


def _drags(
    rows: list[Request], *, trial: bool, path: dict[Request, Point2D] | None
) -> Joint | None:
    """Fold exact point paths, retaining each point's final placement method."""
    active: dict[CDXMLElement, tuple[Request, Motion | MoveTo | Endpoint]] = {}
    origins: dict[CDXMLElement, IndependentInput] = {}
    fields: list[Request] = []
    for row in rows:
        command = row.command
        owner: CDXMLElement | None
        if isinstance(command, Motion):
            owner = _drag(command)
            if owner is None:
                return None
        elif isinstance(command, Parameter):
            fields.append(row)
            continue
        elif isinstance(command, (MoveTo, Endpoint)) and not row.followers:
            target = _target(row)
            if target is None or target[1] is not POSITION or controls_for(target[0]).atom is None:
                return None
            owner = target[0]
        else:
            return None
        prefix: Operation | None = None
        if prior := active.get(owner):
            prefix = prior[1]
        else:
            if not (source := controls_for(owner).series_input(POSITION)):
                return None
            origins[owner] = source
            if trial and row.previous:
                # Start after the last certified checkpoint, even when
                # another endpoint was observed between the two reads.
                previous = next(iter(row.previous.values()))
                if not continues(row, previous) or previous.projection is None:
                    return None
                prefix = previous.projection.series
        move = _displace(prefix, command) if isinstance(command, Motion) else command
        start = origins[owner].point
        if move is None or start is None:
            return None
        point = (
            move.translation().point(start)
            if isinstance(move, Motion)
            else point2(move.destination)
        )
        if not IndependentInput.on_grid(point):
            return None
        if path is not None:
            path[row] = point
        active[owner] = row, move
    if rows[0].followers and all(
        isinstance(move, Motion) and move.delta == ZERO for _, move in active.values()
    ):
        return None
    if len(active) > 1 and any(controls_for(owner).atom is None for owner in active):
        return None
    if (pens := _pens(fields)) is None:
        return None
    return Joint(
        (*[row for row, _ in active.values()], *pens),
        (*[move for _, move in active.values()], *(r.command for r in pens)),
    )


def _target(request: Request) -> tuple[CDXMLElement, Binding, CoordinateValue] | None:
    command = request.command
    if isinstance(command, Parameter) or command.companions:
        return None
    if isinstance(command, Control):
        if command.value is None:
            return None
        return command.owner, command.slot, command.value
    if isinstance(command, MoveTo) and command.basis is not PositionBasis.SHEET:
        # A page offset or a parent pivot can itself depend on earlier writes.
        return None
    if isinstance(command, CurvePoints) and request.writes:
        owner, slot = request.writes[0]
        return owner, slot, command.points
    if isinstance(command, Endpoint) and request.writes:
        owner, slot = request.writes[0]
        return owner, slot, point2(command.destination)
    if anchor := anchor_write(command):
        return anchor[0], POSITION, anchor[1]
    return None


def _pens(rows: list[Request]) -> list[Request] | None:
    final: dict[tuple[CDXMLElement, str], Request] = {}
    for request in rows:
        setting = request.command
        if (
            not isinstance(setting, Parameter)
            or request.writes != ()
            or not isinstance(setting.value, (float, int))
            or not 0 < setting.value <= 8192
        ):
            return None
        key = setting.owner, setting.property_id
        if key not in final and not controls_for(setting.owner).series_pen(setting.property_id):
            return None
        final[key] = request
    return list(final.values())


def _carried(rows: list[Request]) -> list[Request] | None:
    """A fixed set of rigidly translated companions shares its driver's delta."""
    first = rows[0].command
    if (
        not isinstance(first, MoveTo)
        or len(first.targets) != 1
        or not first.companions
        or first.basis is not PositionBasis.SHEET
    ):
        return None
    for owner in (*first.targets, *first.companions):
        source = controls_for(owner).series_input(POSITION)
        if source is None or not IndependentInput.on_grid(source.point):
            return None
    for row in rows:
        move = row.command
        if (
            not isinstance(move, MoveTo)
            or move.basis is not first.basis
            or move.targets != first.targets
            or move.companions != first.companions
            or move.include_external_vertices != first.include_external_vertices
            or not IndependentInput.on_grid(point2(move.destination))
        ):
            return None
    return rows[-1:]


def _controls(rows: list[Request]) -> list[Request] | None:
    final: dict[tuple[CDXMLElement, Binding], Request] = {}
    inputs: dict[tuple[CDXMLElement, Binding], IndependentInput] = {}
    displaced: set[tuple[CDXMLElement, Binding]] = set()
    first_change: Request | None = None
    # A path gesture projects both representations while a raw 3D write
    # supplies depths. A change of writer must observe that depth revision.
    if any(isinstance(row.command, CurvePoints) for row in rows) and not all(
        isinstance(row.command, CurvePoints) for row in rows
    ):
        return None
    for request in rows:
        if (target := _target(request)) is None:
            return None
        owner, slot, value = target
        key = owner, slot
        if key not in inputs:
            source = controls_for(owner).series_input(slot)
            if source is None:
                return None
            inputs[key] = source
        elif isinstance(request.command, Control) != isinstance(final[key].command, Control):
            # An authored 3D field sets depth and canonical spelling. Its
            # corresponding gesture preserves both from the current revision.
            return None
        if not inputs[key].accepts(value):
            return None
        if request.followers:
            if value != inputs[key].point:
                first_change = first_change or request
                displaced.add(key)
            else:
                displaced.discard(key)
        final[key] = request
    if first_change and not displaced:
        # Returning to the starting point must still activate a real cleanup.
        # Keep one actual departure before the final return.
        if len(final) == 1:
            return [first_change, next(iter(final.values()))]
        return None
    owners = {controls_for(owner).layout_owner for owner, _ in final}
    if len(owners) > 1 and any(controls_for(o).atom is None for o in owners):
        # A direct label edit can observe a move of its host and vice versa.
        return None
    return list(final.values())


def _final(rows: list[Request]) -> list[Request] | None:
    # Component pens are proposed alongside the final geometry. A scale,
    # selector change or unknown field would have observed the old values.
    fields = [row for row in rows if isinstance(row.command, Parameter)]
    points = [row for row in rows if not isinstance(row.command, Parameter)]
    if (pens := _pens(fields)) is None or (controls := _controls(points)) is None:
        return None
    if controls and pens and all(isinstance(row.command, Control) for row in controls):
        # Both a new pen and a missing control can append XML attributes.
        # Keep the original first-write order across both kinds of field.
        ordered: dict[tuple[CDXMLElement, str], Request] = {}
        for row in rows:
            command = row.command
            assert isinstance(command, (Control, Parameter))
            ordered[command.owner, command.property_id] = row
        return list(ordered.values())
    return controls + pens


def _joinable(rows: list[Request]) -> bool:
    if rows[0].followers and rows[0].writes == rows[-1].writes:
        return False
    # A single candidate either spells all its points as authored assignments
    # or carries them as transformed controls. Each pen retains its own source.
    return all(isinstance(r.command, (Control, Parameter)) for r in rows) or all(
        isinstance(r.command, (MoveTo, Endpoint, CurvePoints, Parameter)) for r in rows
    )


def reduce_writes(
    batch: Batch,
    closed: Callable[[CDXMLElement, list[Request]], bool],
    *,
    path: dict[Request, Point2D] | None = None,
) -> Batch:
    """A smaller execution plan. Keep all requests for release, undo and retry.

    Readers can stage disjoint slots of the same component. Complete writer
    chains can use their final values, while a parent operation, a link or
    an incomplete chain keeps the original chronology.
    """
    if len(batch.requests) < 2 and not batch.defer_followers:
        return batch
    branches: dict[frozenset[CDXMLElement], list[Request]] = {}
    barriers: set[CDXMLElement] = set()
    for row in batch.requests:
        if (
            row.sheet is not None
            and row.components
            and isinstance(row.command, (MoveTo, Endpoint, CurvePoints, Control, Parameter, Motion))
        ):
            branches.setdefault(row.components, []).append(row)
        else:
            barriers.update(row.affected)

    replaced: set[Request] = set()
    groups: dict[Request, Joint] = {}
    trials: dict[Request, Operation] = {}
    for members, rows in branches.items():
        if (len(rows) < 2 and not batch.defer_followers) or not members.isdisjoint(barriers):
            continue
        try:
            if not all(closed(member, rows) for member in members):
                continue
            first = rows[0].command
            if any(isinstance(r.command, Motion) for r in rows):
                if motion := _drags(rows, trial=batch.defer_followers, path=path):
                    if batch.defer_followers:
                        trials.update(zip(motion.requests, motion.commands, strict=True))
                        replaced.update(rows)
                        replaced.difference_update(motion.requests)
                    else:
                        groups[rows[0]] = motion
                        replaced.update(rows[1:])
                continue
            if len(members) > 1 or (isinstance(first, MoveTo) and first.companions):
                final = _carried(rows)
            else:
                final = _final(rows)
        except (CodecError, ReferenceResolutionError):
            # The ordered path can still repair a damaged input.
            continue
        if not final:
            continue
        if path is not None:
            for row in rows:
                if anchor := anchor_write(row.command):
                    path[row] = anchor[1]
        if batch.defer_followers:
            trials.update(
                (r, r.command)
                for r in final
                if isinstance(r.command, (MoveTo, Endpoint, CurvePoints))
            )
        prepared = final[0].projection if len(final) == 1 else None
        reused = prepared is not None and prepared.series is not None
        if not batch.defer_followers and (len(final) > 1 or reused) and _joinable(final):
            # Preserve first-write insertion order, including the order of
            # fields newly materialized on the same XML component.
            groups[rows[0]] = Joint.final(final)
            replaced.update(rows[1:])
        elif len(final) < len(rows):
            replaced.update(rows)
            replaced.difference_update(final)
    if path is not None:
        # The contact index needs all intermediate positions, including an
        # extremum between two steps. Only complete paths may use them.
        for row in tuple(path):
            if row not in replaced and row not in trials and not isinstance(row.command, Control):
                del path[row]
    if not replaced and not trials:
        return batch
    return Batch(
        [r for r in batch.requests if r not in replaced],
        defer_followers=batch.defer_followers,
        groups=groups,
        trials=trials,
    )
