"""Exact tag dispatch and identity-preserving document object indexes."""

from __future__ import annotations

from collections.abc import Generator, Iterable, Iterator, Mapping, Set
from contextlib import AbstractContextManager, ExitStack, contextmanager
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING, Protocol, TypeVar, cast

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import ObjectMetadata
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.errors import MutationError
from cdxml_om.core.handles import LiveHandle, restore_writer
from cdxml_om.core.ids import IdRegistry
from cdxml_om.core.ids.index import ObjectIdentity
from cdxml_om.core.models import CDXMLElement, CheckedIterator, unwrap
from cdxml_om.core.registry.links import LinkIndex
from cdxml_om.core.registry.membership import CollectionView, MemberIndex
from cdxml_om.core.registry.resources import ResourceIndex, ResourceView
from cdxml_om.core.registry.versions import TreeVersions
from cdxml_om.core.registry.wrappers import WrapperCache
from cdxml_om.core.schema.annotations import (
    CONTENT,
    LINKS,
    REFERENCE_INPUTS,
    annotation_link,
    annotation_target,
    single_link,
)
from cdxml_om.core.schema.bindings import (
    ID_PROPERTY,
    REFERENCE_PROPERTIES,
    SPEC_ID_BY_MODEL,
    SPEC_ID_BY_XML_TAG,
    spec_id_for,
)
from cdxml_om.core.transactions import operation

if TYPE_CHECKING:
    from cdxml_om.core.document import CDXMLDocument
    from cdxml_om.geometry.coordinates.inputs import Fact

T = TypeVar("T", bound=CDXMLElement)
_Row = TypeVar("_Row")


class _XMLIterator(LiveHandle, Iterator[_Row]):
    """A lazy cursor can outlive reindex(). Synchronize before advancing it."""

    __slots__ = ("_objects", "_rows")

    def __init__(self, objects: ObjectRegistry, rows: Iterable[_Row]) -> None:
        self._objects = objects
        self._rows = iter(rows)

    def __next__(self) -> _Row:
        # A failed handoff must leave the next element available for a retry.
        self._objects.__cdxml_check_unrestricted__()
        if not self._objects.raw_exposed:
            self._objects.note_raw_access()
        return next(self._rows)


@dataclass(frozen=True, slots=True)
class ObjectReference:
    """One parseable raw reference property targeting a document ID."""

    source: CDXMLElement
    property_id: str
    target_id: int


class ProjectionInputs(Protocol):
    """Read paths a projection may use before delegating work to the native OM."""

    def require_field(self, owner: CDXMLElement, key: str) -> None: ...

    def follow(self, owner: CDXMLElement, key: str, value: CDXMLElement) -> None: ...

    def assigned(self, owner: CDXMLElement, key: str) -> None: ...

    def require_collection(self, owner: CDXMLElement | None, member: str) -> None: ...

    def require_geometry(self, owners: tuple[CDXMLElement, ...]) -> None: ...

    def require_structure(self, owner: CDXMLElement) -> None: ...

    def require_parent(self, owner: CDXMLElement) -> None: ...


class InputIndex(Protocol):
    """Decode typed attributes during the same traversal that indexes identities."""

    def imported(self, element: etree.Element, *, live: bool) -> Mapping[str, Fact]: ...
    def clear(self) -> None: ...
    def add(self, element: etree.Element, spec: str) -> None: ...
    def remove(self, element: etree.Element) -> None: ...
    def preserve(
        self, element: etree.Element, spec: str, key: str | None, undo: ExitStack
    ) -> None: ...
    def replace(self, element: etree.Element, spec: str, key: str) -> None: ...


class TransactionView(LiveHandle):
    """Observe the active document writer without handing out its undo stack."""

    __slots__ = ("_registry",)

    def __init__(self, registry: ObjectRegistry) -> None:
        self._registry = registry

    @property
    def active(self) -> bool:
        return self._registry.transaction is self

    def close(self) -> None:
        """Retained handles stay harmless after release. Only the writer can close."""
        if self.active:
            raise RuntimeError("close the active transaction through the document writer")


class ObjectRegistry(LiveHandle):
    """Cache wrapper identity and maintain document ID/reference indexes.

    ID indexes contain only generated objects with document scope. Local
    resources and undeclared XML stay outside that namespace. Index state is
    built once from the retained tree, then updated by typed mutations. Raw
    lxml edits require an explicit :meth:`reindex` before indexed lookups.
    """

    __slots__ = (
        "_document",
        "_inputs",
        "__cdxml_inputs__",
        "_transaction",
        "_view",
        "_savepoint",
        "_raw_exposed",
        "_xml_shared",
        "_tree",
        "_wrappers",
        "_ids",
        "collections",
        "__cdxml_collections__",
        "_references",
        "_annotations",
        "resources",
        "__cdxml_resources__",
        "__cdxml_versions__",
    )

    def __init__(
        self, document: CDXMLDocument, tree: etree.ElementTree, inputs: InputIndex
    ) -> None:
        self._document = document
        self._inputs = inputs
        self.__cdxml_inputs__: ProjectionInputs | None = None
        self._transaction: ExitStack | None = None
        self._view: TransactionView | None = None
        self._savepoint: ExitStack | None = None
        self._tree = tree
        self._wrappers = WrapperCache(document)
        self._raw_exposed = False
        self._xml_shared = False

        def shared() -> bool:
            return self._xml_shared

        self.__cdxml_versions__ = TreeVersions(tree, shared=shared)
        self._ids = IdRegistry(
            self._current_journal,
            exposed=shared,
            users=lambda kind: self.__cdxml_resources__.values(kind),
        )
        self.__cdxml_collections__ = MemberIndex(tree, shared=shared)
        self.collections = CollectionView(
            self.__cdxml_collections__,
            document.__cdxml_expose_xml__,
            self.__cdxml_check_unrestricted__,
        )
        self._references = LinkIndex()
        # Reserved annotations describe gesture ownership, not ordinary ink edges.
        self._annotations = {kind: LinkIndex() for kind in LINKS.values()}
        self.__cdxml_resources__ = ResourceIndex(self.ids)
        self.resources = ResourceView(
            self.__cdxml_resources__,
            document.__cdxml_expose_xml__,
            self.__cdxml_check_unrestricted__,
        )
        self.__cdxml_reindex__()

    @property
    def ids(self) -> IdRegistry:
        self.__cdxml_check_unrestricted__()
        return self._ids

    @property
    def raw_exposed(self) -> bool:
        """Indexed values need live validation until an explicit reindex."""
        self.check_access()
        return self._raw_exposed

    def note_raw_access(self) -> None:
        self._document.__cdxml_expose_xml__()

    def __cdxml_note_raw_access__(self) -> None:
        self._raw_exposed = True
        # Reindex rebuilds the caches but cannot revoke a retained lxml handle.
        # Allocation and positional links must still guard against collisions.
        self._xml_shared = True

    def __cdxml_check_unrestricted__(self) -> None:
        """Only unscoped document operations may inspect global indexes or raw XML."""
        self.check_access()
        self.__cdxml_check_unscoped__()

    def __cdxml_check_unscoped__(self) -> None:
        """Transaction entry and status manage their own thread and lifecycle checks."""
        if self.__cdxml_inputs__ is not None:
            raise TypeError("undeclared projection input outside typed fields and collections")

    def _current_journal(self) -> ExitStack | None:
        # Allocators and cursors acquired before a callback still use this gate.
        self.__cdxml_check_unrestricted__()
        return self._savepoint if self._savepoint is not None else self._transaction

    def __cdxml_mutation_parent__(self, requested: ExitStack | None) -> ExitStack | None:
        """Nested edits belong to the active writer, never a caller-owned undo stack."""
        active = self._current_journal()
        if requested is not None and requested is not active:
            raise RuntimeError("mutation requires the active document journal")
        return active

    @property
    def transaction(self) -> TransactionView | None:
        self.check_access()
        return self._view

    @property
    def __cdxml_transaction__(self) -> ExitStack | None:
        """Guard even a registry or allocator captured before the transaction."""
        self.check_access()
        return self._transaction

    def __cdxml_set_transaction__(self, value: ExitStack | None) -> None:
        self.check_access()
        if value is not self._transaction:
            self._ids.__cdxml_transition__()
        self._view = TransactionView(self) if value is not None else None
        self._transaction = value

    @contextmanager
    def __cdxml_nested_transaction__(self, undo: ExitStack) -> Generator[None, None, None]:
        """Route writes to this level and restore the exact parent status handle."""
        self.__cdxml_check_unrestricted__()
        if self._transaction is None or self._savepoint is not None:
            raise RuntimeError("a savepoint requires an idle document transaction")
        parent, view = self._transaction, self._view

        def resume() -> None:
            # A reservation prepared on either side of a boundary must
            # never acquire a different lifetime upon release or rollback.
            if self._transaction is not parent:
                self.__cdxml_set_transaction__(parent)
            self._view = view

        with ExitStack() as recovery:
            recovery.callback(resume)
            try:
                self.__cdxml_set_transaction__(undo)
                yield
            finally:
                # The backup also covers a cancellation halfway through
                # switching the writer and the view back to the parent.
                resume()
                recovery.pop_all()

    @property
    def tree(self) -> etree.ElementTree:
        self._document.__cdxml_expose_xml__()
        return self._tree

    def before_change(self, append_to: etree.Element | None = None) -> None:
        """A structural or indexed edit requires the preceding geometry version."""
        self._require_write(append_to)
        self._document.__cdxml_before_change__(append_to)

    def changing(self, element: etree.Element, undo: ExitStack) -> None:
        """Preserve deferred local axes while their original inputs still exist."""
        self._require_write(element, undo)
        self._document.__cdxml_changing__(element, undo)

    @contextmanager
    def recording(self, undo: ExitStack) -> Generator[None, None, None]:
        """An arbitrary external undo stack must never take over document writes."""
        active = self._current_journal()
        if active is None or active is not undo:
            raise RuntimeError("recording requires the active transaction journal")
        with self._document.__cdxml_recording__(undo):
            yield

    @contextmanager
    def __cdxml_savepoint__(self, undo: ExitStack) -> Generator[None, None, None]:
        """A mutation's reservations and field writes share its own savepoint."""
        with self.__cdxml_indexing__(undo), self.recording(undo):
            yield

    @contextmanager
    def __cdxml_indexing__(self, undo: ExitStack) -> Generator[None, None, None]:
        """Authorize index updates only for the mutation or derived-link projection."""
        self.check_access()
        with restore_writer(self, "_savepoint"):
            self._savepoint = undo
            yield

    def _require_write(
        self, element: etree.Element | None = None, undo: ExitStack | None = None
    ) -> None:
        """A public transaction is not authority to bypass its typed editor."""
        self.check_access()
        if self._savepoint is None or (undo is not None and undo is not self._savepoint):
            raise RuntimeError("index changes require the active document mutation")
        if element is not None:
            self.ensure_attached(element, "index target")

    def changed(self, touched: set[etree.Element] | None = None) -> None:
        """Publish the changed hosts after the final registry writes succeed."""
        self._require_write()
        self._document.__cdxml_changed__(touched)

    def check_access(self) -> None:
        self._document.__cdxml_check_access__()

    def __cdxml_operation__(self) -> AbstractContextManager[None]:
        return self._document.__cdxml_operation__()

    def ensure_owned(self, element: etree.Element) -> None:
        """lxml keeps detached nodes in their original document until adoption."""
        self.check_access()
        if element.getroottree().getroot() is not self._tree.getroot():
            raise MutationError("XML element belongs to a different document")

    def attached(self, element: etree.Element) -> bool:
        self.check_access()
        ancestor = element
        while (parent := ancestor.getparent()) is not None:
            ancestor = parent
        return ancestor is self._tree.getroot()

    def ensure_attached(self, element: etree.Element, label: str) -> None:
        if not self.attached(element):
            raise MutationError(f"{label} is detached from this document")

    def require_current(self, target: CDXMLElement, label: str) -> tuple[str, ObjectMetadata]:
        self.check_access()
        if target.document is not self._document:
            raise MutationError(f"{label} belongs to a different document")
        if self.wrap(unwrap(target)) is not target:
            raise MutationError(f"{label} wrapper is stale after a raw XML retag; reacquire it")
        self.ensure_attached(unwrap(target), label)
        spec_id = spec_id_for(unwrap(target))
        if spec_id is None or type(target) is not OBJECT_BY_SPEC_ID[spec_id]:
            raise MutationError(f"{label} is not the current generated wrapper for its XML tag")
        return spec_id, OBJECT_METADATA[spec_id]

    def require_identity(self, target: CDXMLElement, label: str) -> ObjectIdentity:
        spec_id, _ = self.require_current(target, label)
        return self.ids.require_identity(unwrap(target), spec_id, label)

    def wrap(self, element: etree.Element) -> CDXMLElement:
        self.ensure_owned(element)
        return self._wrappers.wrap(element)

    def wrapped_subtree(self, root: etree.Element) -> Iterable[CDXMLElement]:
        """Objects still in use in an attached or recently detached subtree."""
        self.__cdxml_check_unrestricted__()
        self.ensure_owned(root)
        return CheckedIterator(self._wrappers.existing(root), self.__cdxml_check_unrestricted__)

    def reindex(self) -> None:
        """Refresh membership, ID reservations and references after raw lxml edits."""
        self._document.reindex()

    def __cdxml_reindex__(self) -> None:
        """Build the indexes on construction or after an explicit synchronized reindex."""
        self.__cdxml_collections__.clear()
        self._raw_exposed = False
        self.ids.__cdxml_begin_reindex__(self._tree.getroot())
        self._inputs.clear()
        self._references.clear()
        for index in self._annotations.values():
            index.clear()
        self.__cdxml_resources__.clear()
        for element in self._tree.iter():
            if isinstance(element.tag, str):
                self._index_element(element, imported=True)

    def candidates(self, model: type[CDXMLElement]) -> Iterable[etree.Element]:
        """Expose writable elements only after synchronizing the retained XML tree."""
        self._document.__cdxml_expose_xml__()
        rows = self.__cdxml_candidates__(model)
        # Exact models already return the complete tuple of live XML handles.
        return _XMLIterator(self, rows) if isinstance(rows, Iterator) else rows

    def __cdxml_candidates__(self, model: type[CDXMLElement]) -> Iterable[etree.Element]:
        """Filter generated models on the XML tag before materializing wrappers."""
        spec = SPEC_ID_BY_MODEL.get(model)
        if spec is None:
            return self._tree.iter()
        return self.__cdxml_collections__.members(None, spec)

    def index_subtree(self, root: etree.Element) -> None:
        """Index a newly attached subtree and invalidate affected memberships."""
        self._require_write(root)
        for element in root.iter():
            if isinstance(element.tag, str):
                spec = SPEC_ID_BY_XML_TAG.get(element.tag)
                if spec is not None:
                    self.__cdxml_collections__.invalidate(
                        element.getparent(), spec, inserted=element
                    )
                self._unindex_element(element)
                self._index_element(element)

    def preserve_subtree(self, root: etree.Element, undo: ExitStack, *, inserting: bool) -> None:
        """Keep the affected bindings and collections while parent links are still valid."""
        self._require_write(root, undo)
        members = self.__cdxml_collections__
        for element in root.iter():
            spec = spec_id_for(element)
            if spec is None:
                continue
            members.preserve_owner(element, undo)
            members.preserve(
                element.getparent(), spec, undo, inserted=element if inserting else None
            )
            if inserting:
                undo.callback(self._unindex_element, element)
            else:
                self._inputs.preserve(element, spec, None, undo)
                self._preserve_property(element, spec, None, undo)

    def __cdxml_imported__(self, element: etree.Element) -> Mapping[str, Fact]:
        """Baseline inputs for indexing a branch without activating its OM wrappers."""
        return self._inputs.imported(element, live=self.raw_exposed)

    def preserve_input(self, element: etree.Element, key: str, undo: ExitStack) -> None:
        self._require_write(element, undo)
        if (spec := spec_id_for(element)) is not None:
            self._inputs.preserve(element, spec, key, undo)

    def preserve_property(self, element: etree.Element, key: str, undo: ExitStack) -> None:
        self._require_write(element, undo)
        if (spec := spec_id_for(element)) is not None:
            self._preserve_property(element, spec, key, undo)

    def _preserve_property(
        self, element: etree.Element, spec: str, key: str | None, undo: ExitStack
    ) -> None:
        self.__cdxml_resources__.preserve(element, spec, key, undo)
        if key is None or key == ID_PROPERTY[spec]:
            self.ids.__cdxml_preserve__(element, spec, undo)
        if key in REFERENCE_INPUTS or key is None and spec == "annotation":
            for index in self._annotations.values():
                index.preserve(element, CONTENT, undo)
        if key is None or key in REFERENCE_PROPERTIES[spec]:
            self._references.preserve(element, key, undo)

    def unindex_subtree(self, root: etree.Element) -> None:
        """Remove the departing subtree while its parent links still exist."""
        self._require_write(root)
        raw = self._xml_shared
        for element in root.iter():
            if isinstance(element.tag, str):
                if raw:
                    self._ids.observe(element)
                spec = SPEC_ID_BY_XML_TAG.get(element.tag)
                if spec is not None:
                    self.__cdxml_collections__.invalidate(element.getparent(), spec)
                self.__cdxml_collections__.discard(element)
                self._unindex_element(element)

    def update_input(self, element: etree.Element, property_id: str) -> None:
        """Accept all control values before notifying any relationship index."""
        self._require_write(element)
        if (spec := spec_id_for(element)) is not None:
            self._inputs.replace(element, spec, property_id)

    def update_property(self, element: etree.Element, property_id: str) -> None:
        """Synchronize one ID or reference property after its DOM write."""
        self._require_write(element)
        if not isinstance(element.tag, str):
            return
        spec_id = SPEC_ID_BY_XML_TAG.get(element.tag)
        if spec_id is None:
            return
        self.__cdxml_resources__.update(element, spec_id, property_id)
        if property_id == ID_PROPERTY[spec_id]:
            self.ids.__cdxml_rebind__(element, spec_id)
        if property_id in REFERENCE_INPUTS:
            for index in self._annotations.values():
                index.remove(element)
            self._index_annotation(element)
        if property_id in REFERENCE_PROPERTIES[spec_id]:
            self._references.remove_property(element, property_id)
            self._references.add_property(element, property_id)

    def project_references(
        self, element: etree.Element, property_id: str, targets: Iterable[CDXMLElement]
    ) -> None:
        """Install an already typed relation while preserving the original XML."""
        self._require_write(element)
        ids = tuple(dict.fromkeys(self.reference_ids(targets)))
        self._references.remove_property(element, property_id)
        if ids:
            self._references.add_targets(element, property_id, ids)

    def reference_ids(self, targets: Iterable[CDXMLElement]) -> tuple[int, ...]:
        """Preserve order and duplicates in the field, unlike the reverse index."""
        self.check_access()
        return tuple(self.require_identity(item, "reference target").value for item in targets)

    def _index_annotation(self, element: etree.Element) -> None:
        if (kind := annotation_link(element)) and (key := annotation_target(element)) is not None:
            self._annotations[kind].add_targets(element, CONTENT, (key,))

    def __cdxml_marker_links__(self, keyword: str) -> Iterator[tuple[CDXMLElement, CDXMLElement]]:
        """Enumerate resolved links of one kind without observing pending pose markers."""
        self.__cdxml_check_unrestricted__()
        rule = LINKS[keyword]
        index = self._annotations[rule]
        for key in index.targets():
            targets = self._ids.__cdxml_matches__(key)
            if len(targets) != 1 or spec_id_for(targets[0]) not in rule.targets:
                continue
            for note, _ in index.incoming(key):
                host = note.getparent()
                if host is not None and single_link(host, keyword):
                    yield self.wrap(host), self.wrap(targets[0])

    def __cdxml_require_inbound__(self, values: Set[int]) -> None:
        """A raw edit may have introduced another incoming reference."""
        self.ids.require_inbound(
            values,
            lambda key: chain(
                self._references.incoming(key),
                *(links.incoming(key) for links in self._annotations.values()),
            ),
        )

    def _index_element(self, element: etree.Element, *, imported: bool = False) -> None:
        self._wrappers.refresh(element)
        spec_id = spec_id_for(element)
        self.ids.__cdxml_register__(element, spec_id, imported=imported)
        if spec_id is None:
            return
        self._inputs.add(element, spec_id)
        self.__cdxml_resources__.add(element, spec_id)
        if spec_id == "annotation":
            self._index_annotation(element)
        for property_id in REFERENCE_PROPERTIES[spec_id]:
            self._references.add_property(element, property_id)

    def _unindex_element(self, element: etree.Element) -> None:
        self._inputs.remove(element)
        self.ids.__cdxml_remove__(element)
        self._references.remove(element)
        if spec_id_for(element) == "annotation":
            for index in self._annotations.values():
                index.remove(element)
        self.__cdxml_resources__.remove(element)

    @operation
    def by_id(
        self,
        object_id: object,
        model_type: type[T] | None = None,
    ) -> T | CDXMLElement | None:
        if isinstance(object_id, bool) or not isinstance(object_id, int):
            raise TypeError("object ID lookup requires an integer (not bool)")
        match = self.ids.__cdxml_lookup__(object_id)
        if match is None:
            return None
        wrapper = self.wrap(match)
        if model_type is not None and not isinstance(wrapper, model_type):
            return None
        if model_type is not None:
            return cast(T, wrapper)
        return wrapper

    def elements_by_id(self, object_id: int) -> tuple[etree.Element, ...]:
        """Return writable XML nodes for this document ID."""
        self.ids.document.validate(object_id, label="object ID")
        self._document.__cdxml_expose_xml__()
        return self.ids.__cdxml_matches__(object_id)

    def document_id_for(self, element: etree.Element) -> int | None:
        """Return an element's currently indexed document-scoped ID, if any."""
        return self.ids.document_id_for(element)

    def reference_targets(self, source: etree.Element) -> Iterable[etree.Element | None]:
        self._document.__cdxml_expose_xml__()
        return _XMLIterator(
            self, (target for _, target in self.__cdxml_reference_targets__(source))
        )

    def __cdxml_reference_targets__(
        self, source: etree.Element
    ) -> Iterable[tuple[str, etree.Element | None]]:
        """Walk this object's indexed native links, retaining their semantic roles."""
        for field, key in self._references.fields(source):
            targets = self._ids.__cdxml_matches__(key)
            yield field, targets[0] if len(targets) == 1 else None

    def reference_elements(self) -> Iterable[tuple[etree.Element, etree.Element | None]]:
        self._document.__cdxml_expose_xml__()
        return _XMLIterator(
            self,
            ((source, target) for source, _, target in self.__cdxml_reference_elements__()),
        )

    def __cdxml_reference_elements__(
        self,
    ) -> Iterable[tuple[etree.Element, str, etree.Element | None]]:
        """Iterate indexed links before materializing either endpoint's wrapper."""
        for key in self._references.targets():
            targets = self._ids.__cdxml_matches__(key)
            target = targets[0] if len(targets) == 1 else None
            for source, field in self._references.incoming(key):
                yield source, field, target

    def __cdxml_reference_pairs__(self) -> Iterator[tuple[CDXMLElement, CDXMLElement]]:
        """Expose resolved typed endpoints of the indexed links during import."""
        for source, _, target in self.__cdxml_reference_elements__():
            if target is not None:
                yield self.wrap(source), self.wrap(target)

    def references_to(self, target: CDXMLElement) -> tuple[ObjectReference, ...]:
        """Observe projected relationships through the public document boundary."""
        return self._document.references_to(target)

    def __cdxml_references_to__(self, target: CDXMLElement) -> tuple[ObjectReference, ...]:
        """The active transaction's indexed rows, without triggering another solve."""
        if target.document is not self._document:
            raise MutationError("reference target belongs to a different document")
        if self.wrap(unwrap(target)) is not target:
            raise MutationError(
                "reference target wrapper is stale after a raw XML retag; "
                "reacquire it after reindex"
            )
        spec_id = SPEC_ID_BY_MODEL.get(type(target))
        if spec_id is None or OBJECT_METADATA[spec_id].id_scope != "document":
            raise MutationError("reference target has no document-scoped object ID")
        target_id = self._ids.__cdxml_reference_id__(unwrap(target), spec_id)
        if target_id is None:
            return ()
        return tuple(
            ObjectReference(self.wrap(element), property_id, target_id)
            for index in (self._references, *self._annotations.values())
            for element, property_id in index.incoming(target_id)
        )


__all__ = ["ObjectReference", "ObjectRegistry"]
