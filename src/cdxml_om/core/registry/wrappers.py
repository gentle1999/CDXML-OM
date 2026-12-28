"""Dispatch exact XML tag spellings and cache wrapper identity per document."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING
from weakref import WeakValueDictionary

from lxml import etree

from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.models import CDXMLElement, UnknownElement
from cdxml_om.core.schema.bindings import SPEC_ID_BY_XML_TAG

if TYPE_CHECKING:
    from cdxml_om.core.document import CDXMLDocument


class ModelRegistry(Mapping[str, type[CDXMLElement]]):
    """Read-only registry of exact canonical XML tags and declared aliases."""

    __slots__ = ()

    def __getitem__(self, xml_tag: str) -> type[CDXMLElement]:
        return OBJECT_BY_SPEC_ID[SPEC_ID_BY_XML_TAG[xml_tag]]

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(SPEC_ID_BY_XML_TAG))

    def __len__(self) -> int:
        return len(SPEC_ID_BY_XML_TAG)

    def for_tag(self, xml_tag: str) -> type[CDXMLElement] | None:
        spec_id = SPEC_ID_BY_XML_TAG.get(xml_tag)
        return OBJECT_BY_SPEC_ID[spec_id] if spec_id is not None else None


MODEL_REGISTRY = ModelRegistry()


def _model(element: etree.Element) -> type[CDXMLElement]:
    tag = element.tag
    if not isinstance(tag, str):
        return UnknownElement
    return MODEL_REGISTRY.for_tag(tag) or UnknownElement


class WrapperCache:
    """Retain a unique wrapper while it is in use, including detached subtrees."""

    __slots__ = ("_document", "_values")

    def __init__(self, document: CDXMLDocument) -> None:
        self._document = document
        self._values: WeakValueDictionary[etree.Element, CDXMLElement] = WeakValueDictionary()

    def wrap(self, element: etree.Element) -> CDXMLElement:
        wrapper = self._values.get(element)
        if wrapper is None:
            # A second reader may have bound this element between the miss
            # and the claim. Never displace an existing live handle.
            with self._document.__cdxml_operation__():
                wrapper = self._values.get(element)
                if wrapper is None:
                    wrapper = _model(element).__cdxml_bind__(self._document, element)
                    self._values[element] = wrapper
        return wrapper

    def existing(self, root: etree.Element) -> Iterator[CDXMLElement]:
        """Visit retained objects without constructing wrappers for untouched XML."""
        for element in root.iter():
            if (wrapper := self._values.get(element)) is not None:
                yield wrapper

    def refresh(self, element: etree.Element) -> None:
        """Retagging invalidates only wrappers whose model type changed."""
        wrapper = self._values.get(element)
        if wrapper is not None and type(wrapper) is not _model(element):
            del self._values[element]
