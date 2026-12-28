"""Lightweight read versions for sparse tables of immutable bindings."""

from __future__ import annotations

from collections.abc import Callable, Iterator, KeysView, MutableMapping
from typing import Generic, TypeVar
from weakref import ref

K = TypeVar("K")
V = TypeVar("V")


class _Delta(Generic[K, V]):
    """Only the first change of a key matters to this reader."""

    def __init__(self) -> None:
        self.previous: dict[K, V] = {}
        self.added: set[K] = set()
        self.next: _Delta[K, V] | None = None

    def restore(self, table: dict[K, V]) -> None:
        deltas: list[_Delta[K, V]] = []
        delta: _Delta[K, V] | None = self
        while delta is not None:
            deltas.append(delta)
            delta = delta.next
        for delta in reversed(deltas):
            for key in delta.added:
                table.pop(key, None)
            table.update(delta.previous)


class RevisionMap(MutableMapping[K, V]):
    """One mutable index with O(1) pins and no history cost without readers.

    A pin points forward to subsequent changes. The writer only weakly owns
    the last interval. Dropping the oldest reader releases the unused prefix.
    A value is immutable unless a writer explicitly requests a private row.
    """

    def __init__(self) -> None:
        self._data: dict[K, V] = {}
        self._latest: ref[_Delta[K, V]] | None = None

    def __len__(self) -> int:
        return len(self._data)

    def __iter__(self) -> Iterator[K]:
        return iter(self._data)

    def keys(self) -> KeysView[K]:
        return self._data.keys()

    def copy(self) -> dict[K, V]:
        return self._data.copy()

    def __contains__(self, key: object) -> bool:
        return key in self._data

    def __getitem__(self, key: K) -> V:
        return self._data[key]

    def __setitem__(self, key: K, value: V) -> None:
        self._remember(key)
        self._data[key] = value

    def __delitem__(self, key: K) -> None:
        self._remember(key)
        del self._data[key]

    def _remember(self, key: K) -> bool:
        delta = self._latest() if self._latest is not None else None
        if delta is None or key in delta.previous or key in delta.added:
            return False
        if key not in self._data:
            delta.added.add(key)
            return False
        delta.previous[key] = self._data[key]
        return True

    def writable(self, key: K, clone: Callable[[V], V]) -> V:
        """Copy a mutable row only on its first write after it was pinned."""
        if self._remember(key):
            self._data[key] = clone(self._data[key])
        return self._data[key]

    def _pin(self) -> _Delta[K, V]:
        prior = self._latest() if self._latest is not None else None
        if prior is not None and not (prior.previous or prior.added):
            delta = prior
        else:
            delta = _Delta[K, V]()
            if prior is not None:
                prior.next = delta
            self._latest = ref(delta)

        return delta

    def changes(self) -> Callable[[], Iterator[tuple[K, bool, V | None]]]:
        """Read only first writes since this point, across intermediate reader pins.

        The existence bit distinguishes an inserted key from a stored None.
        Enumerating the touched rows never enumerates the underlying table.
        """
        start = self._pin()

        def changes() -> Iterator[tuple[K, bool, V | None]]:
            seen: set[K] = set()
            delta: _Delta[K, V] | None = start
            while delta is not None:
                for key, value in delta.previous.items():
                    if key not in seen:
                        seen.add(key)
                        yield key, True, value
                for key in delta.added:
                    if key not in seen:
                        seen.add(key)
                        yield key, False, None
                delta = delta.next

        return changes

    def pin(self) -> Callable[[], dict[K, V]]:
        """Defer enumeration until the historical version is actually read."""
        delta = self._pin()

        def read() -> dict[K, V]:
            result = self.copy()
            delta.restore(result)
            return result

        return read

    def checkpoint(self) -> Callable[[], None]:
        """Save a private cache for last-in, first-out rollback.

        The owner must release newer checkpoints and readers before rewinding.
        Published drawings and other independently retained readers use pin()
        on separate tables. Rewind visits only the keys changed in this scope
        and disconnects discarded intervals so an outer undo never replays them.
        """
        start = self._pin()

        def rewind() -> None:
            start.restore(self._data)
            self._latest = ref(start)
            start.next = None
            start.previous.clear()
            start.added.clear()

        return rewind
