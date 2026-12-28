"""Stage explicit and generated numbers without publishing changes to any scope."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from contextlib import ExitStack
from typing import TYPE_CHECKING

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om.core.codecs import encode_property_value
from cdxml_om.core.errors import CodecError, IDAllocationError, MutationError
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.schema.annotations import REFERENCE_INPUTS, annotation_link, annotation_target
from cdxml_om.core.schema.attributes import AttributeEdit
from cdxml_om.core.schema.bindings import ID_PROPERTY, spec_id_for

from .allocator import IdManager, require_integer
from .source import UNSCOPED_IDS, owner_numbers

if TYPE_CHECKING:
    from .registry import IdRegistry


class IdBatch(LiveHandle):
    """One mutation plan across document IDs and any number of local tables."""

    __slots__ = (
        "_registry",
        "_pending",
        "_local",
        "_claims",
        "_prior",
        "_epoch",
        "_insertions",
        "_renames",
        "_unscoped",
    )

    def __init__(self, registry: IdRegistry) -> None:
        self._epoch: object | None = registry.epoch
        self._registry = registry
        self._pending: dict[IdManager, dict[int, None]] = {}
        self._local: dict[etree.Element, IdManager] = {}
        self._prior: dict[etree.Element, IdManager | None] = {}
        self._claims: dict[IdManager, set[int]] = {}
        self._insertions: dict[etree.Element, tuple[etree.Element, str, str | None]] = {}
        self._renames: set[AttributeEdit] = set()
        self._unscoped: dict[etree.Element, str] = {}

    def _check(self) -> None:
        if self._registry.epoch is not self._epoch:
            raise RuntimeError("ID batch is closed or belongs to another transaction")

    def local(self, table: etree.Element) -> IdManager:
        """An uncommitted table has exactly one allocator for the whole plan."""
        self._check()
        if table not in self._local:
            self._prior[table] = self._registry.current(table)
            self._local[table] = self._registry.for_edit(table)
        return self._local[table]

    def reserve(self, manager: IdManager, values: Iterable[int]) -> None:
        self._check()
        if manager is not self._registry.document and manager not in self._local.values():
            raise MutationError("ID allocator belongs to a different scope")
        checked = dict.fromkeys(require_integer(value) for value in values)
        self._pending.setdefault(manager, {}).update(checked)

    def observe_property(self, element: etree.Element, key: str) -> None:
        """A keyword or content edit can turn an ordinary string into a reference."""
        if key in REFERENCE_INPUTS and (target := annotation_target(element)) is not None:
            self.reserve(self._registry.document, (target,))

    def claim(
        self,
        value: int,
        *,
        table: etree.Element | None = None,
        edit: AttributeEdit | None = None,
    ) -> None:
        """Check a rename destination in the same scope that publishes it."""
        self._check()
        manager = self.local(table) if table is not None else self._registry.document
        manager.validate(value)
        if edit is not None:
            spec = spec_id_for(edit.element)
            if (
                spec is None
                or ID_PROPERTY[spec] != edit.property_id
                or edit.name != OBJECT_METADATA[spec].properties[edit.property_id].xml_name
                or edit.value != str(value)
                or (OBJECT_METADATA[spec].id_scope == "local") != (table is not None)
                or (table is not None and edit.element.getparent() is not table)
            ):
                raise MutationError("ID claim does not match the edited row and scope")
        if table is not None:
            self._registry.retain_local(table, manager)
        elif self._registry.__cdxml_matches__(value):
            raise MutationError(f"object ID {value} already exists in this document")
        if value in self._pending.get(manager, {}) or manager.is_reserved(value):
            label = "font" if table is not None else "object"
            property_id = edit.property_id if edit is not None else None
            raise MutationError(f"{label} ID {value} is already reserved", property_id=property_id)
        self._claims.setdefault(manager, set()).add(value)
        self.reserve(manager, (value,))
        if edit is not None:
            self._renames.add(edit)

    def identify(self, row: etree.Element, spec: str) -> AttributeEdit:
        """Stage the first document ID of an existing anonymous reference target."""
        self._check()
        key = ID_PROPERTY[spec]
        metadata = OBJECT_METADATA[spec]
        if key is None or metadata.id_scope != "document":
            raise MutationError("the reference target has no document identity")
        name = metadata.properties[key].xml_name
        if row.get(name) is not None or self._registry.document_id_for(row) is not None:
            raise MutationError("only an anonymous reference target can acquire a first ID")
        manager = self._registry.document
        value = next(manager.candidates(self._pending.get(manager, {}).keys()))
        edit = AttributeEdit(row, key, name, str(value))
        self.claim(value, edit=edit)
        return edit

    def require_edit(self, edit: AttributeEdit) -> None:
        """No generic field or derived property write can introduce a new ID."""
        if edit.name != "id" or edit in self._renames:
            return
        spec = spec_id_for(edit.element)
        if spec is None or UNSCOPED_IDS.get(spec) != edit.property_id:
            raise MutationError("the ID change was not claimed by this mutation")
        self._check()
        self.reserve(self._registry.document, owner_numbers(edit.element, spec))
        self._unscoped[edit.element] = spec

    def require_insert(self, parent: etree.Element, row: etree.Element) -> None:
        """Verify the staged row and its destination before attaching it."""
        self._check()
        if (
            row.getparent() is not None
            or len(row)
            or self._insertions.get(row) != (parent, spec_id_for(row), row.get("id"))
        ):
            raise MutationError("the inserted row differs from its ID assignment")

    def commit(self, undo: ExitStack) -> None:
        """Publish all staged reservations under the owning mutation's savepoint."""
        self._check()
        # Plans can overlap. A number free at preflight can have been claimed
        # by an earlier commit or a nested write to this very savepoint.
        for table, previous in self._prior.items():
            if self._registry.current(table) is not previous:
                raise MutationError("table ID scope changed after preflight")
        for manager, values in self._claims.items():
            for value in values:
                if manager.committed(value):
                    raise MutationError(f"ID {value} was reserved after preflight")
        for table, manager in self._local.items():
            self._registry.publish(table, manager, undo)
        for row, spec in self._unscoped.items():
            opaque = self._registry.__cdxml_opaque_numbers__(row, spec, undo)
            self.reserve(self._registry.document, opaque)
        for manager, pending in self._pending.items():
            manager.commit(tuple(pending), undo)
        self._epoch = None

    def assign(
        self,
        parent: etree.Element,
        object_type: str,
        staged: Sequence[tuple[etree.Element, object]],
        *,
        anonymous: bool = False,
    ) -> None:
        """Number detached rows, respecting all references and previously staged siblings."""
        self._check()
        staged = tuple(staged)
        self._registry.require_staged(parent, object_type, (row for row, _ in staged))
        metadata = OBJECT_METADATA[object_type]
        key = ID_PROPERTY[object_type]
        # A virtual DTD default is visible through get() even before an
        # explicit attribute has been assigned to the detached row.
        if any(
            row in self._insertions or (object_type not in UNSCOPED_IDS and "id" in row.keys())
            for row, _ in staged
        ):
            raise MutationError("ID assignment requires unnumbered rows")
        if anonymous and (
            object_type != "annotation"
            or key is None
            or metadata.properties[key].required
            or any(
                value is not None or annotation_link(row, parent=parent) for row, value in staged
            )
        ):
            raise MutationError("only unreferenced auxiliary annotations may omit an ID")
        if metadata.id_scope == "none" or (
            anonymous and all(row.get("id") is None for row, _ in staged)
        ):
            if self._registry.is_table(object_type):
                for child, _ in staged:
                    self.local(child)
            for row, _ in staged:
                raw = row.get("id")
                if raw is not None:
                    self.reserve(self._registry.document, owner_numbers(row, object_type))
                self._insertions[row] = parent, object_type, raw
            return
        if key is None:
            raise MutationError(f"{metadata.python_name} has no generated ID property")
        local = metadata.id_scope == "local"
        manager = self.local(parent) if local else self._registry.document
        if local:
            self._registry.retain_local(parent, manager)
        # A dangling link must not acquire its own annotation's ID, or
        # that of an earlier sibling. Stage only after every request is valid.
        references: set[int] = set()
        if object_type == "annotation":
            references = {
                target
                for child, _ in staged
                if (target := annotation_target(child, parent=parent)) is not None
            }
        blocked = self._pending.get(manager, {}).keys()
        requested: list[int | None] = []
        for _, value in staged:
            if value is None:
                requested.append(None)
                continue
            try:
                candidate = int(encode_property_value(key, value))
            except CodecError as exc:
                raise MutationError(str(exc), property_id=key) from exc
            requested.append(candidate)

        try:
            assigned = manager.plan(requested, blocked | references if references else blocked)
        except IDAllocationError as exc:
            raise MutationError(str(exc), property_id=key) from exc
        for (child, _), object_id in zip(staged, assigned, strict=True):
            child.set(metadata.properties[key].xml_name, str(object_id))
            self._insertions[child] = parent, object_type, str(object_id)
        if references:
            self.reserve(manager, references)
        self._claims.setdefault(manager, set()).update(assigned)
        self.reserve(manager, assigned)
