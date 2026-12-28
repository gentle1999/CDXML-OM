"""Cached direct children, global navigation views and ordered positions."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import ExitStack
from types import MappingProxyType
from typing import TypeVar

from lxml import etree

from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.schema.bindings import RESOURCE_LINKS, SPEC_ID_BY_XML_TAG, spec_id_for

_RESOURCES = frozenset(RESOURCE_LINKS) | {link.scope for link in RESOURCE_LINKS.values()}

_Key = TypeVar("_Key")
_Value = TypeVar("_Value")


def _preserve(row: dict[_Key, _Value], key: _Key, undo: ExitStack) -> None:
    if key in row:
        undo.callback(row.__setitem__, key, row[key])
    else:
        undo.callback(row.pop, key, None)


class MemberIndex:
    """Share a tuple of XML elements even across repeated descriptor access."""

    __slots__ = ("_tree", "_members", "_positions", "_append_states", "_shared")

    def __init__(self, tree: etree.ElementTree, *, shared: Callable[[], bool]) -> None:
        self._tree = tree
        self._shared = shared
        self._append_states: dict[etree.Element, frozenset[int]] = {}
        self._positions: dict[etree.Element, dict[str, dict[etree.Element, int]]] = {}
        self._members: dict[etree.Element | None, dict[str, tuple[etree.Element, ...]]] = {}

    def clear(self) -> None:
        self._members.clear()
        self._positions.clear()
        self._append_states.clear()

    def append_state(self, parent: etree.Element) -> frozenset[int] | None:
        """Return the content model state after the last successful append."""
        return self._append_states.get(parent)

    def preserve_append(self, parent: etree.Element, undo: ExitStack) -> None:
        _preserve(self._append_states, parent, undo)

    def preserve_owner(self, owner: etree.Element, undo: ExitStack) -> None:
        """A subtree leaves with its own cached rows and content-model cursor."""
        _preserve(self._members, owner, undo)
        _preserve(self._positions, owner, undo)
        self.preserve_append(owner, undo)

    def preserve(
        self,
        parent: etree.Element | None,
        spec: str,
        undo: ExitStack,
        *,
        inserted: etree.Element | None = None,
    ) -> None:
        """Record the two membership views and any incremental position append."""
        for owner in (parent, None) if parent is not None else (None,):
            if owner in self._members:
                _preserve(self._members[owner], spec, undo)
            else:
                undo.callback(self._members.pop, owner, None)
        if parent is not None:
            self.preserve_append(parent, undo)
            if parent in self._positions:
                by_type = self._positions[parent]
                _preserve(by_type, spec, undo)
                if inserted is not None and spec in by_type:
                    _preserve(by_type[spec], inserted, undo)
            else:
                undo.callback(self._positions.pop, parent, None)

    def moving(self, parent: etree.Element, rows: Sequence[etree.Element], undo: ExitStack) -> None:
        """Reordering an existing subtree changes only the participating collections."""
        for row in rows:
            if (spec := spec_id_for(row)) is not None:
                self.preserve(parent, spec, undo)
                self.invalidate(parent, spec)
            for descendant in row.iterdescendants():
                if (spec := spec_id_for(descendant)) is not None:
                    self.preserve(None, spec, undo)
                    self.invalidate(None, spec)

    def set_append_state(self, parent: etree.Element, state: frozenset[int] | None) -> None:
        if state is None:
            self._append_states.pop(parent, None)
        else:
            self._append_states[parent] = state

    def reordered(
        self,
        parent: etree.Element,
        object_type: str,
        rows: Sequence[etree.Element],
        undo: ExitStack,
    ) -> None:
        """Invalidate the changed slots and global order of modeled descendants."""
        self.preserve(parent, object_type, undo)
        self.invalidate(parent, object_type)
        for row in rows:
            for descendant in row.iterdescendants():
                spec = spec_id_for(descendant)
                if spec is not None:
                    self.preserve(None, spec, undo)
                    self.invalidate(None, spec)

    def positions(self, parent: etree.Element, object_type: str) -> Mapping[etree.Element, int]:
        """Build a reverse position map only when writing positional resource links."""
        if object_type in _RESOURCES and self._shared():
            return {row: i for i, row in enumerate(self.members(parent, object_type))}
        by_type = self._positions.setdefault(parent, {})
        if object_type not in by_type:
            rows = self.members(parent, object_type)
            by_type[object_type] = {row: index for index, row in enumerate(rows)}
        return by_type[object_type]

    def invalidate(
        self,
        parent: etree.Element | None,
        object_type: str,
        *,
        inserted: etree.Element | None = None,
    ) -> None:
        """Only the affected direct children and global views can have changed."""
        if parent is not None:
            self._members.get(parent, {}).pop(object_type, None)
            positions = self._positions.get(parent, {}).get(object_type)
            if positions is not None:
                if (
                    inserted is not None
                    and inserted.getnext() is None
                    and inserted not in positions
                ):
                    positions[inserted] = len(positions)
                else:
                    del self._positions[parent][object_type]
            self._append_states.pop(parent, None)
        self._members.get(None, {}).pop(object_type, None)

    def indexing(
        self,
        ordered: Iterable[etree.Element],
        *,
        owners: tuple[str, ...],
        members: tuple[str, ...],
    ) -> Iterator[etree.Element]:
        """Fill selected direct memberships alongside an existing whole-tree pass.

        The caller supplies a complete document-order walk. Publish only completed
        rows, including absent child types. Subsequent edits and rollback use the
        usual selective invalidation and identity-preserving membership journal.
        """
        pending: dict[etree.Element, dict[str, list[etree.Element]]] = {}
        for item in ordered:
            kind = spec_id_for(item)
            if kind in owners:
                pending[item] = {}
            if kind in members and (parent := item.getparent()) is not None and parent in pending:
                pending[parent].setdefault(kind, []).append(item)
            yield item
        for owner, rows in pending.items():
            existing = self._members.setdefault(owner, {})
            for spec in members:
                existing.setdefault(spec, tuple(rows.get(spec, ())))

    def discard(self, parent: etree.Element) -> None:
        self._members.pop(parent, None)
        self._positions.pop(parent, None)
        self._append_states.pop(parent, None)

    @property
    def root(self) -> etree.Element:
        return self._tree.getroot()

    def root_children(self, object_type: str) -> tuple[etree.Element, ...]:
        return self.members(self.root, object_type)

    def members(self, parent: etree.Element | None, object_type: str) -> tuple[etree.Element, ...]:
        # A shared caller may reorder rows without changing the row count. A
        # cached tuple must never decide which resource a numeric link names.
        live = object_type in _RESOURCES and self._shared()
        if not live:
            existing = self._members.get(parent, {}).get(object_type)
            if existing is not None:
                return existing
        candidates = self._tree.iter() if parent is None else iter(parent)
        items = tuple(
            element
            for element in candidates
            if isinstance(element.tag, str) and SPEC_ID_BY_XML_TAG.get(element.tag) == object_type
        )
        if live:
            return items
        # A caller can still navigate a detached subtree. Do not keep it alive.
        if parent is not None:
            root = parent
            while (ancestor := root.getparent()) is not None:
                root = ancestor
            if root is not self._tree.getroot():
                return items
        self._members.setdefault(parent, {})[object_type] = items
        return items


class CollectionView(LiveHandle):
    """Expose writable XML on each lookup, even when this view predates an edit."""

    __slots__ = ("_index", "_expose", "_check")

    def __init__(
        self, index: MemberIndex, expose: Callable[[], None], check: Callable[[], None]
    ) -> None:
        self._index = index
        self._expose = expose
        self._check = check

    @property
    def root(self) -> etree.Element:
        self._expose()
        return self._index.root

    def root_children(self, object_type: str) -> tuple[etree.Element, ...]:
        self._expose()
        return self._index.root_children(object_type)

    def members(self, parent: etree.Element | None, object_type: str) -> tuple[etree.Element, ...]:
        self._expose()
        return self._index.members(parent, object_type)

    def positions(self, parent: etree.Element, object_type: str) -> Mapping[etree.Element, int]:
        self._expose()
        return MappingProxyType(dict(self._index.positions(parent, object_type)))

    def append_state(self, parent: etree.Element) -> frozenset[int] | None:
        self._check()
        return self._index.append_state(parent)
