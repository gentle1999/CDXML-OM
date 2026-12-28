"""Resolve edits in logical space, before choosing any native representation."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from heapq import heappop, heappush

from .changes import Change, Control
from .coordinates import Point, Space


@dataclass(frozen=True, slots=True)
class Displacement:
    """Motion between two local frames expressed in the *new* parent."""

    start: Point
    end: Point
    turn: float
    factor: float

    @classmethod
    def between(cls, item: Space, change: Change) -> Displacement | None:
        previous = item.previous_placement(change)
        if previous is None or item.parent is None:
            return None
        parent = change.before.get(Control.ATTACH, item.parent)
        assert isinstance(parent, Space)
        before = parent.world.compose(previous)
        after = item.world
        if Control.ATTACH in change:
            # Reparenting crosses two different local frames.
            turn = round(after.angle - before.angle, 12) % 360
            # Only suppress round-off in a pose-preserving transfer. Rounding
            # a real ratio to a fixed decimal place can erase a valid scale.
            factor = 1.0 if after.same_zoom(before) else after.zoom / before.zoom
        else:
            turn = (item.local.angle - previous.angle) % 360
            factor = item.local.zoom / previous.zoom
        return cls(before.origin, after.origin, turn, factor)


@dataclass(frozen=True, slots=True)
class Delta:
    """The final input change, including its inherited orientation and scale."""

    change: Change = field(default_factory=Change)
    angle: float = 0
    scale: float = 1
    initial: bool = False
    draft_placement: bool = field(default=False, kw_only=True)
    carried: bool = field(default=False, kw_only=True)
    placement: bool = field(default=False, kw_only=True)
    replaces_motion: bool = field(default=False, kw_only=True)
    positioned: bool = field(default=False, kw_only=True)
    parameterized: bool = field(default=False, kw_only=True)
    followed: bool = field(default=False, kw_only=True)
    displacement: Displacement | None = None
    scale_source: Space | None = None


def solve(
    edits: Mapping[Space, Change],
    *,
    initial: bool,
    materialized: Collection[object],
    provisional: Collection[Space] = (),
    follows: Callable[[Space], tuple[Space, ...]],
) -> dict[Space, Delta]:
    """Visit affected parents before children, once per affected logical handle.

    New descendants are projected from their final pose on insertion. Translation
    stays on the parent and needs no walk through its existing descendants.
    """
    result: dict[Space, Delta] = {}
    pending: dict[int, list[Space]] = {}
    depths: list[int] = []
    inherited: dict[Space, Delta] = {}

    def enqueue(item: Space) -> None:
        depth = item.depth
        if depth not in pending:
            pending[depth] = []
            heappush(depths, depth)
        pending[depth].append(item)

    for item in edits:
        enqueue(item)
    while depths:
        for item in pending.pop(heappop(depths)):
            owner = inherited.get(item)
            change = edits.get(item) or Change()
            move = Displacement.between(item, change)
            angle = owner.angle if owner else 0.0
            scale = owner.scale if owner else 1.0
            source = owner.scale_source if owner else None
            if move:
                angle = (angle + move.turn) % 360
                scale *= move.factor
                if move.factor != 1:
                    source = item
            # Uncommitted bindings have no imported coordinates to preserve.
            # Compute their final positions on the same grid as a direct creation.
            draft = item in provisional and (move is not None or owner is not None)
            delta = result[item] = Delta(
                change,
                angle,
                scale,
                initial,
                move,
                source if scale != 1 else None,
                draft_placement=draft,
            )
            if angle or scale != 1 or draft:
                for child in follows(item):
                    if child.parent is not item:
                        raise ValueError("a motion follower must belong to its immediate parent")
                    if child not in materialized:
                        continue
                    if child in inherited or child in result:
                        raise ValueError("a motion follower needs a single enclosing frame")
                    inherited[child] = delta
                    if child not in edits:
                        enqueue(child)
    return result
