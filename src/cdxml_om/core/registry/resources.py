"""Table-local identities and explicit resource users in the retained XML."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Set
from contextlib import ExitStack

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.ids import IdRegistry
from cdxml_om.core.ids.allocator import require_integer
from cdxml_om.core.registry.links import LinkIndex, LinkSource
from cdxml_om.core.schema.bindings import RESOURCE_LINKS, RESOURCE_PROPERTIES, RESOURCE_TARGETS


class ResourceIndex:
    """Keep local IDs separate from document IDs and color positions.

    Malformed numeric links are tracked without rejecting the document on load.
    An edit which needs to interpret those links must fail before changing XML.
    """

    __slots__ = ("_ids", "_links", "_by_property")

    def __init__(self, ids: IdRegistry) -> None:
        self._ids = ids
        self._links = {target: LinkIndex() for target in RESOURCE_LINKS}
        self._by_property = {key: self._links[target] for key, target in RESOURCE_TARGETS.items()}

    def clear(self) -> None:
        for links in self._links.values():
            links.clear()

    def values(self, target: str) -> Set[int]:
        """Explicitly used IDs or positions, including dangling links."""
        return self._links[target].held_targets()

    def users(self, target: str, value: int) -> Iterable[LinkSource]:
        return self._links[target].incoming(value)

    def require_parseable(self, target: str) -> None:
        self._links[target].require_parseable()

    def local_rows(self, table: etree.Element, value: int) -> tuple[etree.Element, ...]:
        return self._ids.__cdxml_local_rows__(table, value)

    def validate_local(self, table: etree.Element, value: int) -> None:
        """Check a public lookup before exposing the retained resource rows."""
        if (manager := self._ids.current(table)) is not None:
            manager.validate(value, label="local ID")
        else:
            require_integer(value, label="local ID")

    def is_unique(self, row: etree.Element, value: int) -> bool:
        return self._ids.local_unique(row, value)

    def require_local_id(self, row: etree.Element, target: str, key: str) -> int:
        return self._ids.require_local_id(row, target, key)

    def add(self, element: etree.Element, spec_id: str) -> None:
        for key in RESOURCE_PROPERTIES[spec_id]:
            self._by_property[key].add_property(element, key)

    def remove(self, element: etree.Element) -> None:
        for links in self._links.values():
            links.remove(element)

    def preserve(self, element: etree.Element, spec: str, key: str | None, undo: ExitStack) -> None:
        if key is None:
            for links in self._links.values():
                links.preserve(element, None, undo)
        elif key in RESOURCE_PROPERTIES[spec]:
            self._by_property[key].preserve(element, key, undo)

    def update(self, element: etree.Element, spec_id: str, key: str) -> None:
        prop = OBJECT_METADATA[spec_id].properties[key]
        if prop.resource_reference is not None:
            self._by_property[key].remove_property(element, key)
            self._by_property[key].add_property(element, key)


class ResourceView(LiveHandle):
    """Keep numeric queries cheap and synchronize only when sharing XML nodes."""

    __slots__ = ("_index", "_expose", "_check")

    def __init__(
        self, index: ResourceIndex, expose: Callable[[], None], check: Callable[[], None]
    ) -> None:
        self._index = index
        self._expose = expose
        self._check = check

    def values(self, target: str) -> frozenset[int]:
        self._check()
        return frozenset(self._index.values(target))

    def users(self, target: str, value: int) -> tuple[LinkSource, ...]:
        self._check()
        require_integer(value, label="resource index")
        self._expose()
        return tuple(self._index.users(target, value))

    def local_rows(self, table: etree.Element, value: int) -> tuple[etree.Element, ...]:
        self._index.validate_local(table, value)
        self._expose()
        return self._index.local_rows(table, value)

    def require_parseable(self, target: str) -> None:
        self._check()
        self._index.require_parseable(target)

    def is_unique(self, row: etree.Element, value: int) -> bool:
        self._check()
        return self._index.is_unique(row, value)

    def require_local_id(self, row: etree.Element, target: str, key: str) -> int:
        self._check()
        return self._index.require_local_id(row, target, key)
