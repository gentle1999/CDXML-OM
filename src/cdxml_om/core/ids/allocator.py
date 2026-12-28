"""Numeric allocation for one independent ID scope. Queries never reserve IDs."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence, Set
from contextlib import ExitStack
from types import TracebackType

from cdxml_om._generated._metadata import DATATYPE_METADATA
from cdxml_om.core.errors import IDAllocationError
from cdxml_om.core.handles import LiveHandle


def unbound() -> ExitStack | None:
    return None


def require_integer(value: object, *, label: str = "ID") -> int:
    """Python considers True, 1.0 and 1 equal as dictionary keys."""
    if type(value) is not int:
        raise TypeError(f"{label} must be an integer")
    return value


def require_journal(active: Callable[[], ExitStack | None], undo: ExitStack) -> None:
    """A caller-owned stack cannot outlive the document's transaction."""
    if active is not unbound and ((current := active()) is None or current is not undo):
        raise RuntimeError("ID reservations require the active transaction journal")


class _Cursor(LiveHandle, Iterator[int]):
    """Reject a foreign resume before advancing or closing the owner's iterator."""

    def __init__(
        self,
        values: Iterator[int],
        active: Callable[[], ExitStack | None],
        held: Callable[[], Set[int]],
    ) -> None:
        self._values = values
        self._active = active
        self._held = held

    def __next__(self) -> int:
        self._active()
        # Callers can edit a resource reference or a shared XML node between
        # yields. Snapshot only this request, just as the batch planner does.
        held = self._held()
        value = next(self._values)
        while value in held:
            value = next(self._values)
        return value


class IdManager(LiveHandle):
    """Allocates unused positive IDs and never reuses a reserved ID."""

    __slots__ = (
        "_used",
        "_minimum",
        "_maximum",
        "_start",
        "_next",
        "_active",
        "_scope",
        "_held",
        "_writable",
    )

    def __init__(
        self,
        reserved_ids: Iterable[int] = (),
        *,
        datatype_id: str = "object_id",
        active: Callable[[], ExitStack | None] = unbound,
        scope: object | None = None,
        held: Callable[[], Set[int]] = frozenset,
        writable: Callable[[IdManager], bool] | None = None,
    ) -> None:
        self._active = active
        self._scope = scope
        self._held = held
        self._writable = writable
        datatype = DATATYPE_METADATA[datatype_id]
        minimum = datatype.minimum
        maximum = datatype.maximum
        if not isinstance(minimum, int):
            minimum = 0
        if not isinstance(maximum, int):
            raise RuntimeError(f"{datatype_id} datatype must have an integer maximum")
        self._minimum = minimum
        self._maximum = maximum
        self._start = max(1, minimum)
        self._used = {
            value for value in reserved_ids if type(value) is int and minimum <= value <= maximum
        }
        self._next = self._start
        self._advance()

    def belongs_to(self, scope: object) -> bool:
        self._active()
        return self._scope == scope

    def validate(self, value: int, *, label: str = "ID") -> None:
        """Apply this scope's type and range to a lookup or an exclusive claim."""
        self._active()
        require_integer(value, label=label)
        if value < self._minimum:
            raise ValueError(f"{label} must be at least {self._minimum}")
        if value > self._maximum:
            raise ValueError(f"{label} must be at most {self._maximum}")

    def _advance(self) -> None:
        """Skip a reserved run once on write, even for out-of-order imports."""
        start = self._next
        while self._next in self._used:
            self._next = self._next + 1 if self._next < self._maximum else self._start
            if self._next == start:
                break

    def _release(self, previous: int, added: Sequence[int]) -> None:
        """Idempotent for this batch until the next inverse starts."""
        self._next = previous
        self._used.difference_update(added)

    def _remember(self, undo: ExitStack, added: Sequence[int]) -> None:
        """Keep recovery live if an interruption hits the inverse itself.

        ExitStack removes an action before calling it. Its next handler still
        runs on error, before any earlier allocation can reclaim these slots.
        """
        previous = self._next

        def finish(
            kind: type[BaseException] | None,
            _error: BaseException | None,
            _tb: TracebackType | None,
        ) -> None:
            if kind is not None and (self._next != previous or any(n in self._used for n in added)):
                self._release(previous, added)

        undo.push(finish)
        undo.callback(self._release, previous, added)

    def reserve(self, object_id: int) -> None:
        undo = self._active()
        if self._writable is not None and not self._writable(self):
            raise RuntimeError("ID scope is no longer attached to the document")
        require_integer(object_id)
        if self._minimum <= object_id <= self._maximum and object_id not in self._used:
            if undo is not None:
                self._remember(undo, (object_id,))
            self._used.add(object_id)
            if object_id == self._next:
                self._advance()

    def allocate(self, additionally_reserved: Iterable[int] = ()) -> int:
        candidate = self.next_available(additionally_reserved)
        self.reserve(candidate)
        return candidate

    def next_available(self, additionally_reserved: Iterable[int] = ()) -> int:
        """Preview a free ID without advancing the allocator, even over a gap."""
        self._active()
        blocked = {value for value in additionally_reserved if type(value) is int}
        return next(self._candidates(blocked, self._held()))

    def candidates(self, blocked: Set[int]) -> Iterator[int]:
        """Preview distinct free IDs for a batch without consuming any of them."""
        self._active()
        return _Cursor(self._candidates(blocked, frozenset()), self._active, self._held)

    def _candidates(self, blocked: Set[int], held: Set[int]) -> Iterator[int]:
        candidate = self._next
        for _ in range(self._maximum - self._start + 1):
            if candidate not in self._used and candidate not in blocked and candidate not in held:
                yield candidate
            candidate = candidate + 1 if candidate < self._maximum else self._start
        raise IDAllocationError("no unused positive ID remains in this scope")

    def plan(self, requested: Sequence[int | None], blocked: Set[int]) -> list[int]:
        """Preview a whole batch. Explicit numbers take priority in any order."""
        self._active()
        held = self._held()
        explicit: set[int] = set()
        for value in requested:
            if value is None:
                continue
            if type(value) is not int or not self._minimum <= value <= self._maximum:
                raise IDAllocationError(f"invalid object ID {value!r}")
            if value in self._used or value in blocked or value in held or value in explicit:
                raise IDAllocationError(f"object ID {value} is already reserved in its scope")
            explicit.add(value)
        free = self._candidates(blocked | explicit if explicit else blocked, held)
        return [next(free) if value is None else value for value in requested]

    def commit(self, values: Sequence[int], undo: ExitStack) -> None:
        """Reserve preflighted IDs last, restoring the cursor on any commit failure."""
        require_journal(self._active, undo)
        # A bound manager journals every write on the active savepoint,
        # including calls made directly by a document client. Standalone
        # managers only receive a journal here, so capture their batch once.
        if self._active is unbound:
            added = [value for value in values if value not in self._used]
            if added:
                self._remember(undo, added)
        for value in values:
            self.reserve(value)

    def committed(self, object_id: int) -> bool:
        """History only, excluding an edit's new rows already installed in XML."""
        self._active()
        return type(object_id) is int and object_id in self._used

    def is_reserved(self, object_id: int) -> bool:
        return self.committed(object_id) or (type(object_id) is int and object_id in self._held())
