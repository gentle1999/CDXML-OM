"""Detect transforms that need a checked projection before a transaction commits."""

from __future__ import annotations

from collections import Counter
from contextlib import ExitStack
from math import ceil, isfinite, log2
from sys import float_info

from ..visibility import Scope, containers
from .transform import Transform

# Lazy source numbers and ordinary controls fit in half the exponent range.
# Reserve extra headroom for translations, pivot subtraction and vector sums.
_HEADROOM = float_info.max_exp // 2 - 32
_Path = tuple[tuple[Scope, ...], int]


def _bits(pose: Transform) -> int:
    if not all(isfinite(v.dot(v)) for v in (pose.origin, pose.destination)):
        return _HEADROOM
    return ceil(abs(log2(pose.factor)))


class ScaleBounds:
    """Bound the growth along any path, without reading descendant coordinates.

    Scales compose down a path. Siblings at the same depth contribute only the
    largest exponent at that depth, regardless of the number of members.
    """

    def __init__(self) -> None:
        self._paths: dict[Scope, _Path] = {}
        self._levels: dict[Scope, dict[int, Counter[int]]] = {}

    def replace(self, scope: Scope, pose: Transform | None, undo: ExitStack | None = None) -> None:
        bits = _bits(pose) if pose else 0
        before = self._paths.get(scope)
        after = (tuple(containers(scope)), bits) if bits else None
        if before != after:
            if undo is not None:
                undo.callback(self._set, scope, before)
            self._set(scope, after)

    def _set(self, scope: Scope, path: _Path | None) -> None:
        if old := self._paths.pop(scope, None):
            ancestors, bits = old
            for depth, parent in enumerate(ancestors):
                levels = self._levels[parent]
                counts = levels[depth]
                counts[bits] -= 1
                if not counts[bits]:
                    del counts[bits]
                if not counts:
                    del levels[depth]
                if not levels:
                    del self._levels[parent]
        if path:
            self._paths[scope] = path
            ancestors, bits = path
            for depth, parent in enumerate(ancestors):
                levels = self._levels.setdefault(parent, {})
                levels.setdefault(depth, Counter())[bits] += 1

    def needs_check(self, scope: Scope, candidate: Transform) -> bool:
        bits = _bits(candidate)
        if self._paths:
            for parent in containers(scope):
                if parent is not scope and (path := self._paths.get(parent)):
                    bits += path[1]
            if levels := self._levels.get(scope):
                bits += sum(max(counts) for depth, counts in levels.items() if depth)
        return bits >= _HEADROOM
