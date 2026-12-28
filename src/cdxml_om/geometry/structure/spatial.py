"""Broad-phase lookup of possible crossings among the network's current segments."""

from __future__ import annotations

from collections.abc import Iterable, MutableMapping
from math import floor
from typing import TypeAlias

from cdxml_om._generated.models import Bond

from ..cache import CacheHistory, Patch, commit
from ..primitives import Vec

# Range limits affect only the amount of filtering. A very large extent goes in
# a shared overflow bucket, never a grid proportional to a file's coordinates.
_CELL = 32
_LIMIT = 128
Cell: TypeAlias = tuple[int, int] | None


def _cells(a: Vec, b: Vec) -> tuple[Cell, ...]:
    x1, x2 = sorted((floor(a.x / _CELL), floor(b.x / _CELL)))
    y1, y2 = sorted((floor(a.y / _CELL), floor(b.y / _CELL)))
    if (x2 - x1 + 1) * (y2 - y1 + 1) > _LIMIT:
        return (None,)
    return tuple((x, y) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1))


class BondIndex:
    """Store bond identities only. Points and chemical connectivity stay in Network."""

    def __init__(self) -> None:
        self._buckets: MutableMapping[Cell, set[Bond]] = {}
        self._owned: set[Cell] | None = None

    def trial(self) -> BondIndex:
        index = BondIndex()
        index._buckets = Patch(self._buckets)
        index._owned = set()
        return index

    def publish(self) -> None:
        self._buckets = commit(self._buckets)
        self._owned = None

    def preserve(self, history: CacheHistory) -> None:
        history.patch(self._buckets)

    def _write(self, key: Cell) -> set[Bond]:
        if self._owned is not None and key not in self._owned:
            self._buckets[key] = set(self._buckets.get(key, ()))
            self._owned.add(key)
        return self._buckets.setdefault(key, set())

    def add(self, bond: Bond, a: Vec, b: Vec) -> None:
        for key in _cells(a, b):
            self._write(key).add(bond)

    def remove(self, bond: Bond, a: Vec, b: Vec) -> None:
        for key in _cells(a, b):
            group = self._write(key)
            group.remove(bond)
            if not group:
                del self._buckets[key]

    def candidates(self, a: Vec, b: Vec, fallback: Iterable[Bond]) -> set[Bond]:
        keys = _cells(a, b)
        if keys == (None,):
            return set(fallback)
        result = set(self._buckets.get(None, ()))
        for key in keys:
            result.update(self._buckets.get(key, ()))
        return result
