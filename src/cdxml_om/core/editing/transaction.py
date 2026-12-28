"""Commit preflighted changes to XML, lookup indexes and ID reservations together."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from contextlib import ExitStack

from lxml import etree

from cdxml_om.core.editing.text import TextGap
from cdxml_om.core.errors import MutationError, ObjectDeletionError
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry import ObjectReference, ObjectRegistry
from cdxml_om.core.registry.versions import TreeVersions
from cdxml_om.core.schema.attributes import AttributeEdit
from cdxml_om.layout.scene import savepoint

_Step = Callable[[ObjectRegistry, ExitStack], None]


def protect_removal(
    objects: ObjectRegistry, target: etree.Element, *, keep_children: bool = False
) -> None:
    """Check the exact set of departing IDs. Ungrouping retains the members."""
    departing = (target,) if keep_children else tuple(target.iter())
    removed = set(departing)
    indexed_ids = objects.ids.removal_ids(departing)

    objects.__cdxml_require_inbound__(indexed_ids.keys())
    external_references: dict[tuple[etree.Element, str, int], ObjectReference] = {}
    for element in indexed_ids.values():
        wrapper = objects.wrap(element)
        for reference in objects.__cdxml_references_to__(wrapper):
            source_element = unwrap(reference.source)
            if source_element not in removed:
                external_references[
                    (source_element, reference.property_id, reference.target_id)
                ] = reference
    if external_references:
        references = tuple(external_references.values())
        target_id = objects.ids.document_id_for(target)
        target_label = f"ID {target_id}" if target_id is not None else str(target.tag)
        raise ObjectDeletionError(
            f"cannot delete {target_label}; {len(references)} external reference "
            "property/properties still target the removed objects",
            target_id=target_id,
            references=references,
        )


class MutationPlan:
    """One edit. Callers validate and encode before submitting any writes.

    Each step registers its inverse before changing the tree or its indexes.
    IDs become permanent after every XML/index step succeeds.
    """

    __slots__ = (
        "_objects",
        "_label",
        "_property_id",
        "_steps",
        "ids",
        "_paint",
        "_touched",
        "_publish",
    )

    def __init__(
        self,
        objects: ObjectRegistry,
        label: str,
        property_id: str | None = None,
        *,
        paint: Callable[[], None] | None = None,
    ) -> None:
        # The caller declares old geometry dependencies after preflight.
        # Constructing a plan alone cannot observe or commit queued edits.
        self._paint = paint
        self._objects = objects
        self._publish: Callable[[set[etree.Element]], None] = objects.changed
        self._touched: set[etree.Element] = set()
        self._label = label
        self._property_id = property_id
        self._steps: list[_Step] = []
        self.ids = objects.ids.batch()

    def _touch(self, owner: etree.Element, undo: ExitStack) -> None:
        if self._paint is None and owner not in self._touched:
            self._objects.changing(owner, undo)
            self._touched.add(owner)

    def dependent(self, update: Callable[[ExitStack], None]) -> None:
        """Commit dependent OM state in the same undo scope as indexed mutations."""
        self._steps.append(lambda _objects, undo: update(undo))

    def after_change(self, publish: Callable[[set[etree.Element]], None]) -> None:
        """Replace the conservative invalidation after a locally measured mutation."""
        self._publish = publish

    def nonprinting(self, publish: Callable[[], None]) -> None:
        """An inert insertion cannot change a frame, reference or position."""
        self._paint = publish

    def attributes(self, edits: Iterable[AttributeEdit]) -> None:
        changes = tuple(edits)
        if changes:
            self.derived_attributes(lambda _undo: changes)

    def derived_attributes(self, derive: Callable[[ExitStack], Iterable[AttributeEdit]]) -> None:
        """Compute dependent edits after preceding steps, within the same undo stack."""

        def apply(objects: ObjectRegistry, undo: ExitStack) -> None:
            changes = tuple(derive(undo))
            for edit in changes:
                self.ids.require_edit(edit)
                element, name = edit.element, edit.name
                self._touch(element, undo)
                versions = objects.__cdxml_versions__
                versions.attributes(element)
                if edit.value is None:
                    # Removing a key must preserve attribute order on rollback.
                    undo.callback(_restore_attributes, versions, element, dict(element.attrib))
                else:
                    previous = element.get(name)
                    # get() also returns virtual defaults from an internal DTD.
                    # Only keys() distinguishes them from stored attributes.
                    if previous is None or name not in element.keys():
                        if self._paint is None:
                            objects.before_change(element)
                        previous = None
                    undo.callback(_restore_attribute, versions, element, name, previous)
                edit.apply(element)
            for edit in changes:
                objects.preserve_input(edit.element, edit.property_id, undo)
                objects.update_input(edit.element, edit.property_id)
            for edit in changes:
                objects.preserve_property(edit.element, edit.property_id, undo)
                objects.update_property(edit.element, edit.property_id)
                self.ids.observe_property(edit.element, edit.property_id)

        self._steps.append(apply)

    def text(
        self, element: etree.Element, value: str | None | Callable[[], str], *, clear_tails: bool
    ) -> None:
        def apply(objects: ObjectRegistry, undo: ExitStack) -> None:
            self._touch(element, undo)
            content = value() if callable(value) else value
            if callable(value) and element.text == content:
                return
            leading = TextGap.leading(element)
            objects.__cdxml_versions__.text(element, leading.restore)
            undo.callback(_restore_text, objects.__cdxml_versions__, leading, element)
            element.text = content
            objects.__cdxml_collections__.preserve_append(element, undo)
            objects.__cdxml_collections__.set_append_state(element, None)
            if clear_tails:
                for child in element:
                    tail = TextGap.tail(child)
                    objects.__cdxml_versions__.tail(child, tail.restore)
                    undo.callback(_restore_text, objects.__cdxml_versions__, tail, element, child)
                    child.tail = None
                # A spectrum's direct text and all tails form a single numeric input.
                if self._property_id is not None:
                    objects.preserve_input(element, self._property_id, undo)
                    objects.update_input(element, self._property_id)

        self._steps.append(apply)

    def insert(
        self,
        parent: etree.Element,
        children: Sequence[etree.Element],
        index: int | None,
        *,
        append_state: frozenset[int] | None,
        before: etree.Element | None = None,
    ) -> None:
        def apply(objects: ObjectRegistry, undo: ExitStack) -> None:
            if before is not None and before.getparent() is not parent:
                raise MutationError("the following member no longer belongs to this parent")
            self._touch(parent, undo)
            objects.__cdxml_collections__.preserve_append(parent, undo)
            objects.__cdxml_versions__.inserting(children)
            for offset, child in enumerate(children):
                self.ids.require_insert(parent, child)
                undo.callback(_undo_insert, objects.__cdxml_versions__, parent, child)
                if before is not None:
                    before.addprevious(child)
                elif index is None:
                    parent.append(child)
                else:
                    parent.insert(index + offset, child)
                objects.preserve_subtree(child, undo, inserting=True)
                objects.index_subtree(child)
                self._touched.update(child.iter())
            objects.__cdxml_collections__.set_append_state(parent, append_state)

        self._steps.append(apply)

    def detach(self, parent: etree.Element, child: etree.Element, *, protect: bool) -> None:
        if protect:
            protect_removal(self._objects, child)

        def apply(objects: ObjectRegistry, undo: ExitStack) -> None:
            self._touch(parent, undo)
            objects.__cdxml_versions__.freeze()
            self._touched.update(child.iter())
            objects.preserve_subtree(child, undo, inserting=False)
            objects.unindex_subtree(child)
            previous = child.getprevious()
            if child.tail is not None:
                before = TextGap.leading(parent) if previous is None else TextGap.tail(previous)
                tail = TextGap.tail(child)
                undo.callback(before.restore, parent, previous)
                undo.callback(tail.restore, parent, child)
                tail.append(parent, previous, before)
                child.tail = None
            index = parent.index(child)
            undo.callback(_undo_detach, parent, child, index)
            parent.remove(child)
            objects.ids.forget_table(child, undo)
            undo.callback(objects.__cdxml_versions__.freeze)

        self._steps.append(apply)

    def regroup(
        self,
        parent: etree.Element,
        group: etree.Element,
        children: Sequence[etree.Element],
        *,
        promote: bool,
    ) -> None:
        """Move retained nodes, with their tails, between a group and its parent."""

        def apply(objects: ObjectRegistry, undo: ExitStack) -> None:
            self._touch(parent, undo)
            objects.__cdxml_versions__.freeze()
            for child in children:
                self._touch(child, undo)
                # Nested branches keep their own controls but restrictions
                # now propagate through a different set of ancestors.
                self._touched.update(child.iter())
            source, target = (group, parent) if promote else (parent, group)
            if promote and group.text is not None:
                previous = group.getprevious()
                gap = TextGap.leading(parent) if previous is None else TextGap.tail(previous)
                leading = TextGap.leading(group)
                undo.callback(gap.restore, parent, previous)
                undo.callback(leading.restore, group)
                leading.append(parent, previous, gap)
                group.text = None
            for child in children:
                undo.callback(source.insert, source.index(child), child)
                if promote:
                    group.addprevious(child)
                else:
                    target.append(child)
            # Object identity and links are unchanged. Both the direct children
            # and document-order collections may now have a different order.
            objects.__cdxml_collections__.moving(source, children, undo)
            objects.__cdxml_collections__.moving(target, children, undo)
            undo.callback(objects.__cdxml_versions__.freeze)

        self._steps.append(apply)

    def reorder(
        self,
        parent: etree.Element,
        object_type: str,
        rows: Sequence[etree.Element],
        *,
        change: Callable[[], None],
        restore: Callable[[], None],
    ) -> None:
        def apply(objects: ObjectRegistry, undo: ExitStack) -> None:
            self._touch(parent, undo)
            objects.__cdxml_versions__.freeze()
            undo.callback(restore)
            change()
            objects.__cdxml_collections__.reordered(parent, object_type, rows, undo)
            undo.callback(objects.__cdxml_versions__.freeze)

        self._steps.append(apply)

    def commit(self, *, transaction: ExitStack | None = None) -> None:
        """Derived insertions can belong to the solver's current per-request journal."""
        parent = self._objects.__cdxml_mutation_parent__(transaction)
        try:
            with savepoint(parent) as undo, self._objects.__cdxml_savepoint__(undo):
                if self._objects.raw_exposed:
                    undo.callback(self._objects.__cdxml_note_raw_access__)
                for step in self._steps:
                    step(self._objects, undo)
                self.ids.commit(undo)
                if self._paint is not None:
                    self._paint()
                else:
                    self._publish(self._touched)
        except Exception as exc:
            raise MutationError(
                f"{self._label} failed; XML and indexes rolled back", property_id=self._property_id
            ) from exc


def _undo_insert(versions: TreeVersions, parent: etree.Element, child: etree.Element) -> None:
    if child.getparent() is parent:
        versions.retracting(parent, child)
        parent.remove(child)


def _undo_detach(parent: etree.Element, child: etree.Element, index: int) -> None:
    if child.getparent() is None:
        parent.insert(index, child)


def _restore_attributes(
    versions: TreeVersions, element: etree.Element, original: dict[str, str]
) -> None:
    versions.attributes(element)
    element.attrib.clear()
    element.attrib.update(original)


def _restore_attribute(
    versions: TreeVersions, element: etree.Element, name: str, original: str | None
) -> None:
    # A drawing may have been retained *after* the forward write. Its first
    # subsequent physical mutation can be the rollback itself.
    versions.attributes(element)
    if original is None:
        element.attrib.pop(name, None)
    else:
        element.set(name, original)


def _restore_text(
    versions: TreeVersions, gap: TextGap, parent: etree.Element, child: etree.Element | None = None
) -> None:
    if versions.current is not None:
        if child is None:
            versions.text(parent, TextGap.leading(parent).restore)
        else:
            versions.tail(child, TextGap.tail(child).restore)
    gap.restore(parent, child)
