"""Sparse inverses for an open canvas edit, independent of layout and storage."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeVar

from cdxml_om.core.handles import UndoLog

if TYPE_CHECKING:
    from .coordinates import RelativeFrame, Space

K = TypeVar("K")
T = TypeVar("T")


class Checkpoint:
    """Remember only first writes, preserving the identity of handles and collections.

    Component fields are values or references. A shallow snapshot suffices for
    scalar changes. Mutable collections have their own inverse for each changed
    key or appended suffix, so even a large group costs O(1) to translate.
    """

    def __init__(self) -> None:
        self.undo = UndoLog(deferred=True)
        self._objects: set[int] = set()
        self._entries: set[tuple[int, object]] = set()

    def created(self, item: Space) -> None:
        self._objects.add(id(item))
        self.undo.callback(setattr, item, "_discarded", True)

    def remember(self, item: Space) -> None:
        if id(item) not in self._objects:
            self._objects.add(id(item))
            fields = vars(item)
            self.undo.callback(fields.update, fields.copy())

    def offset(self, link: RelativeFrame) -> None:
        if id(link) not in self._objects:
            self._objects.add(id(link))
            self.undo.callback(setattr, link, "offset", link.offset)

    def suffix(self, items: list[T]) -> None:
        if id(items) not in self._objects:
            self._objects.add(id(items))
            self.undo.callback(items.__delitem__, slice(len(items), None))

    def removal(self, items: list[T], index: int) -> None:
        """An interrupt can arrive after registration and before the list mutation."""
        value = items[index]

        def restore() -> None:
            # Logical child membership is unique by identity. Later removals
            # unwind first, so a still-present child must not be inserted twice.
            if index >= len(items) or items[index] is not value:
                items.insert(index, value)

        self.undo.callback(restore)

    def key(self, table: dict[K, T], key: K) -> None:
        slot = (id(table), key)
        if slot in self._entries:
            return
        self._entries.add(slot)
        if key in table:
            self.undo.callback(table.__setitem__, key, table[key])
        else:
            self.undo.callback(table.pop, key, None)

    def addition(self, items: set[T], value: T) -> None:
        if value not in items:
            self.undo.callback(items.discard, value)
