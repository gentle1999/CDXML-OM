"""One ID registry per document, including imported, pending and retired numbers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Set
from contextlib import ExitStack

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.schema.bindings import ID_PROPERTY, spec_id_for

from .allocator import IdManager, require_integer, require_journal, unbound
from .batch import IdBatch
from .index import ElementIndex, ObjectIdentity
from .source import (
    LOCAL_TARGETS,
    conflicting_owner,
    document_numbers,
    live_links,
    live_owners,
    local_bindings,
    local_numbers,
    local_row_id,
    owner_numbers,
    property_numbers,
    property_targets,
    read_id,
)


class IdRegistry(LiveHandle):
    """The single owner of document and table-local IDs in a retained tree.

    Live bindings are reversible and may be ambiguous on import. Reservations
    outlive removal so an old reference cannot silently acquire a new target.
    Only the editing boundary admits raw changes to the reservation history.
    """

    __slots__ = (
        "_document",
        "_namespace",
        "_epoch",
        "_users",
        "_local",
        "_exposed",
        "_active",
        "_root",
        "_objects",
        "_opaque",
        "_rows",
    )

    def __init__(
        self,
        active: Callable[[], ExitStack | None] = unbound,
        *,
        exposed: Callable[[], bool] = lambda: False,
        users: Callable[[str], Set[int]] = lambda _: frozenset(),
    ) -> None:
        self._active = active
        self._exposed = exposed
        self._root: etree.Element | None = None
        self._namespace = object()
        self._epoch = object()
        self._users = users
        self._document = IdManager(active=active, scope=self._namespace, held=self._live_ids)
        self._local: dict[etree.Element, IdManager] = {}
        self._objects = ElementIndex[int]()
        self._opaque: set[int] = set()
        self._rows = ElementIndex[tuple[etree.Element, int]]()

    @property
    def document(self) -> IdManager:
        self._active()
        return self._document

    @property
    def epoch(self) -> object:
        """A staged plan cannot cross a transaction boundary or a reindex."""
        self._active()
        return self._epoch

    def __cdxml_transition__(self) -> None:
        self._epoch = object()

    def batch(self) -> IdBatch:
        return IdBatch(self)

    def require_staged(
        self, parent: etree.Element, spec: str, rows: Iterable[etree.Element]
    ) -> None:
        """Only detached rows of the requested kind may receive a new literal ID."""
        self._active()
        root = self._root
        if root is not None and parent.getroottree().getroot() is not root:
            raise MutationError("ID parent belongs to a different document")
        seen: set[etree.Element] = set()
        for row in rows:
            if row.getparent() is not None or row is parent or row is root or row in seen:
                raise MutationError("ID assignment requires distinct detached rows")
            if root is not None and row.getroottree().getroot() is not root:
                raise MutationError("ID row belongs to a different document")
            if spec_id_for(row) != spec:
                raise MutationError(f"ID row is not a {spec}")
            seen.add(row)

    @staticmethod
    def is_table(spec: str) -> bool:
        return spec in LOCAL_TARGETS

    def current(self, table: etree.Element) -> IdManager | None:
        """Inspect a local scope without creating one or reserving raw IDs."""
        self._active()
        if self._root is not None and table.getroottree().getroot() is not self._root:
            raise MutationError("ID table belongs to a different document")
        return self._local.get(table)

    def _new_local(self, table: etree.Element) -> IdManager:
        target = LOCAL_TARGETS.get(spec_id_for(table) or "")
        return IdManager(
            datatype_id="local_id",
            active=self._active,
            scope=(self._namespace, table),
            held=lambda: self._holds(table, target),
            writable=lambda manager: self._root is None or self._local.get(table) is manager,
        )

    def _live_ids(self) -> Set[int]:
        """An escaped XML tree has no mutation notifications. Probe it without writing."""
        if not self._exposed() or self._root is None:
            return frozenset()
        return {
            value
            for element in self._root.iter()
            if isinstance(element.tag, str)
            for value in document_numbers(element, spec_id_for(element))
        }

    def _holds(self, table: etree.Element, target: str | None) -> Set[int]:
        """Only the root resource table can acquire an unresolved resource link."""
        root_table = table.getparent() is None or table.getparent() is self._root
        users = (
            self.__cdxml_resource_values__(target) if root_table and target else frozenset[int]()
        )
        if not self._exposed():
            return users
        return set(local_numbers(table)) | users

    def __cdxml_resource_values__(self, target: str) -> Set[int]:
        """Protect existing and newly introduced raw resource references."""
        self._active()
        users = self._users(target)
        if not self._exposed() or self._root is None:
            return users
        return {value for _, _, value in live_links(self._root, target)} | users

    def require_inbound(
        self,
        values: Set[int],
        indexed: Callable[[int], Iterable[tuple[etree.Element, str]]],
        *,
        resource: str | None = None,
    ) -> None:
        """Reject edits which would leave an unindexed raw link dangling."""
        self._active()
        if not values or not self._exposed() or self._root is None:
            return
        known = {(row, key, value) for value in values for row, key in indexed(value)}
        for row, key, value in live_links(self._root, resource):
            if value in values and (row, key, value) not in known:
                # An invalid reference still reserves all of its numeric
                # tokens, but only a parseable link can name a live target.
                try:
                    if value not in property_targets(row, key):
                        continue
                except CodecError:
                    continue
                raise MutationError(
                    f"call reindex() before editing the new {key} reference to {value}",
                    property_id=key,
                )

    def __cdxml_opaque_numbers__(
        self, row: etree.Element, spec: str | None, undo: ExitStack | None
    ) -> tuple[int, ...]:
        """Remember possible name conflicts without publishing a lookup target."""
        if undo is not None:
            require_journal(self._active, undo)
        values = tuple(owner_numbers(row, spec))
        for number in values:
            if number not in self._opaque:
                if undo is not None:
                    undo.callback(self._opaque.discard, number)
                self._opaque.add(number)
        return values

    def __cdxml_register__(
        self, row: etree.Element, spec: str | None, *, imported: bool = False
    ) -> None:
        """Register every typed member, including hidden and auxiliary objects."""
        if imported:
            self._observe(row, spec)
        value = read_id(row, spec) if spec is not None else None
        if spec is None or value is None:
            if row.get("id"):
                self.__cdxml_opaque_numbers__(row, spec, None if imported else self._active())
            return
        scope = OBJECT_METADATA[spec].id_scope
        if scope == "document":
            self._objects.bind(row, value)
        elif (
            scope == "local"
            and (table := row.getparent()) is not None
            and LOCAL_TARGETS.get(spec_id_for(table) or "") == spec
        ):
            self._rows.bind(row, (table, value))

    def __cdxml_preserve__(self, row: etree.Element, spec: str, undo: ExitStack) -> None:
        scope = OBJECT_METADATA[spec].id_scope
        if scope == "document":
            self._objects.preserve(row, undo)
        elif scope == "local":
            self._rows.preserve(row, undo)

    def __cdxml_rebind__(self, row: etree.Element, spec: str) -> None:
        """Refresh a live binding after a rename or first assignment."""
        self.__cdxml_remove__(row)
        self.__cdxml_register__(row, spec)

    def __cdxml_remove__(self, row: etree.Element) -> None:
        self._objects.remove(row)
        self._rows.remove(row)

    def __cdxml_matches__(self, value: int) -> tuple[etree.Element, ...]:
        """Resolve a document number without exposing the binding index."""
        self.document.validate(value, label="object ID")
        return self._objects.matches(value)

    def document_id_for(self, row: etree.Element) -> int | None:
        self._active()
        return self._objects.key_for(row)

    def __cdxml_reference_id__(self, row: etree.Element, spec: str) -> int | None:
        """Only the unique live owner of an ID can have resolved incoming edges."""
        # The document has authorized this precise structural input. Looking
        # through the public global index here would reject scoped adapters.
        value = self._objects.key_for(row)
        if value is None or not self._objects.is_unique(value, row):
            return None
        if self._exposed() and read_id(row, spec) != value:
            return None
        return value

    def __cdxml_lookup__(self, value: int) -> etree.Element | None:
        matches = self.__cdxml_matches__(value)
        if len(matches) > 1:
            raise ReferenceResolutionError(
                f"object ID {value} is ambiguous across {len(matches)} XML elements"
            )
        return matches[0] if matches else None

    def removal_ids(self, rows: Iterable[etree.Element]) -> dict[int, etree.Element]:
        """Check the departing owners in one pass even for a large shared subtree."""
        self._active()
        owners = {value: row for row in rows if (value := self._removal_id(row)) is not None}
        if (
            owners
            and self._root is not None
            and (self._exposed() or not self._opaque.isdisjoint(owners))
        ):
            for row, value in live_owners(self._root):
                if value in owners and owners[value] is not row:
                    raise MutationError(
                        f"cannot safely delete a subtree containing ambiguous ID {value}"
                    )
        return owners

    def _removal_id(self, row: etree.Element) -> int | None:
        """Inbound checks must use the same ID that will leave the tree."""
        value = self._objects.key_for(row)
        if self._exposed():
            spec = spec_id_for(row)
            live = (
                read_id(row, spec)
                if spec is not None and OBJECT_METADATA[spec].id_scope == "document"
                else None
            )
            if live != value:
                raise MutationError("call reindex() before deleting a row with a changed ID")
        if value is not None and not self._objects.is_unique(value, row):
            raise MutationError(f"cannot safely delete a subtree containing ambiguous ID {value}")
        return value

    def require_identity(self, row: etree.Element, spec: str, label: str) -> ObjectIdentity:
        """Renaming or using an ID requires one valid owner, even after raw access."""
        self._active()
        key = ID_PROPERTY[spec]
        metadata = OBJECT_METADATA[spec]
        value = read_id(row, spec)
        if metadata.id_scope != "document" or key is None or value is None:
            raise MutationError(f"{label} has no valid document-scoped ID")
        if not self._objects.is_unique(value, row) or (
            (self._exposed() or value in self._opaque)
            and self._root is not None
            and conflicting_owner(self._root, row, value)
        ):
            raise MutationError(f"{label} has ambiguous or unindexed document ID {value}")
        return ObjectIdentity(key, metadata.properties[key].xml_name, value)

    def __cdxml_local_rows__(self, table: etree.Element, value: int) -> tuple[etree.Element, ...]:
        self.current(table)
        require_integer(value, label="local ID")
        if self._exposed():
            return tuple(row for row, key in local_bindings(table) if key == value)
        return self._rows.matches((table, value))

    def local_unique(self, row: etree.Element, value: int) -> bool:
        self._active()
        table = row.getparent()
        if table is None:
            return False
        return self.__cdxml_local_rows__(table, value) == (row,)

    def require_local_edit(self, row: etree.Element, target: str) -> None:
        """A raw renumbering must not hide the old resource's indexed users."""
        self._active()
        if not self._exposed() or (former := self._rows.key_for(row)) is None:
            return
        table, key = former
        if table is not row.getparent() or (
            local_row_id(row, target) != key and key in self.__cdxml_resource_values__(target)
        ):
            raise MutationError("call reindex() before editing a resource with a changed ID")

    def require_local_id(self, row: etree.Element, target: str, key: str) -> int:
        value = local_row_id(row, target)
        if value is None:
            raise MutationError(f"{key} resource has no valid local ID", property_id=key)
        if not self.local_unique(row, value):
            raise MutationError(
                f"{key} resource local ID {value} is ambiguous or unindexed", property_id=key
            )
        return value

    def for_edit(self, table: etree.Element) -> IdManager:
        """An uncommitted table acquires a persistent scope only on commit."""
        current = self.current(table)
        if not self.is_table(spec_id_for(table) or ""):
            raise MutationError("local IDs require a declared resource table")
        return current or self._new_local(table)

    def retain_local(self, table: etree.Element, manager: IdManager) -> None:
        """A write must remember raw IDs in use before the next rename or deletion."""
        self._active()
        if self._exposed() and self.current(table) is manager:
            for value in local_numbers(table):
                manager.reserve(value)

    def publish(self, table: etree.Element, manager: IdManager, undo: ExitStack) -> None:
        require_journal(self._active, undo)
        if not manager.belongs_to((self._namespace, table)):
            raise MutationError("ID allocator belongs to a different scope")
        current = self.current(table)
        if current is None:
            undo.callback(self._local.pop, table, None)
            self._local[table] = manager
        elif current is not manager:
            raise MutationError("table ID scope changed after preflight")

    def forget_table(self, table: etree.Element, undo: ExitStack) -> None:
        require_journal(self._active, undo)
        if self._local:
            for owner in table.iter():
                if (manager := self._local.get(owner)) is not None:
                    undo.callback(self._local.__setitem__, owner, manager)
                    del self._local[owner]

    def __cdxml_begin_reindex__(self, root: etree.Element) -> None:
        self.__cdxml_transition__()
        self._root = root
        self._objects.clear()
        self._opaque.clear()
        self._rows.clear()
        # Preserve the history of every surviving table, even inside an extension.
        for table in tuple(self._local):
            owner = table
            while (parent := owner.getparent()) is not None:
                owner = parent
            if owner is not root or not self.is_table(spec_id_for(table) or ""):
                del self._local[table]

    def observe(self, element: etree.Element) -> None:
        """Import reservations, including opaque IDs and partial reference lists."""
        self._active()
        if self._root is not None and element.getroottree().getroot() is not self._root:
            raise MutationError("ID source belongs to a different document")
        self._observe(element, spec_id_for(element))

    def _observe(self, element: etree.Element, spec_id: str | None) -> None:
        for value in document_numbers(element, spec_id):
            self._document.reserve(value)
        if spec_id is None:
            return
        if self.is_table(spec_id):
            self._import_table(element)
        if OBJECT_METADATA[spec_id].id_scope == "local":
            parent = element.getparent()
            if parent is not None and LOCAL_TARGETS.get(spec_id_for(parent) or "") == spec_id:
                scope = self._import_table(parent)
                if (local_id := local_row_id(element, spec_id)) is not None:
                    scope.reserve(local_id)
                elif (key := ID_PROPERTY[spec_id]) is not None:
                    for value in property_numbers(element, key):
                        scope.reserve(value)

    def _import_table(self, table: etree.Element) -> IdManager:
        manager = self._local.get(table)
        if manager is None:
            manager = self._new_local(table)
            if (undo := self._active()) is not None:
                undo.callback(self._local.pop, table, None)
            self._local[table] = manager
        return manager
