"""Lazy typed collection views over a shared structural index."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import TYPE_CHECKING, TypeVar, overload

from lxml import etree

from cdxml_om.core.editing.inputs import snapshot
from cdxml_om.core.errors import MutationError
from cdxml_om.core.fields import ElementCollection
from cdxml_om.core.models import CDXMLElement, CheckedIterator
from cdxml_om.core.schema.bindings import spec_id_for

if TYPE_CHECKING:
    from cdxml_om.core.editing.tree import TreeEditor
    from cdxml_om.core.registry import ObjectRegistry

T = TypeVar("T", bound=CDXMLElement)


class XMLBackedCollection(ElementCollection[T]):
    """A live collection. Each iterator takes a snapshot of membership only."""

    __slots__ = ("_objects", "_editor", "_parent", "_type", "_model", "_name", "_owner_spec")

    def __init__(
        self,
        objects: ObjectRegistry,
        editor: TreeEditor,
        parent: etree.Element | None,
        object_type: str,
        model: type[T],
        name: str,
    ) -> None:
        self._objects = objects
        self._editor = editor
        self._parent = parent
        self._owner_spec = spec_id_for(parent) if parent is not None else None
        self._type = object_type
        self._model = model
        self._name = name

    def _members(self) -> tuple[etree.Element, ...]:
        # Membership is cached lazily. Keep an in-flight scan from installing
        # stale rows after an intervening writer invalidated the table.
        with self._objects.__cdxml_operation__():
            self._editor.observe_collection(self._parent, self._type)
            return self._objects.__cdxml_collections__.members(self._parent, self._type)

    def _wrap(self, element: etree.Element) -> T:
        wrapper = self._objects.wrap(element)
        if not isinstance(wrapper, self._model):
            raise RuntimeError(f"registry mismatch for {element.tag!r}")
        return wrapper

    def __iter__(self) -> Iterator[T]:
        return CheckedIterator(
            map(self._wrap, self._members()),
            lambda: self._editor.check_collection(self._parent, self._type),
        )

    def __len__(self) -> int:
        return len(self._members())

    @overload
    def __getitem__(self, index: int) -> T: ...

    @overload
    def __getitem__(self, index: slice) -> list[T]: ...

    def __getitem__(self, index: int | slice) -> T | list[T]:
        items = self._members()
        if isinstance(index, slice):
            return [self._wrap(item) for item in items[index]]
        return self._wrap(items[index])

    def all(self) -> list[T]:
        return list(self)

    def _writable_parent(self, operation: str) -> etree.Element:
        self._objects.check_access()
        if self._parent is None:
            raise MutationError(
                f"document-wide collections are navigational; {operation} via parent"
            )
        if spec_id_for(self._parent) != self._owner_spec:
            raise MutationError("collection owner is stale after a raw XML retag; reacquire it")
        return self._parent

    def _create_many(self, values: Iterable[Mapping[str, object]]) -> list[T]:
        # A generator can reuse a mutable row or change the document while yielding.
        with self._objects.__cdxml_operation__():
            items = [snapshot(row) for row in values]
            parent = self._writable_parent("create")
            with self._editor.collection_edit():
                created = self._editor.create_many(parent, self._type, self._name, items)
        result: list[T] = []
        for child in created:
            if not isinstance(child, self._model):
                raise RuntimeError(f"registry mismatch for {child.xml_tag!r}")
            result.append(child)
        return result

    def remove(self, value: T) -> None:
        with self._editor.collection_edit():
            self._editor.remove_child(self._writable_parent("remove"), self._type, value)


__all__ = ["XMLBackedCollection"]
