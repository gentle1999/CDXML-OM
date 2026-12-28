"""Parent-scoped creation, ordered insertion and detachment of XML subtrees."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from contextlib import AbstractContextManager, ExitStack

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import ObjectMetadata
from cdxml_om._generated.models import Annotation, Group, Node, Text, TextRun
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.editing.collections import XMLBackedCollection
from cdxml_om.core.editing.fields import FieldWriter, reference_members
from cdxml_om.core.editing.inputs import creation_fields
from cdxml_om.core.editing.resources.plans import check_color_append, initial_rows
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.markers import Hint, LocalAxes
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.schema.attributes import AttributeEdit, codec_context
from cdxml_om.core.schema.bindings import (
    collection_name,
    spec_id_for,
)
from cdxml_om.geometry.operations.authored import axes
from cdxml_om.geometry.operations.context import Relabel, RetainedRuns
from cdxml_om.geometry.operations.markers import Host, NewMarker
from cdxml_om.layout import on_membership
from cdxml_om.layout.engine import on_grouping, on_relabel

from .grouping import group_members, ungroup_members
from .placement import MemberOrder, Position, insertion_index


class TreeEditor:
    """Validate and stage new elements before reserving IDs or changing membership."""

    __slots__ = ("_objects", "_fields", "member_order")

    def __init__(self, objects: ObjectRegistry, fields: FieldWriter) -> None:
        self._objects = objects
        self._fields = fields
        self.member_order: MemberOrder | None = None
        fields.layout.model.solver.create_markers = self.pose_markers
        fields.layout.model.solver.apply_relabels = self.apply_relabels

    def pose_markers(self, changes: tuple[NewMarker, ...], undo: ExitStack) -> None:
        """Create the first local pose annotation within the accepted motion."""
        plan = MutationPlan(
            self._objects, "local pose", paint=self._fields.layout.projection.invalidate
        )
        rows: dict[Host, list[dict[str, str]]] = {}
        for marker in changes:
            rows.setdefault(marker.owner, []).append(
                {"keyword": marker.key.value, "content": str(marker.value)}
            )
        for owner, values in rows.items():
            self._objects.require_current(owner, "pose marker owner")
            # These unreferenced annotations have optional IDs. Allocating a
            # document ID would make unrelated requests depend on read order.
            self._prepare(
                plan,
                unwrap(owner),
                Annotation.__spec_id__,
                "annotations",
                values,
                anonymous=True,
            )
        with self._objects.__cdxml_indexing__(undo):
            plan.commit()

    def collection_edit(self) -> AbstractContextManager[object]:
        """Enter native mutation after any caller-supplied values have been collected."""
        return self._fields.delegated()

    def check_collection(self, parent: etree.Element | None, member: str) -> None:
        """A retained collection or iterator obeys the current input contract."""
        self._objects.check_access()
        if (inputs := self._fields.inputs) is not None:
            owner = self._objects.wrap(parent) if parent is not None else None
            inputs.require_collection(owner, member)

    def observe_collection(self, parent: etree.Element | None, member: str) -> None:
        self.check_collection(parent, member)
        if member == Annotation.__spec_id__ and self._fields.layout.model.pending:
            with self._fields.delegated():
                self.observe_annotations(parent)

    def observe_annotations(self, parent: etree.Element | None) -> None:
        if self._fields.layout.model.pending:
            owner = self._objects.wrap(parent) if parent is not None else None
            self._fields.layout.require_markers(owner)

    def collection(
        self, parent: etree.Element, object_type: str
    ) -> XMLBackedCollection[CDXMLElement]:
        return XMLBackedCollection(
            self._objects,
            self,
            parent,
            object_type,
            OBJECT_BY_SPEC_ID[object_type],
            collection_name(parent, object_type),
        )

    def _placement(
        self, parent: etree.Element, object_type: str, name: str, child: ObjectMetadata, count: int
    ) -> Position:
        parent_id = spec_id_for(parent)
        if parent_id is None:
            raise MutationError("parent has no generated child collection metadata")

        owner = OBJECT_METADATA[parent_id]
        route = next(
            (
                item
                for item in owner.children
                if item.object_type == object_type and item.collection_name == name
            ),
            None,
        )
        if route is None or parent_id not in child.allowed_parents:
            raise MutationError(
                f"{child.python_name} is not available in {owner.python_name}.{name}"
            )
        if route.max_occurs is not None:
            members = self._objects.__cdxml_collections__.members(parent, object_type)
            if len(members) + count > route.max_occurs:
                raise MutationError(f"{owner.python_name}.{name} reached its maximum cardinality")
        return insertion_index(
            parent, owner, child, count, self._objects.__cdxml_collections__.append_state(parent)
        )

    def _stage(
        self,
        parent: etree.Element,
        object_type: str,
        values: Mapping[str, object],
        related: list[CDXMLElement] | None = None,
    ) -> tuple[etree.Element, object]:
        metadata = OBJECT_METADATA[object_type]
        supplied, explicit_id = creation_fields(object_type, values)
        # Use the destination document's allocator without attaching the staged node.
        child = parent.makeelement(metadata.chemdraw_tag or metadata.xml_tag)
        # Stable sort keeps user attribute order while encoding ObjectTag.Value last.
        for key in sorted(
            supplied, key=lambda k: metadata.properties[k].codec == "object_tag_value"
        ):
            prop = metadata.properties[key]
            context = codec_context(child, prop)
            raw = self._fields.encode(key, supplied[key], context_attributes=context)
            if raw is not None:
                if related is not None and prop.reference_target is not None:
                    targets = reference_members(self._objects.wrap(parent), key, supplied[key])
                    if targets:
                        related.extend(targets)
                if prop.storage == "text":
                    child.text = raw
                else:
                    child.set(prop.xml_name, raw)
        return child, explicit_id

    def _prepare(
        self,
        plan: MutationPlan,
        parent: etree.Element,
        object_type: str,
        name: str,
        items: Sequence[Mapping[str, object]],
        *,
        new_table: bool = False,
        anonymous: bool = False,
        before_run: TextRun | None = None,
        related: list[CDXMLElement] | None = None,
    ) -> tuple[list[etree.Element], bool]:
        metadata = OBJECT_METADATA.get(object_type)
        if metadata is None:
            raise MutationError(f"object type {object_type!r} is not generated")
        index, after = self._placement(parent, object_type, name, metadata, len(items))
        if before_run is not None:
            # In a caption each run is a repeatable alternative. Inserting beside
            # another run leaves the order of retained nodes and mixed text intact.
            kind, _ = self._objects.require_current(before_run, "following text run")
            sibling = unwrap(before_run)
            if (
                kind != TextRun.__spec_id__
                or kind != object_type
                or sibling.getparent() is not parent
            ):
                raise MutationError("the following run must belong to this text")
            index, after = parent.index(sibling), None
        if object_type == "color":
            check_color_append(self._objects, parent, len(items), new_table=new_table)
        staged = [self._stage(parent, object_type, values, related) for values in items]
        plan.ids.assign(parent, object_type, staged, anonymous=anonymous)
        children = [element for element, _ in staged]
        if index is not None or not children or self.member_order is None:
            plan.insert(parent, children, index, append_state=after)
            return children, index is None

        undo = self._objects.__cdxml_transaction__
        assert undo is not None
        extends_drawing = True
        for batch, before in self.member_order.batches(parent, object_type, children, undo):
            state = after
            if before is not None:
                # A freely repeated alternative keeps its last child and suffix state.
                state = self._objects.__cdxml_collections__.append_state(parent)
                # A trailing local-axes annotation is outside the page's draw order.
                extends_drawing &= (
                    before.getnext() is None and spec_id_for(before) == Annotation.__spec_id__
                )
            plan.insert(parent, batch, None, append_state=state, before=before)
        return children, extends_drawing

    def create_child(
        self,
        parent: etree.Element,
        object_type: str,
        collection_name: str,
        values: Mapping[str, object],
        *,
        first_row: Mapping[str, object] | None = None,
    ) -> CDXMLElement:
        return self.create_many(
            parent, object_type, collection_name, [values], first_row=first_row
        )[0]

    def create_many(
        self,
        parent: etree.Element,
        object_type: str,
        name: str,
        items: Sequence[Mapping[str, object]],
        *,
        first_row: Mapping[str, object] | None = None,
        before_run: TextRun | None = None,
    ) -> list[CDXMLElement]:
        """Preflight an ordered batch, including any initial table rows, in one plan."""
        self._objects.ensure_attached(parent, "parent")
        if not items:
            return []
        self._fields.require_member(object_type, parent)
        if object_type == Annotation.__spec_id__:
            self.observe_annotations(parent)
        plan = MutationPlan(self._objects, "child insertion")
        related: list[CDXMLElement] = []
        children, append = self._prepare(
            plan, parent, object_type, name, items, before_run=before_run, related=related
        )
        initial = initial_rows(self._objects.ids, object_type, first_row)
        if initial is not None:
            row_kind, rows = initial
            table = children[0]
            self._prepare(
                plan, table, row_kind, collection_name(table, row_kind), rows, new_table=True
            )
        wrappers = [self._objects.wrap(child) for child in children]
        self._fields.created(wrappers)
        self._fields.layout.inserting(parent, wrappers, append=append)
        if self._fields.layout.appending_resources(
            plan, object_type
        ) or self._fields.layout.appending_metadata(plan, parent, wrappers):
            plan.commit()
            return wrappers
        owner = self._objects.wrap(parent)
        kind = type(wrappers[0])
        layout = self._fields.layout
        with layout.mutating(*related, parent=owner, inserted=kind, links=bool(related)):
            if layout.enabled:
                layout.joining(plan, owner, wrappers)
                layout.stage(
                    plan,
                    on_membership(
                        owner,
                        kind,
                        appended=tuple(wrappers) if append else (),
                        related=tuple(related),
                    ),
                )
            plan.commit()
        return wrappers

    def group(self, items: Sequence[CDXMLElement]) -> Group:
        self._fields.require_member(Group.__spec_id__)
        for item in items:
            self._fields.require_owner(item)
        root = self._objects.__cdxml_collections__.root
        staged = self._stage(root, Group.__spec_id__, {})
        node = staged[0]
        group = self._objects.wrap(node)
        if not isinstance(group, Group):
            raise MutationError("cannot construct a group")
        parent, children = group_members(self._objects, items, group)
        self._fields.created((group,))
        plan = MutationPlan(self._objects, "group components")
        target = unwrap(parent)
        plan.ids.assign(target, Group.__spec_id__, [staged])
        plan.insert(target, [node], target.index(children[0]), append_state=None)
        plan.regroup(target, node, children, promote=False)
        with self._fields.layout.mutating(*items, parent=parent):
            if any(isinstance(item, Host) and axes(item) for item in items):
                # Keep existing local coordinates relative to their original axes.
                # A center inferred from the new group's ink would shift every
                # authored descendant on import, even before the first gesture.
                self._prepare(
                    plan,
                    node,
                    Annotation.__spec_id__,
                    "annotations",
                    [{"keyword": Hint.AXES.value, "content": LocalAxes().encode()}],
                )
            self._fields.layout.reparent(plan, children)
            if self._fields.layout.enabled:
                self._fields.layout.stage(plan, on_grouping(parent, group))
            plan.commit()
        return group

    def ungroup(self, group: Group) -> tuple[CDXMLElement, ...]:
        self._fields.require_member(Group.__spec_id__)
        self._fields.require_owner(group)
        parent, children, retired = ungroup_members(self._objects, group)
        result = tuple(
            self._objects.wrap(child) for child in children if isinstance(child.tag, str)
        )
        plan = MutationPlan(self._objects, "ungroup components")
        target, node = unwrap(parent), unwrap(group)
        with self._fields.layout.mutating(group, parent=parent):
            self._fields.layout.retain_detached(plan, group, keep_children=True)
            for row in retired:
                self._fields.layout.materialize_marker(plan, row)
                plan.detach(node, unwrap(row), protect=True)
            plan.regroup(target, node, children, promote=True)
            self._fields.layout.reparent(plan, children, group)
            plan.detach(target, node, protect=False)
            if self._fields.layout.enabled:
                self._fields.layout.stage(plan, on_grouping(parent, None))
            self._fields.layout.retire(plan, node)
            for row in retired:
                self._fields.layout.retire(plan, unwrap(row))
            plan.commit()
        return result

    def _label(self, plan: MutationPlan, node: Node, text: Text, content: str) -> None:
        self._fields.require_target(TextRun.content.property_id)
        self._fields.require_owner(text)
        self._objects.require_current(text, "atom label")
        if text.parent is not node or len(text.runs) != 1:
            raise MutationError("expected a single styled run on the specified atom")
        run = unwrap(text.runs[0])
        if len(run):
            raise MutationError("cannot replace an atom label containing opaque children")
        value = self._fields.encode(TextRun.content.property_id, content)
        plan.text(run, value, clear_tails=False)

    def apply_relabels(self, changes: tuple[Relabel | RetainedRuns, ...], undo: ExitStack) -> None:
        """Keep the retained characters and their candidate metrics in one journal."""
        plan = MutationPlan(self._objects, "retained labels")
        chemistry = False
        for change in changes:
            if isinstance(change, RetainedRuns):
                self._fields.require_target(TextRun.content.property_id)
                for run, content in change.changes:
                    self._objects.require_current(run, "caption run")
                    self._fields.require_owner(run)
                    if run.parent is not change.owner:
                        raise MutationError("a caption can replace only its own runs")
                    element = unwrap(run)
                    if len(element):
                        raise MutationError("cannot replace a run containing opaque children")
                    value = self._fields.encode(TextRun.content.property_id, content)
                    plan.text(element, value, clear_tails=False)
                continue
            chemistry = True
            plan.attributes(self._fields.atom_changes(change.node, change.fields))
            self._label(plan, change.node, change.text, change.content)
        if chemistry:
            plan.after_change(lambda touched: self._fields.layout.changed(touched, measured=True))
        else:
            # The candidate publishes these exact glyphs. No index or source
            # binding changes for a character-only edit.
            plan.after_change(lambda _touched: self._fields.layout.projection.invalidate())
        plan.commit(transaction=undo)

    def apply_atom(
        self,
        node: Node,
        fields: Mapping[str, object],
        retire: Text | None,
        label: tuple[Text, str, Point2D | None] | None,
    ) -> None:
        """Revise a pre-placed atom and optionally retire its old label atomically.

        The caller owns explicit glyph placement. The node and incident bonds
        need one measurement of the final chemical state, including its labels.
        """
        if retire is not None:
            self._fields.require_member(Text.__spec_id__)
        edits = self._fields.atom_changes(node, fields)
        if retire is not None:
            if label is not None:
                raise MutationError("cannot both replace and remove an atom label")
            self.remove_child(unwrap(node), Text.__spec_id__, retire, protect=True, changes=edits)
            return
        if not edits and label is None:
            return
        with self._fields.layout.mutating(node):
            plan = MutationPlan(self._objects, "atom specification")
            plan.attributes(edits)
            if label is not None:
                text, content, position = label
                self._label(plan, node, text, content)
                if self._fields.layout.enabled:
                    self._fields.layout.stage(plan, on_relabel(node, text, position))
            elif self._fields.layout.enabled:
                self._fields.layout.stage(plan, on_membership(node, Text))
            plan.commit()

    def remove_child(
        self,
        parent: etree.Element,
        object_type: str,
        value: CDXMLElement,
        *,
        protect: bool = False,
        changes: Iterable[AttributeEdit] = (),
    ) -> None:
        """Detach a direct member, optionally protecting the whole departing subtree."""
        self._objects.ensure_attached(parent, "parent")
        self._objects.require_current(value, "collection member")
        self._fields.require_member(object_type)
        self._fields.require_owner(value)
        expected_type = OBJECT_BY_SPEC_ID[object_type]
        if type(value) is not expected_type:
            raise MutationError(f"collection removal requires a {expected_type.__name__} wrapper")
        child = unwrap(value)
        if child.getparent() is not parent:
            raise MutationError("element is detached or is not a direct member of this collection")
        plan = MutationPlan(self._objects, "child removal")
        plan.attributes(changes)
        with self._fields.layout.removing(value, self._objects.wrap(parent)):
            self._fields.layout.retain_detached(plan, value)
            plan.detach(parent, child, protect=protect)
            if self._fields.layout.enabled:
                self._fields.layout.stage(
                    plan, on_membership(self._objects.wrap(parent), expected_type, related=(value,))
                )
                if not protect:
                    self._fields.layout.preserve_links(plan, child.iter())
            self._fields.layout.retire(plan, child)
            plan.commit()
