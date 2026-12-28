"""Ordering and sparse replacement of a measured sheet's visible marks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cdxml_om._generated.models import Node

if TYPE_CHECKING:
    from .resolve import Geometry, PagePlan
    from .selection import Item


class Layers:
    """Retain the last immutable sequence until a caller requests a new one."""

    def __init__(self) -> None:
        self._entries: tuple[tuple[Item, Geometry], ...] | None = None
        self._indices: dict[Item, int] = {}
        self._dirty: set[Item] = set()

    @property
    def clean(self) -> bool:
        return self._entries is not None and not self._dirty

    def reuse(self, previous: Layers, changed: set[Item]) -> None:
        # A missing mark could become drawable. Only reuse a complete index.
        if previous._entries is not None and (not changed or previous._indices):
            self._entries = previous._entries
            self._indices = previous._indices
            self._dirty.update(previous._dirty)
            self._dirty.update(member for member in changed if member in self._indices)

    def discard(self, item: Item) -> None:
        if item in self._indices:
            self._dirty.add(item)
        elif not self._indices:
            self._entries = None

    def measure(self, plan: PagePlan) -> tuple[tuple[Item, Geometry], ...]:
        if self._entries is not None and self._dirty:
            # Keep published tuples intact and ask the resolver only about
            # changed marks. Ordering also determines diagnostic order.
            layers = list(self._entries)
            for item in sorted(self._dirty, key=self._indices.__getitem__):
                if (mark := plan.resolve(item)) is None:
                    self._entries = None
                    self._indices = {}
                    break
                layers[self._indices[item]] = (item, mark)
            else:
                self._entries = tuple(layers)
            self._dirty.clear()
        if self._entries is None:
            # Atoms precede bonds so that all label contact contours are available.
            items = tuple(plan.contents.items())
            self._entries = tuple(
                (item, result)
                for nodes in (True, False)
                for item in items
                if isinstance(item, Node) == nodes and (result := plan.layer(item)) is not None
            )
            if len(items) == len(self._entries):
                self._indices = {item: n for n, (item, _) in enumerate(self._entries)}
        return self._entries
