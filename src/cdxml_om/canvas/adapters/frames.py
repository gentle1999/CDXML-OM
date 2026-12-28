"""Preserve logical frames across native assignments and reversible gestures."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from cdxml_om.geometry.coordinates.bindings import BOX, Binding
from cdxml_om.geometry.coordinates.state import Control as NativeControl
from cdxml_om.geometry.operations.context import FollowerTarget

from ..changes import Control
from ..coordinates import Placed, Space
from .context import Delta, Projection
from .dependencies import NONE, SELF, Ports
from .roles import Hint, Host, has_hint

T = TypeVar("T", bound=Space, contravariant=True)


@dataclass(frozen=True, slots=True)
class TurnFrame(Generic[T]):
    """Typed source handles that a placement expression cannot always reproduce.

    A measured frame follows its anchors. A pair of directed corners instead
    stores the endpoints themselves. A turned rectangle may acquire explicit
    axes until the last turn or resize is withdrawn.
    """

    slots: tuple[Binding, ...]
    reads: Ports
    recover: Callable[[T, Projection, Delta], FollowerTarget | None] | None = None
    promoted: Callable[[T], bool] | None = None
    paired_box: Callable[[T], bool] | None = None
    orient: Callable[[T, tuple[NativeControl, ...]], tuple[NativeControl, ...]] | None = None

    def paired(self, item: T) -> bool:
        return self.paired_box is not None and self.paired_box(item)

    def measured(self, item: T) -> bool:
        return self.recover is not None and not self.paired(item)

    def anchors(
        self,
        item: T,
        ctx: Projection,
        inputs: frozenset[Control],
        writes: Ports,
        delta: Delta | None = None,
        *,
        absolute: bool = False,
    ) -> tuple[NativeControl, ...]:
        """Bind before a first assignment, or restore the full set when it is withdrawn."""
        if ctx.turn_origin is None:
            return ()
        slots = self.slots
        if self.paired(item):
            # An inherited shift must carry both original corners intact. A
            # surviving direct gesture or endpoint uses the placement rule.
            slots = (BOX, *slots)
            inputs = inputs | {Control.POSE}
        elif self.recover:
            if item not in ctx.relative_only or not inputs:
                return ()
            if delta is not None and inputs.isdisjoint(delta.change.before):
                return ()
        elif delta is not None and absolute and item not in ctx.relative_only:
            if not (self.promoted and self.promoted(item)):
                return ()
        if delta is not None and not delta.carried:
            if not delta.placement and inputs.isdisjoint(delta.change.before):
                return ()
        with ctx.projecting(NONE, item=item, reads=SELF | writes | self.reads):
            controls = ctx.turn_origin(item, slots, inputs, frozenset())
            # A turn or scale already computes the envelope in the motion batch.
            if controls and self.orient and delta is not None:
                if not delta.carried or (not delta.angle and delta.scale == 1):
                    controls = self.orient(item, controls)
            return controls


def preserve_origin(item: Placed, ctx: Projection, delta: Delta | None = None) -> None:
    """A center inferred from ink can change under rotation or edits to descendants."""
    owner = ctx.objects[item]
    assert isinstance(owner, Host)
    if not has_hint(owner, Hint.AXES):
        ctx.relations.axes(owner, item)
    if delta and ctx.relations.created(owner, Hint.AXES):
        ctx.relations.inherited_axes.add(owner)


def axes(item: Placed, ctx: Projection, delta: Delta) -> None:
    owner = ctx.objects[item]
    assert isinstance(owner, Host)
    if delta.initial:
        ctx.relations.axes(owner, item, initial=True)
    else:
        ctx.relations.update_axes(owner, item)


def scale(item: Placed, ctx: Projection, delta: Delta) -> None:
    """The local scale can change even if opposite parent motion cancels it."""
    previous = delta.change.pose
    owner = ctx.objects[item]
    assert isinstance(owner, Host)
    if (
        previous is None
        or item.local.zoom != previous.zoom
        or ctx.relations.touched(owner, Hint.ZOOM)
    ):
        ctx.relations.scale(owner, item)


def pose(item: Placed, ctx: Projection, delta: Delta) -> None:
    previous = delta.change.pose
    owner = ctx.objects[item]
    assert isinstance(owner, Host)
    if (
        previous is None
        or (item.local.zoom, item.local.angle) != (previous.zoom, previous.angle)
        or ctx.relations.touched(owner, Hint.TURN)
        or ctx.relations.touched(owner, Hint.ZOOM)
    ):
        ctx.relations.pose(owner, item)
