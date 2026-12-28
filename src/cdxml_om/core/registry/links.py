"""Bidirectional links in one numeric namespace, backed only by raw elements."""

from __future__ import annotations

from collections.abc import Iterable, Set
from contextlib import ExitStack

from lxml import etree

from cdxml_om.core.errors import CodecError, MutationError
from cdxml_om.core.ids.source import property_numbers, property_targets

LinkSource = tuple[etree.Element, str]


class LinkIndex:
    """One instance per domain (object ID, font ID or color position).

    The reverse side deduplicates repeated slots without changing the XML.
    A malformed property remains associated with its source for later edits.
    The caller chooses whether an operation requires fully parseable links.
    """

    __slots__ = ("_incoming", "_outgoing", "_invalid", "_order", "_unordered")

    def __init__(self) -> None:
        self._order = 0
        self._unordered: set[int] = set()
        self._incoming: dict[int, dict[LinkSource, int]] = {}
        self._outgoing: dict[etree.Element, dict[str, tuple[int, ...]]] = {}
        self._invalid: dict[LinkSource, str] = {}

    def clear(self) -> None:
        self._order = 0
        self._unordered.clear()
        self._incoming.clear()
        self._outgoing.clear()
        self._invalid.clear()

    def targets(self) -> Set[int]:
        return self._incoming.keys()

    def held_targets(self) -> Set[int]:
        """A malformed value may hold a slot but is never a resolved edge."""
        targets = self.targets()
        if not self._invalid:
            return targets
        return targets | {
            value for row, key in self._invalid for value in property_numbers(row, key)
        }

    def outgoing(self, source: etree.Element) -> Iterable[int]:
        for _, target in self.fields(source):
            yield target

    def fields(self, source: etree.Element) -> Iterable[tuple[str, int]]:
        if row := self._outgoing.get(source):
            for key, targets in row.items():
                for target in targets:
                    yield key, target

    def incoming(self, target: int) -> Iterable[LinkSource]:
        if target in self._unordered:
            # Rollback restores one edge in constant time. Reorder its users
            # only if a consumer actually asks for that whole reverse row.
            users = self._incoming[target]
            self._incoming[target] = {
                key: users[key] for key in sorted(users, key=users.__getitem__)
            }
            self._unordered.remove(target)
        return self._incoming.get(target, ())

    def require_parseable(self) -> None:
        if self._invalid:
            (_, key), reason = next(iter(self._invalid.items()))
            raise MutationError(f"cannot safely update {key}: {reason}", property_id=key)

    def add_property(self, element: etree.Element, key: str) -> None:
        try:
            ids = property_targets(element, key)
            if not ids:
                return
        except CodecError as exc:
            self._invalid[element, key] = str(exc)
            ids = ()
        self.add_targets(element, key, ids)

    def add_targets(self, element: etree.Element, key: str, ids: tuple[int, ...]) -> None:
        """Record a decoded relation in both directions, including its source field."""
        self._outgoing.setdefault(element, {})[key] = ids
        self._order += 1
        for target in ids:
            self._incoming.setdefault(target, {})[element, key] = self._order

    def preserve(self, element: etree.Element, key: str | None, undo: ExitStack) -> None:
        """Save only departing edges, even for a resource with thousands of users."""
        row = self._outgoing.get(element)
        if not row or key is not None and key not in row:
            if key is not None:
                undo.callback(self.remove_property, element, key)
            return
        for field in (key,) if key is not None else row:
            targets = row[field]
            source = element, field
            if targets:
                order = self._incoming[targets[0]][source]
                undo.callback(self._restore_targets, source, targets, order)
            else:
                undo.callback(self._invalid.__setitem__, source, self._invalid[source])
        # A field write mutates this small row. A detach simply unlinks it.
        undo.callback(self._outgoing.__setitem__, element, row.copy() if key else row)
        if key is not None:
            undo.callback(self.remove_property, element, key)

    def _restore_targets(self, source: LinkSource, targets: tuple[int, ...], order: int) -> None:
        for target in targets:
            users = self._incoming.setdefault(target, {})
            if users and order < users[next(reversed(users))]:
                self._unordered.add(target)
            users[source] = order

    def remove(self, element: etree.Element) -> None:
        if properties := self._outgoing.pop(element, None):
            for key, targets in properties.items():
                self._unlink((element, key), targets)

    def remove_property(self, element: etree.Element, key: str) -> None:
        properties = self._outgoing.get(element)
        if not properties or key not in properties:
            self._invalid.pop((element, key), None)
            return
        self._unlink((element, key), properties.pop(key))
        if not properties:
            del self._outgoing[element]

    def _unlink(self, source: LinkSource, targets: tuple[int, ...]) -> None:
        if not targets:
            self._invalid.pop(source, None)
        for target in targets:
            # The outgoing tuple is registered before any reverse edges.
            # If insertion was interrupted, only a prefix may exist.
            users = self._incoming.get(target)
            if users is None:
                continue
            users.pop(source, None)
            if not users:
                self._unordered.discard(target)
                del self._incoming[target]
