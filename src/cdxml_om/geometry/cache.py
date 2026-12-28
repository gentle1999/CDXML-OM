"""Isolated writes to a document-owned geometry cache during one measurement pass."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, MutableMapping
from typing import TypeVar

from cdxml_om.core.revisions import RevisionMap

K = TypeVar("K")
V = TypeVar("V")


class Patch(MutableMapping[K, V]):
    """A trial view of a private cache. Publication transfers ownership, never chains views.

    A candidate can measure and discard values without mutating the last good
    drawing. The document drops that drawing before committing the patch. Public
    snapshots contain immutable records and never reference these mutable maps.
    """

    def __init__(self, base: MutableMapping[K, V], discard: Iterable[K] = ()) -> None:
        self.base = base
        self.writes: dict[K, V] = {}
        self.removed = {key for key in discard if key in base}

    def __getitem__(self, key: K) -> V:
        if key in self.removed:
            raise KeyError(key)
        if key in self.writes:
            return self.writes[key]
        return self.base[key]

    def __setitem__(self, key: K, value: V) -> None:
        self.removed.discard(key)
        self.writes[key] = value

    def __delitem__(self, key: K) -> None:
        if key not in self:
            raise KeyError(key)
        self.writes.pop(key, None)
        if key in self.base:
            self.removed.add(key)

    def __iter__(self) -> Iterator[K]:
        for key in self.base:
            if key not in self.removed:
                yield key
        for key in self.writes:
            if key not in self.base:
                yield key

    def __len__(self) -> int:
        added = sum(key not in self.base for key in self.writes)
        return len(self.base) - len(self.removed) + added

    def commit(self) -> MutableMapping[K, V]:
        for key in self.removed:
            del self.base[key]
        self.base.update(self.writes)
        return self.base


def commit(view: MutableMapping[K, V]) -> MutableMapping[K, V]:
    return view.commit() if isinstance(view, Patch) else view


def fork(
    current: MutableMapping[K, V], discard: Iterable[K] = ()
) -> tuple[Patch[K, V], Patch[K, V]]:
    """Give the old and trial measurements independent writes over the same baseline.

    Measuring a trial can still require a cold reference in the old drawing.
    Such a value did not exist when the affected keys were collected and must
    not become a trial input. A retry seals just the old branch's new entries.
    Both forks are private. Only the accepted trial takes ownership on commit.
    """
    base = commit(current)
    return Patch(base), Patch(base, discard)


class CacheHistory:
    """Sparse inverses for a measured sheet, including writes after publication.

    A trial commits its patches into the previous sheet's mutable storage.
    Atom positions and connectivity only change at publication. Text, extents
    and membership can also be filled later by a lazy read of the new sheet.
    """

    def __init__(self) -> None:
        self._actions: list[Callable[[], None]] = []
        self._watched: set[int] = set()
        self.available = True

    def watch(self, table: MutableMapping[K, V]) -> None:
        """Retain a first-write interval for a lazily populated cache."""
        while isinstance(table, Patch):
            table = table.base
        if not isinstance(table, RevisionMap):
            # A foreign mapping cannot report lazy additions. Retire this
            # sheet on abort instead of guessing which values were filled.
            self.available = False
        elif id(table) not in self._watched:
            self._actions.append(table.checkpoint())
            self._watched.add(id(table))

    def patch(self, table: MutableMapping[K, V]) -> None:
        if isinstance(table, Patch) and (table.writes or table.removed):
            self.rows(table.base, (*table.writes, *table.removed))

    def rows(self, table: MutableMapping[K, V], keys: Iterable[K]) -> None:
        """Only these entries of a shared graph will be replaced by this trial."""
        former: dict[K, V] = {}
        absent: set[K] = set()
        for key in keys:
            if key in table:
                former[key] = table[key]
            else:
                absent.add(key)

        def restore() -> None:
            for key in absent:
                table.pop(key, None)
            table.update(former)

        self._actions.append(restore)

    def members(self, table: set[K], keys: Iterable[K]) -> None:
        include: set[K] = set()
        exclude: set[K] = set()
        for key in keys:
            (include if key in table else exclude).add(key)

        def restore() -> None:
            table.difference_update(exclude)
            table.update(include)

        self._actions.append(restore)

    def restore(self) -> None:
        # Leave the last inverse armed until it completes. The caller can
        # safely drain again if cancellation interrupts a rollback.
        while self._actions:
            self._actions[-1]()
            self._actions.pop()
