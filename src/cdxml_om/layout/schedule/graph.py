"""Reversible contributions of individual relationships to the scheduling graph."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from enum import IntEnum
from typing import TypeVar

from cdxml_om._generated.models import Bond, ColoredMolecularArea, Fragment, Table
from cdxml_om.core.errors import CodecError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.relations import InkTest, Link, PendingFields
from cdxml_om.geometry.visibility import Scope


class Dependency(IntEnum):
    """Choose the strongest dependency if two branches have several links."""

    FOLLOWER = 1  # Only needed when publishing a change to this branch.
    CONDITIONAL = 2  # A measurement may need another stroke, depending on its depth.
    INK = 3  # A measurement also reads this branch.
    CONTROL = 4  # Gestures can affect both sides, including intrinsic positions.


@dataclass(frozen=True, slots=True, eq=False)
class CleanupStep:
    """One set of target paths per reaction step, shared by every potential driver."""

    targets: dict[Fragment, frozenset[Scope | Table]]
    local: frozenset[Scope | Table]


@dataclass(frozen=True, slots=True, eq=False)
class Path:
    source: CDXMLElement
    target: CDXMLElement
    kind: Dependency
    test: InkTest | None = None


@dataclass(frozen=True, slots=True)
class Contribution:
    """Capture old paths independently of any later tree or component changes."""

    paths: tuple[Path, ...] = ()
    pages: tuple[Scope, ...] = ()
    crossed: tuple[Scope, ...] = ()
    controllers: tuple[tuple[Scope | Table, Bond | ColoredMolecularArea], ...] = ()
    participants: tuple[tuple[CDXMLElement, Fragment], ...] = ()
    cleanups: tuple[tuple[Scope | Table, CleanupStep], ...] = ()


_K = TypeVar("_K")
_V = TypeVar("_V")


def _count(index: Counter[_K], item: _K, delta: int) -> None:
    index[item] += delta
    if not index[item]:
        del index[item]


def _members(index: dict[_K, Counter[_V]], pairs: tuple[tuple[_K, _V], ...], delta: int) -> None:
    for key, member in pairs:
        row = index.setdefault(key, Counter())
        _count(row, member, delta)
        if not row:
            del index[key]


class DependencyGraph:
    """Remove or restore one link without losing paths supported by other links."""

    def __init__(self) -> None:
        self.pages: Counter[Scope] = Counter()
        self.crossed: Counter[Scope] = Counter()
        self.neighbors: dict[CDXMLElement, dict[CDXMLElement, Dependency]] = {}
        self.participants: dict[CDXMLElement, Counter[Fragment]] = {}
        self._paths: dict[tuple[CDXMLElement, CDXMLElement], set[Path]] = {}
        self._remote: dict[Scope | Table, Counter[CleanupStep]] = {}
        self._controllers: dict[Scope | Table, Counter[Bond | ColoredMolecularArea]] = {}
        self._links: dict[Link, Contribution] = {}

    def clear(self) -> None:
        self.pages.clear()
        self.crossed.clear()
        self.neighbors.clear()
        self.participants.clear()
        self._paths.clear()
        self._remote.clear()
        self._controllers.clear()
        self._links.clear()

    def _contribute(self, record: Contribution, delta: int) -> None:
        for page in record.pages:
            _count(self.pages, page, delta)
        for host in record.crossed:
            _count(self.crossed, host, delta)
        _members(self._controllers, record.controllers, delta)
        _members(self.participants, record.participants, delta)
        _members(self._remote, record.cleanups, delta)
        for path in record.paths:
            source, target = key = path.source, path.target
            supports = self._paths.setdefault(key, set())
            row = self.neighbors.setdefault(source, {})
            if delta > 0:
                supports.add(path)
                row[target] = max(path.kind, row.get(target, path.kind))
            else:
                supports.remove(path)
                if supports:
                    row[target] = max(item.kind for item in supports)
                else:
                    del self._paths[key]
                    del row[target]
                    if not row:
                        del self.neighbors[source]

    def replace(
        self, link: Link, record: Contribution | None, undo: ExitStack | None = None
    ) -> None:
        """The inverse uses the old compiled paths, even during a tree rollback."""
        previous = self._links.pop(link, None)
        if undo is not None:
            undo.callback(self.replace, link, previous)
        if previous is not None:
            self._contribute(previous, -1)
        if record is not None:
            self._links[link] = record
            self._contribute(record, 1)

    def dependencies(
        self, source: CDXMLElement, publishing: bool, pending: PendingFields
    ) -> Iterator[CDXMLElement]:
        for target, kind in self.neighbors.get(source, {}).items():
            if not publishing:
                if kind is Dependency.FOLLOWER:
                    continue
                if kind is Dependency.CONDITIONAL:
                    try:
                        paths = self._paths[source, target]
                        if not any(p.test is not None and p.test(pending) for p in paths):
                            continue
                    except CodecError:
                        # A corrupt selector cannot establish independence.
                        pass
            yield target
