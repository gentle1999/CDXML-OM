"""XML-backed base types for generated CDXML declarations."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Self, TypeVar, cast

from lxml import etree

from cdxml_om.core.errors import MutationError
from cdxml_om.core.handles import LiveHandle

if TYPE_CHECKING:
    from cdxml_om.core.document import CDXMLDocument
    from cdxml_om.core.editing.geometry import GeometryEditor
    from cdxml_om.core.fields import (
        ChildCollection,
        ElementCollection,
        FieldDescriptor,
        ResourceRefField,
    )

T = TypeVar("T")


class CheckedIterator(LiveHandle, Iterator[T]):
    """Check a resumed cursor before consuming a row or closing its generator."""

    __slots__ = ("_rows", "_check")

    def __init__(self, rows: Iterator[T], check: Callable[[], None]) -> None:
        self._rows = rows
        self._check = check

    def __next__(self) -> T:
        self._check()
        return next(self._rows)


class CDXMLElement(LiveHandle):
    """A stable typed view over one element in a retained XML tree."""

    __slots__ = ("_document", "_element", "__weakref__")

    if TYPE_CHECKING:
        _document: CDXMLDocument
        _element: etree.Element

    def __new__(cls, document: CDXMLDocument, element: etree.Element) -> Self:
        """Direct construction uses the same identity map as document navigation."""
        wrapper = document.wrap(element)
        if not isinstance(wrapper, cls):
            raise MutationError(
                f"expected a {cls.__name__} wrapper, found {type(wrapper).__name__}"
            )
        return wrapper

    @classmethod
    def __cdxml_bind__(cls, document: CDXMLDocument, element: etree.Element) -> Self:
        """Allocate only after the registry has verified ownership and dispatched the tag."""
        wrapper = object.__new__(cls)
        wrapper._document = document
        wrapper._element = element
        return wrapper

    def __cdxml_unwrap__(self) -> etree.Element:
        """Internal access for operations that keep the document indexes synchronized."""
        return self._element

    def __cdxml_read_field__(self, descriptor: FieldDescriptor[T]) -> T:
        return cast(T, self._document.__cdxml_field__(self, descriptor.property_id))

    def _writable_element(self) -> etree.Element:
        # A raw retag can leave some descriptors valid on both generated types.
        if self._document.wrap(self._element) is not self:
            raise MutationError("edited wrapper is stale after a raw XML retag; reacquire it")
        return self._element

    def __cdxml_write_field__(self, descriptor: FieldDescriptor[T], value: object) -> None:
        self._document.write_field(self._writable_element(), descriptor.property_id, value)

    def __cdxml_read_resource_field__(self, descriptor: ResourceRefField[T]) -> T:
        return cast(
            T,
            self._document.read_resource_field(self._element, descriptor.property_id),
        )

    def __cdxml_write_resource_field__(self, descriptor: ResourceRefField[T], value: T) -> None:
        self._document.write_resource_field(self._writable_element(), descriptor.property_id, value)

    def __cdxml_read_collection__(self, descriptor: ChildCollection[T]) -> ElementCollection[T]:
        return cast(
            "ElementCollection[T]",
            self._document.read_collection(self._writable_element(), descriptor.object_type),
        )

    @property
    def document(self) -> CDXMLDocument:
        return self._document

    @property
    def geometry(self) -> GeometryEditor:
        """Edit the component through its live page geometry."""
        return self._document.geometry(self)

    @property
    def raw_element(self) -> etree.Element:
        """The original lxml node. Call reindex() after editing it directly."""
        self._document.__cdxml_expose_xml__()
        return self._element

    @property
    def xml_tag(self) -> str:
        self._document.__cdxml_check_structure__(self)
        tag = self._element.tag
        return tag if isinstance(tag, str) else ""

    @property
    def id_text(self) -> str | None:
        """Source spelling of the ID for diagnostics, even if decoding would fail."""
        self._document.__cdxml_check_unrestricted__()
        return self._element.get("id")

    def is_explicit(self, field: FieldDescriptor[T]) -> bool:
        """Whether this field has a stored value before applying schema defaults.

        Pass the class descriptor, for example `text.is_explicit(Text.justification)`.
        This checks ownership and aliases without decoding or resolving a reference.
        An empty attribute counts as present. Text needs at least one character.
        """
        return self._document.field_is_explicit(self._element, field.property_id)

    def has_extra_data(self, *allowed_fields: str) -> bool:
        """Check for data beyond the given property IDs on this one component.

        Includes undeclared attributes, unexpected mixed content, comments,
        processing instructions and unknown children. Callers are responsible
        for checking the declared children they intend to replace separately.
        """
        return self._document.__cdxml_extra_data__(self, allowed_fields)

    @property
    def raw_attributes(self) -> Mapping[str, str]:
        """A read-only snapshot of all attributes, including unknown ones."""
        return MappingProxyType(self._document.__cdxml_attributes__(self))

    @property
    def parent(self) -> CDXMLElement | None:
        self._document.__cdxml_check_parent__(self)
        return self.__cdxml_parent__()

    def __cdxml_parent__(self) -> CDXMLElement | None:
        """Resolve ownership without recursively requesting a public navigation read."""
        self._document.__cdxml_check_access__()
        parent = self._element.getparent()
        return self._document.wrap(parent) if parent is not None else None

    def __cdxml_has_children__(self) -> bool:
        """Check for an element child without materializing every wrapper."""
        self._document.__cdxml_observe_children__(self)
        return any(isinstance(child.tag, str) for child in self._element)

    def iter_children(self) -> Iterator[CDXMLElement]:
        """Yield typed children in document order without wrapping unvisited siblings."""
        return CheckedIterator(
            self._iter_children(), lambda: self._document.__cdxml_check_structure__(self)
        )

    def _iter_children(self) -> Iterator[CDXMLElement]:
        self._document.__cdxml_observe_children__(self)
        for child in self._element:
            if isinstance(child.tag, str):
                yield self._document.wrap(child)

    @property
    def children(self) -> tuple[CDXMLElement, ...]:
        return tuple(self.iter_children())

    @property
    def text(self) -> str | None:
        self._document.__cdxml_check_unrestricted__()
        return self._element.text

    @property
    def tail(self) -> str | None:
        self._document.__cdxml_check_unrestricted__()
        return self._element.tail

    def raw_reference_id(self, property_id: str) -> int | tuple[int, ...] | None:
        """Read the encoded ID(s) for a schema-declared reference without resolving them."""
        return self._document.raw_reference_id(self._element, property_id)

    def raw_reference_ids(self, property_id: str) -> tuple[int, ...] | None:
        """Read raw IDs for a many-valued reference, without resolving targets."""
        value = self._document.raw_reference_id(self._element, property_id)
        if value is None:
            return None
        if isinstance(value, int):
            raise ValueError(f"{property_id!r} is not a many-valued reference")
        return value

    @property
    def plain_text(self) -> str:
        """Concatenate descendant CDXML rich-text run character data."""
        self._document.__cdxml_observe_text__(self)
        return "".join(
            text
            for child in self._element.iter()
            if isinstance(child.tag, str) and child.tag == "s"
            for text in child.itertext()
        )


unwrap = CDXMLElement.__cdxml_unwrap__


class UnknownElement(CDXMLElement):
    """Navigable wrapper for tags absent from the exact generated registry."""

    __slots__ = ()

    @property
    def id(self) -> int | None:
        """Decoded common object ID when an unknown element has that attribute."""
        raw_value = self.id_text
        if raw_value is None:
            return None
        return cast(int, self._document.decode_value("common.id", raw_value, self._element))


__all__ = ["CDXMLElement", "UnknownElement"]
