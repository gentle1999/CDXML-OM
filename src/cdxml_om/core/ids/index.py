"""Bidirectional XML element indexes with explicit support for duplicate keys."""

from __future__ import annotations

from collections.abc import Hashable
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Generic, TypeVar

from lxml import etree

from cdxml_om.core.handles import LiveHandle

_Key = TypeVar("_Key", bound=Hashable)


class ElementIndex(LiveHandle, Generic[_Key]):
    """Index unique keys cheaply and retain every row if a key is ambiguous.

    Document IDs are integer keys. A table-local key includes its owning table.
    Removing a row uses the previous binding even if the XML already changed.
    """

    __slots__ = ("_single", "_duplicates", "_keys")

    def __init__(self) -> None:
        self._single: dict[_Key, etree.Element] = {}
        self._duplicates: dict[_Key, dict[etree.Element, None]] = {}
        self._keys: dict[etree.Element, _Key] = {}

    def clear(self) -> None:
        self._single.clear()
        self._duplicates.clear()
        self._keys.clear()

    def matches(self, key: _Key) -> tuple[etree.Element, ...]:
        duplicates = self._duplicates.get(key)
        if duplicates is not None:
            return tuple(duplicates)
        element = self._single.get(key)
        return () if element is None else (element,)

    def is_unique(self, key: _Key, element: etree.Element) -> bool:
        return self._single.get(key) is element

    def key_for(self, element: etree.Element) -> _Key | None:
        return self._keys.get(element)

    def preserve(self, element: etree.Element, undo: ExitStack) -> None:
        """Restore this binding, including the order of an ambiguous old ID."""
        if (key := self.key_for(element)) is not None:
            if duplicates := self._duplicates.get(key):
                undo.callback(self._duplicates.__setitem__, key, duplicates.copy())
            undo.callback(self.bind, element, key)
        else:
            undo.callback(self.remove, element)

    def bind(self, element: etree.Element, key: _Key) -> None:
        if element in self._keys:
            self.remove(element)
        self._keys[element] = key
        duplicates = self._duplicates.get(key)
        if duplicates is not None:
            duplicates[element] = None
            return
        previous = self._single.get(key)
        if previous is None:
            self._single[key] = element
        else:
            # Keep the existing owner reachable until its replacement row exists.
            self._duplicates[key] = {previous: None, element: None}
            del self._single[key]

    def remove(self, element: etree.Element) -> None:
        # A rollback may be undoing a bind interrupted between the two
        # indexes. Clear only this owner and release its reverse key last.
        key = self._keys.get(element)
        if key is None:
            return
        duplicates = self._duplicates.get(key)
        if duplicates is None:
            if self._single.get(key) is element:
                del self._single[key]
        else:
            duplicates.pop(element, None)
            if len(duplicates) == 1:
                self._single[key] = next(iter(duplicates))
                del self._duplicates[key]
        del self._keys[element]


@dataclass(frozen=True, slots=True)
class ObjectIdentity:
    """A validated ID and the binding needed to edit it."""

    property_id: str
    xml_name: str
    value: int
