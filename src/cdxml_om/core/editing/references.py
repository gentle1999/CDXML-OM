"""Plan and commit document ID changes and protect externally referenced subtrees."""

from __future__ import annotations

from typing import Literal, cast

from cdxml_om._generated.models import Annotation
from cdxml_om.core.codecs import decode_property_value, encode_property_value
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.editing.tree import TreeEditor
from cdxml_om.core.errors import CodecError, MutationError
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectReference, ObjectRegistry
from cdxml_om.core.schema.annotations import CONTENT, LINKS, annotation_target
from cdxml_om.core.schema.attributes import AttributeEdit, read_property_attribute
from cdxml_om.core.schema.bindings import ID_PROPERTY, collection_name, metadata_for


def _rewrite_reference(reference: ObjectReference, new_id: int) -> AttributeEdit:
    """Replace every matching slot, retaining order and nullable sentinels."""
    source = unwrap(reference.source)
    old_id = reference.target_id
    key = reference.property_id
    prop = metadata_for(source).properties[key]
    name: str | None
    try:
        raw, name = read_property_attribute(source, prop, key)
        if raw is None or name is None:
            raise MutationError(f"{key} changed without reindexing")
        if key == CONTENT:
            if annotation_target(source) != old_id:
                raise MutationError("annotation reference changed without reindexing")
            return AttributeEdit(source, key, name, str(new_id))
        value = decode_property_value(key, raw)
        replacement: object
        if prop.reference_many:
            if not isinstance(value, tuple) or old_id not in value:
                raise MutationError(f"{key} no longer contains ID {old_id}")
            if new_id == prop.reference_null_sentinel:
                raise MutationError(
                    f"cannot rename ID {old_id} to null-slot sentinel "
                    f"{new_id} while {key} references it",
                    property_id=key,
                )
            replacement = tuple(
                new_id if item == old_id else item for item in cast(tuple[object, ...], value)
            )
        else:
            if value != old_id:
                raise MutationError(f"{key} no longer targets ID {old_id}")
            replacement = new_id
        encoded = encode_property_value(key, replacement)
    except (CodecError, OverflowError, ValueError) as exc:
        raise MutationError(f"cannot safely update {key}: {exc}", property_id=key) from exc
    return AttributeEdit(source, key, name, encoded)


class ReferenceEditor:
    """Document ID operations coordinate attribute, index and allocator state."""

    __slots__ = ("_objects", "_editor", "_geometry")

    def __init__(
        self, objects: ObjectRegistry, editor: TreeEditor, geometry: GeometrySession
    ) -> None:
        self._objects = objects
        self._editor = editor
        self._geometry = geometry

    def project_link(self, owner: CDXMLElement, key: str, target: CDXMLElement) -> None:
        """Bind a projected annotation after all its visible objects are in the document."""
        if self._objects.__cdxml_transaction__ is None:
            raise RuntimeError("a marker reference needs an active projection batch")
        rule = LINKS[key]
        host, _ = self._objects.require_current(owner, "annotation host")
        spec, meta = self._objects.require_current(target, "annotation target")
        identity = ID_PROPERTY[spec]
        if (
            host not in rule.owners
            or spec not in rule.targets
            or identity is None
            or owner is target
        ):
            raise MutationError(f"invalid {key} reference")
        parent = unwrap(owner)
        notes = self._editor.collection(parent, Annotation.__spec_id__)
        matches = [note for note in notes if isinstance(note, Annotation) and note.keyword == key]
        if len(matches) > 1:
            raise MutationError(f"ambiguous {key} annotations")
        row = unwrap(target)
        if row.get(meta.properties[identity].xml_name) is None:
            plan = MutationPlan(self._objects, "bind anonymous annotation target", identity)
            plan.attributes((plan.ids.identify(row, spec),))
            with self._geometry.mutating(target, links=True):
                plan.commit()
        value = self._objects.require_identity(target, "annotation target").value
        if matches:
            if annotation_target(unwrap(matches[0])) != value:
                matches[0].content = str(value)
        else:
            self._editor.create_child(
                parent,
                Annotation.__spec_id__,
                collection_name(parent, Annotation.__spec_id__),
                {"keyword": str(key), "content": str(value)},
            )

    def rename_id(
        self,
        target: CDXMLElement,
        new_id: int,
        *,
        update_references: bool = True,
    ) -> None:
        """Rename a document-scoped object ID and its indexed inbound references.

        All incoming values are validated and encoded before the first XML
        change. With ``update_references=False``, inbound reference attributes
        intentionally retain the old ID and become dangling.
        """
        if type(update_references) is not bool:
            raise TypeError("update_references must be bool")
        identity = self._objects.require_identity(target, "rename target")
        id_property = identity.property_id
        old_id = identity.value
        try:
            new_raw = encode_property_value(id_property, new_id)
        except (CodecError, OverflowError, ValueError) as exc:
            raise MutationError(
                f"new object ID is invalid: {exc}", property_id=id_property
            ) from exc
        try:
            parsed_new_id = int(new_raw)
        except ValueError as exc:
            raise MutationError(
                "new object ID must be an integer", property_id=id_property
            ) from exc
        if parsed_new_id == old_id:
            return
        if update_references:
            self._objects.__cdxml_require_inbound__({old_id})
        plan = MutationPlan(self._objects, "ID rename index update", id_property)
        identity_edit = AttributeEdit(unwrap(target), id_property, identity.xml_name, new_raw)
        plan.ids.claim(parsed_new_id, edit=identity_edit)
        with self._geometry.mutating(target, links=not update_references):
            edits = [identity_edit]
            rebind = None
            if update_references:
                references, rebind = self._geometry.renaming_references(
                    target, old_id, parsed_new_id
                )
                edits.extend(_rewrite_reference(ref, parsed_new_id) for ref in references)
            plan.attributes(edits)
            if rebind is not None:
                plan.dependent(rebind)
            if not update_references:
                self._geometry.preserve_links(plan, (unwrap(target),))
            plan.commit()

    def delete(self, target: CDXMLElement, *, on_reference: Literal["error"] = "error") -> None:
        """Safely remove an attached modeled subtree without cascading references.

        References from outside the subtree block deletion and are available as
        ``ObjectDeletionError.references``. References whose source and target
        are both inside the removed subtree disappear with that subtree.
        """
        if on_reference != "error":
            raise ValueError("the only supported deletion policy is on_reference='error'")
        spec_id, metadata = self._objects.require_current(target, "deletion target")
        if metadata.id_scope != "document":
            raise MutationError(
                "safe deletion currently supports document-scoped objects only; "
                "use delete_resource() for resource-aware deletion of table rows"
            )
        parent = unwrap(target).getparent()
        if parent is None:
            raise MutationError("the document root cannot be deleted")

        self._editor.remove_child(parent, spec_id, target, protect=True)
