"""Small typed descriptor interfaces consumed by generated model classes."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Generic, Never, Self, TypeVar, overload

from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.models import CDXMLElement

T = TypeVar("T")
Input = TypeVar("Input")


class FieldDescriptor(Generic[T]):
    """Typed declaration for one XML attribute."""

    def __init__(self, property_id: str) -> None:
        self.property_id = property_id

    @overload
    def __get__(self, instance: None, owner: type[CDXMLElement] | None = None) -> Self: ...

    @overload
    def __get__(self, instance: CDXMLElement, owner: type[CDXMLElement] | None = None) -> T: ...

    def __get__(
        self, instance: CDXMLElement | None, owner: type[CDXMLElement] | None = None
    ) -> T | Self:
        if instance is None:
            return self
        return instance.__cdxml_read_field__(self)


class ReadOnlyField(FieldDescriptor[T]):
    """Document IDs can be changed only through document.rename_id()."""

    def __set__(self, instance: CDXMLElement, value: Never) -> None:
        instance.__cdxml_write_field__(self, value)


class Field(FieldDescriptor[T]):
    """A writable typed declaration."""

    def __set__(self, instance: CDXMLElement, value: T) -> None:
        instance.__cdxml_write_field__(self, value)


class InputField(Field[T], Generic[T, Input]):
    """Read a decoded value and accept additional input forms when assigning it."""

    # Keep the asymmetric accessors together. Otherwise Pyright narrows subsequent
    # reads to the raw input (e.g. list[Node]) instead of the decoded value.
    @overload
    def __get__(self, instance: None, owner: type[CDXMLElement] | None = None) -> Self: ...

    @overload
    def __get__(self, instance: CDXMLElement, owner: type[CDXMLElement] | None = None) -> T: ...

    def __get__(
        self, instance: CDXMLElement | None, owner: type[CDXMLElement] | None = None
    ) -> T | Self:
        return super().__get__(instance, owner)

    def __set__(self, instance: CDXMLElement, value: T | Input) -> None:
        instance.__cdxml_write_field__(self, value)


class RefField(Field[T]):
    """Typed declaration for an XML object-ID reference."""


class RequiredRefListField(InputField[tuple[T, ...], Sequence[T]]):
    """Read immutable snapshots and accept ordered references from any sequence."""


class RefListField(InputField[tuple[T, ...], Sequence[T] | None]):
    """An optional reference list can also be cleared by assigning None."""


class ResourceRefField(Field[T], Generic[T]):
    """Typed descriptor resolving a scalar resource link in its own scope."""

    @overload
    def __get__(self, instance: None, owner: type[CDXMLElement] | None = None) -> Self: ...

    @overload
    def __get__(self, instance: CDXMLElement, owner: type[CDXMLElement] | None = None) -> T: ...

    def __get__(
        self, instance: CDXMLElement | None, owner: type[CDXMLElement] | None = None
    ) -> T | ResourceRefField[T]:
        if instance is None:
            return self
        return instance.__cdxml_read_resource_field__(self)

    def __set__(self, instance: CDXMLElement, value: T) -> None:
        instance.__cdxml_write_resource_field__(self, value)


class CollectionView(LiveHandle, Generic[T]):
    """Live navigation shared by global views and parent-scoped collections."""

    __slots__ = ()

    def __iter__(self) -> Iterator[T]:
        raise NotImplementedError("XML-backed collections are not initialized")

    def __len__(self) -> int:
        raise NotImplementedError("XML-backed collections are not initialized")

    @overload
    def __getitem__(self, index: int) -> T: ...

    @overload
    def __getitem__(self, index: slice) -> list[T]: ...

    def __getitem__(self, index: int | slice) -> T | list[T]:
        raise NotImplementedError("XML-backed collections are not initialized")

    def all(self) -> list[T]:
        raise NotImplementedError("XML-backed collections are not initialized")


if TYPE_CHECKING:
    from cdxml_om._generated.creation import Creation as _Creation
else:

    class _Creation(Generic[T]):
        __slots__ = ()

        def create(self, **values: object) -> T:
            return self._create_many((values,))[0]

        def create_many(self, values: Iterable[Mapping[str, object]]) -> list[T]:
            """Insert one ordered batch atomically, returning wrappers in input order."""
            return self._create_many(values)


class ElementCollection(CollectionView[T], _Creation[T]):
    """A typed child collection owned by a specific parent."""

    __slots__ = ()

    def _create_many(self, values: Iterable[Mapping[str, object]]) -> list[T]:
        raise NotImplementedError("XML-backed collections are not initialized")

    def remove(self, value: T) -> None:
        raise NotImplementedError("XML-backed collections are not initialized")


class ChildCollection(Generic[T]):
    """Typed declaration for a child-object collection."""

    def __init__(self, object_type: str, collection_name: str) -> None:
        self.object_type = object_type
        self.collection_name = collection_name

    @overload
    def __get__(self, instance: None, owner: type[CDXMLElement] | None = None) -> Self: ...

    @overload
    def __get__(
        self, instance: CDXMLElement, owner: type[CDXMLElement] | None = None
    ) -> ElementCollection[T]: ...

    def __get__(
        self, instance: CDXMLElement | None, owner: type[CDXMLElement] | None = None
    ) -> ChildCollection[T] | ElementCollection[T]:
        if instance is None:
            return self
        return instance.__cdxml_read_collection__(self)


__all__ = [
    "ChildCollection",
    "CollectionView",
    "ElementCollection",
    "Field",
    "FieldDescriptor",
    "InputField",
    "ReadOnlyField",
    "RefField",
    "RefListField",
    "RequiredRefListField",
    "ResourceRefField",
]
