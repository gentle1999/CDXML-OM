"""Exact tag dispatch and identity-preserving document object indexes."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeVar, cast

from lxml import etree

from cdxml_om._generated.schema_metadata import DATATYPE_METADATA, OBJECT_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_XML_TAG
from cdxml_om.core.attributes import read_property_attribute
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.models import CDXMLElement, UnknownElement

if TYPE_CHECKING:
    from cdxml_om.core.document import CDXMLDocument

T = TypeVar("T", bound=CDXMLElement)
_SPEC_ID_BY_MODEL = {
    OBJECT_BY_XML_TAG[metadata.xml_tag]: spec_id
    for spec_id, metadata in OBJECT_METADATA.items()
    if metadata.xml_tag in OBJECT_BY_XML_TAG
}
_SPEC_ID_BY_XML_TAG = {metadata.xml_tag: spec_id for spec_id, metadata in OBJECT_METADATA.items()}
_ID_PROPERTY_BY_SPEC_ID: dict[str, str | None] = {}
_REFERENCE_PROPERTIES_BY_SPEC_ID: dict[str, tuple[str, ...]] = {}
for _spec_id, _metadata in OBJECT_METADATA.items():
    _ID_PROPERTY_BY_SPEC_ID[_spec_id] = next(
        (
            property_id
            for property_id, prop in _metadata.properties.items()
            if prop.name == "id" and prop.datatype == "object_id"
        ),
        None,
    )
    _REFERENCE_PROPERTIES_BY_SPEC_ID[_spec_id] = tuple(
        property_id
        for property_id, prop in _metadata.properties.items()
        if prop.reference_target is not None
    )


@dataclass(frozen=True, slots=True)
class ObjectReference:
    """One parseable raw reference property targeting a document ID."""

    source: CDXMLElement
    property_id: str
    target_id: int


class ModelRegistry(Mapping[str, type[CDXMLElement]]):
    """Read-only registry matching XML tags exactly (including namespaces)."""

    __slots__ = ()

    def __getitem__(self, xml_tag: str) -> type[CDXMLElement]:
        return OBJECT_BY_XML_TAG[xml_tag]

    def __iter__(self) -> Iterator[str]:
        return iter(OBJECT_BY_XML_TAG)

    def __len__(self) -> int:
        return len(OBJECT_BY_XML_TAG)

    def for_tag(self, xml_tag: str) -> type[CDXMLElement] | None:
        return OBJECT_BY_XML_TAG.get(xml_tag)


MODEL_REGISTRY = ModelRegistry()


class ObjectRegistry:
    """Cache wrapper identity and maintain document ID/reference indexes.

    ID indexes contain only generated objects with document scope. Local
    resources and undeclared XML stay outside that namespace. Index state is
    built once from the retained tree, then updated by typed mutations. Raw
    lxml edits require an explicit :meth:`reindex` before indexed lookups.
    """

    __slots__ = (
        "_document",
        "_tree",
        "_wrappers",
        "_by_id",
        "_duplicate_ids",
        "_id_by_element",
        "_refs_by_target_id",
        "_refs_by_source",
    )

    def __init__(self, document: CDXMLDocument, tree: etree.ElementTree) -> None:
        self._document = document
        self._tree = tree
        self._wrappers: dict[etree.Element, CDXMLElement] = {}
        self._by_id: dict[int, etree.Element] = {}
        self._duplicate_ids: dict[int, dict[etree.Element, None]] = {}
        self._id_by_element: dict[etree.Element, int] = {}
        self._refs_by_target_id: dict[int, dict[tuple[etree.Element, str], None]] = {}
        self._refs_by_source: dict[etree.Element, dict[str, tuple[int, ...]]] = {}
        self.reindex()

    def wrap(self, element: etree.Element) -> CDXMLElement:
        wrapper = self._wrappers.get(element)
        if wrapper is not None:
            return wrapper
        model = MODEL_REGISTRY.for_tag(element.tag) if isinstance(element.tag, str) else None
        if model is None and element.tag == "CDXML" and element.getparent() is None:
            wrapper_type = CDXMLElement
        else:
            wrapper_type = model or UnknownElement
        wrapper = wrapper_type(self._document, element)
        self._wrappers[element] = wrapper
        return wrapper

    def reindex(self) -> None:
        """Rebuild ID and reverse-reference indexes after raw lxml edits."""
        self._by_id.clear()
        self._duplicate_ids.clear()
        self._id_by_element.clear()
        self._refs_by_target_id.clear()
        self._refs_by_source.clear()
        for element in self._tree.iter():
            if isinstance(element.tag, str):
                self._index_element(element)

    def index_subtree(self, root: etree.Element) -> None:
        """Index all modeled IDs/references in a newly attached typed subtree."""
        for element in root.iter():
            if isinstance(element.tag, str):
                self._index_element(element)

    def unindex_subtree(self, root: etree.Element) -> None:
        """Remove all ID/reference entries in a subtree before typed detachment."""
        for element in root.iter():
            if isinstance(element.tag, str):
                self._unindex_element(element)

    def update_property(self, element: etree.Element, property_id: str) -> None:
        """Synchronize one ID or reference property after its DOM write."""
        if not isinstance(element.tag, str):
            return
        spec_id = _SPEC_ID_BY_XML_TAG.get(element.tag)
        if spec_id is None:
            return
        if property_id == _ID_PROPERTY_BY_SPEC_ID[spec_id]:
            self._remove_id(element)
            self._index_id(element, spec_id)
        if property_id in _REFERENCE_PROPERTIES_BY_SPEC_ID[spec_id]:
            self._remove_reference_property(element, property_id)
            self._index_reference_property(element, property_id)

    def _index_element(self, element: etree.Element) -> None:
        self._unindex_element(element)
        if not isinstance(element.tag, str):
            return
        self._refresh_cached_wrapper_type(element)
        spec_id = _SPEC_ID_BY_XML_TAG.get(element.tag)
        if spec_id is None:
            return
        self._index_id(element, spec_id)
        for property_id in _REFERENCE_PROPERTIES_BY_SPEC_ID[spec_id]:
            self._index_reference_property(element, property_id)

    def _refresh_cached_wrapper_type(self, element: etree.Element) -> None:
        wrapper = self._wrappers.get(element)
        if wrapper is None:
            return
        model = MODEL_REGISTRY.for_tag(element.tag) if isinstance(element.tag, str) else None
        if model is None and element.tag == "CDXML" and element.getparent() is None:
            expected_type: type[CDXMLElement] = CDXMLElement
        else:
            expected_type = model or UnknownElement
        if type(wrapper) is not expected_type:
            # Retagging is a raw-tree escape hatch and can change the generated
            # model. Drop only that stale wrapper; other element identities stay
            # cached and stable.
            self._wrappers.pop(element, None)

    def _index_id(self, element: etree.Element, spec_id: str) -> None:
        metadata = OBJECT_METADATA[spec_id]
        property_id = _ID_PROPERTY_BY_SPEC_ID[spec_id]
        if metadata.id_scope != "document" or property_id is None:
            return
        prop = metadata.properties[property_id]
        try:
            raw_id, _ = read_property_attribute(element, prop, property_id)
            candidate = decode_property_value(property_id, raw_id) if raw_id is not None else None
        except CodecError:
            return
        if not isinstance(candidate, int) or isinstance(candidate, bool):
            return
        self._id_by_element[element] = candidate
        duplicates = self._duplicate_ids.get(candidate)
        if duplicates is not None:
            duplicates[element] = None
            return
        previous = self._by_id.pop(candidate, None)
        if previous is None:
            self._by_id[candidate] = element
        else:
            self._duplicate_ids[candidate] = {previous: None, element: None}

    def _remove_id(self, element: etree.Element) -> None:
        object_id = self._id_by_element.pop(element, None)
        if object_id is None:
            return
        duplicates = self._duplicate_ids.get(object_id)
        if duplicates is not None:
            duplicates.pop(element, None)
            if len(duplicates) == 1:
                remaining = next(iter(duplicates))
                del self._duplicate_ids[object_id]
                self._by_id[object_id] = remaining
            elif not duplicates:
                del self._duplicate_ids[object_id]
        elif self._by_id.get(object_id) is element:
            del self._by_id[object_id]

    def _index_reference_property(self, element: etree.Element, property_id: str) -> None:
        spec_id = _SPEC_ID_BY_XML_TAG.get(element.tag) if isinstance(element.tag, str) else None
        if spec_id is None:
            return
        prop = OBJECT_METADATA[spec_id].properties[property_id]
        try:
            raw_value, _ = read_property_attribute(element, prop, property_id)
            value = (
                decode_property_value(
                    property_id,
                    raw_value,
                    context_attributes=dict(element.attrib),
                )
                if raw_value is not None
                else None
            )
        except CodecError:
            return
        values: tuple[object, ...] = (
            cast(tuple[object, ...], value) if isinstance(value, tuple) else (value,)
        )
        target_ids = tuple(
            dict.fromkeys(
                item
                for item in values
                if isinstance(item, int)
                and not isinstance(item, bool)
                and item != prop.reference_null_sentinel
            )
        )
        if not target_ids:
            return
        self._refs_by_source.setdefault(element, {})[property_id] = target_ids
        for target_id in target_ids:
            self._refs_by_target_id.setdefault(target_id, {})[(element, property_id)] = None

    def _remove_reference_property(self, element: etree.Element, property_id: str) -> None:
        properties = self._refs_by_source.get(element)
        target_ids = properties.pop(property_id, ()) if properties is not None else ()
        for target_id in target_ids:
            sources = self._refs_by_target_id.get(target_id)
            if sources is None:
                continue
            sources.pop((element, property_id), None)
            if not sources:
                self._refs_by_target_id.pop(target_id, None)
        if properties is not None and not properties:
            self._refs_by_source.pop(element, None)

    def _unindex_element(self, element: etree.Element) -> None:
        self._remove_id(element)
        for property_id in tuple(self._refs_by_source.get(element, ())):
            self._remove_reference_property(element, property_id)

    @staticmethod
    def _validate_object_id(object_id: int) -> None:
        datatype = DATATYPE_METADATA["object_id"]
        if datatype.minimum is not None and object_id < datatype.minimum:
            raise ValueError(f"object ID must be at least {datatype.minimum}")
        if datatype.maximum is not None and object_id > datatype.maximum:
            raise ValueError(f"object ID must be at most {datatype.maximum}")

    def by_id(
        self,
        object_id: object,
        model_type: type[T] | None = None,
    ) -> T | CDXMLElement | None:
        if isinstance(object_id, bool) or not isinstance(object_id, int):
            raise TypeError("object ID lookup requires an integer (not bool)")
        self._validate_object_id(object_id)
        duplicates = self._duplicate_ids.get(object_id)
        if duplicates is not None:
            raise ReferenceResolutionError(
                f"object ID {object_id} is ambiguous across {len(duplicates)} XML elements"
            )
        element = self._by_id.get(object_id)
        if element is None:
            return None
        wrapper = self.wrap(element)
        if model_type is not None and not isinstance(wrapper, model_type):
            return None
        if model_type is not None:
            return cast(T, wrapper)
        return wrapper

    def elements_by_id(self, object_id: int) -> tuple[etree.Element, ...]:
        """Return all indexed document-scoped nodes with this valid ID."""
        self._validate_object_id(object_id)
        duplicates = self._duplicate_ids.get(object_id)
        if duplicates is not None:
            return tuple(duplicates)
        element = self._by_id.get(object_id)
        return () if element is None else (element,)

    def document_id_for(self, element: etree.Element) -> int | None:
        """Return an element's currently indexed document-scoped ID, if any."""
        return self._id_by_element.get(element)

    def references_to(self, target: CDXMLElement) -> tuple[ObjectReference, ...]:
        """List indexed parseable raw references matching a wrapper's current ID."""
        if target.document is not self._document:
            raise MutationError("reference target belongs to a different document")
        if self.wrap(target.raw_element) is not target:
            raise MutationError(
                "reference target wrapper is stale after a raw XML retag; "
                "reacquire it after reindex"
            )
        spec_id = _SPEC_ID_BY_MODEL.get(type(target))
        if spec_id is None or OBJECT_METADATA[spec_id].id_scope != "document":
            raise MutationError("reference target has no document-scoped object ID")
        property_id = _ID_PROPERTY_BY_SPEC_ID[spec_id]
        if property_id is None:
            raise MutationError("reference target model has no object ID property")
        prop = OBJECT_METADATA[spec_id].properties[property_id]
        try:
            raw_id, _ = read_property_attribute(target.raw_element, prop, property_id)
            target_id = decode_property_value(property_id, raw_id) if raw_id is not None else None
        except CodecError:
            return ()
        if not isinstance(target_id, int) or isinstance(target_id, bool):
            return ()
        return tuple(
            ObjectReference(self.wrap(element), property_id, target_id)
            for element, property_id in self._refs_by_target_id.get(target_id, {})
        )


__all__ = ["MODEL_REGISTRY", "ModelRegistry", "ObjectReference", "ObjectRegistry"]
