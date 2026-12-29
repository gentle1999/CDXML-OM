"""Validate typed values and stage field edits."""

from __future__ import annotations

from collections.abc import Generator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from typing import Protocol, cast

from lxml import etree

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om._generated.enums import NodeType
from cdxml_om._generated.models import Annotation, Bond, Node, TextRun
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.codecs import decode_property_value, encode_property_value
from cdxml_om.core.editing.atoms import ChemicalLabel
from cdxml_om.core.editing.importer import Importer
from cdxml_om.core.editing.inputs import creation_fields, is_value_sequence
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.core.editing.resources.plans import plan_font_id
from cdxml_om.core.editing.transaction import MutationPlan
from cdxml_om.core.errors import CodecError, MutationError
from cdxml_om.core.markers import Hint
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.registry.objects import ProjectionInputs
from cdxml_om.core.schema.attributes import (
    AttributeEdit,
    codec_context,
    read_property_attribute,
)
from cdxml_om.core.schema.bindings import field_for, metadata_for
from cdxml_om.geometry.coordinates import ComponentCoordinate, GeometryModel, binding_for
from cdxml_om.geometry.coordinates.bindings import CoordinateValue
from cdxml_om.geometry.coordinates.state import Control, Parameter
from cdxml_om.geometry.operations.context import FollowerTarget, RetainedRuns
from cdxml_om.geometry.operations.controls import Effect, controls_for
from cdxml_om.geometry.operations.gestures import MotionBatch
from cdxml_om.geometry.operations.relations import Relation
from cdxml_om.layout import on_field


def reference_members(
    host: CDXMLElement, key: str, value: object
) -> tuple[CDXMLElement, ...] | None:
    """Only geometric links can change the placement of referenced components."""
    relation = Relation.of(key)
    if relation is Relation.DESCRIPTIVE:
        return None
    references = value if is_value_sequence(value) else (value,)
    return tuple(
        ref
        for ref in references
        if isinstance(ref, CDXMLElement) and relation.participant(host, ref)
    )


class ProjectionScope(Protocol):
    """The adapter identifies the particular instances covered by its declarations."""

    def require(self, owner: CDXMLElement, *, insert: str | None = None) -> None: ...

    def created(self, children: Sequence[CDXMLElement]) -> None: ...


_DIRECT = nullcontext(None)


class FieldWriter:
    """Write generated fields against a document's object registry."""

    __slots__ = ("_objects", "_targets", "_members", "_scope", "layout")

    def __init__(self, objects: ObjectRegistry, controls: Importer) -> None:
        self._objects = objects
        self._targets: frozenset[str] | None = None
        self._members: frozenset[str] | None = None
        self._scope: ProjectionScope | None = None
        self.layout = GeometrySession(objects, self.encode, controls)

    @property
    def inputs(self) -> ProjectionInputs | None:
        """The registry and its retained allocators share the active read contract."""
        return self._objects.__cdxml_inputs__

    @inputs.setter
    def inputs(self, value: ProjectionInputs | None) -> None:
        self._objects.__cdxml_inputs__ = value

    @contextmanager
    def projecting(
        self,
        fields: frozenset[str] | None,
        members: frozenset[str] | None,
        scope: ProjectionScope | None = None,
        inputs: ProjectionInputs | None = None,
    ) -> Generator[None, None, None]:
        """Constrain a rule's reads and writes. A child factory owns its own contract."""
        previous = self._targets, self._members, self._scope, self.inputs
        try:
            self._targets, self._members, self._scope, self.inputs = fields, members, scope, inputs
            yield
        finally:
            self._targets, self._members, self._scope, self.inputs = previous

    def delegated(
        self, inputs: ProjectionInputs | None = None
    ) -> AbstractContextManager[ProjectionInputs | None]:
        """Native operations use their own read dependencies. Write checks remain active."""
        if self.inputs is None and inputs is None:
            return self._objects.__cdxml_operation__()
        return self._switch_inputs(inputs)

    def observing(self) -> AbstractContextManager[ProjectionInputs | None]:
        """Reuse the direct path for scalar reads that cannot trigger a solve."""
        if self.inputs is None and not self.layout.model.pending:
            return _DIRECT
        return self.delegated()

    @contextmanager
    def _switch_inputs(
        self, inputs: ProjectionInputs | None
    ) -> Generator[ProjectionInputs | None, None, None]:
        previous = self.inputs
        try:
            self.inputs = inputs
            yield previous
        finally:
            self.inputs = previous

    def require_owner(
        self, owner: CDXMLElement | etree.Element, *, insert: str | None = None
    ) -> None:
        if self._scope is not None:
            native = owner if isinstance(owner, CDXMLElement) else self._objects.wrap(owner)
            self._scope.require(native, insert=insert)

    def created(self, children: Sequence[CDXMLElement]) -> None:
        if self._scope is not None:
            self._scope.created(children)

    def require_member(self, spec: str, parent: etree.Element | None = None) -> None:
        if self._members is not None and spec not in self._members:
            raise TypeError(f"undeclared projection member {spec}")
        if parent is not None:
            self.require_owner(parent, insert=spec)

    def require_resource_edit(self) -> None:
        """Creating a resource never grants permission to rewrite its other users."""
        if self._scope is not None or self._targets is not None or self._members is not None:
            raise TypeError("undeclared projection edit of a shared resource table")

    def require_target(self, key: str | None) -> None:
        """A whole-selection gesture has no single field and belongs to the pose pass."""
        if self._targets is not None and key not in self._targets:
            raise TypeError(f"undeclared projection output {key}")

    def _reference_id_for_wrapper(
        self,
        value: object,
        property_id: str,
        target_type: str,
    ) -> int:
        if not isinstance(value, CDXMLElement):
            raise MutationError(
                f"{property_id} requires an attached CDXMLElement reference",
                property_id=property_id,
            )
        if target_type != "*":
            expected_type = OBJECT_BY_SPEC_ID[target_type]
            if type(value) is not expected_type:
                raise MutationError(
                    f"{property_id} requires an exact {expected_type.__name__} wrapper",
                    property_id=property_id,
                )
        try:
            return self._objects.require_identity(value, f"{property_id} target").value
        except MutationError as exc:
            exc.property_id = property_id
            raise

    def encode(
        self,
        property_id: str,
        value: object,
        *,
        context_attributes: Mapping[str, str] | None = None,
    ) -> str | None:
        prop = PROPERTY_METADATA[property_id]
        if value is None:
            if prop.required:
                raise MutationError(
                    f"required property {property_id!r} cannot be cleared",
                    property_id=property_id,
                )
            return None

        if prop.reference_target is not None:
            if prop.reference_many:
                if not is_value_sequence(value):
                    raise MutationError(
                        f"{property_id} requires a sequence of object references",
                        property_id=property_id,
                    )
                encoded_ids: list[int] = []
                for item in value:
                    if item is None and prop.reference_null_sentinel is not None:
                        encoded_ids.append(prop.reference_null_sentinel)
                        continue
                    if item is None:
                        raise MutationError(
                            f"{property_id} does not allow null references",
                            property_id=property_id,
                        )
                    target_id = self._reference_id_for_wrapper(
                        item, property_id, prop.reference_target
                    )
                    if target_id == prop.reference_null_sentinel:
                        raise MutationError(
                            f"{property_id} cannot reference object ID {target_id}; "
                            "that value is its null-slot sentinel",
                            property_id=property_id,
                        )
                    encoded_ids.append(target_id)
                value = tuple(encoded_ids)
            else:
                value = self._reference_id_for_wrapper(value, property_id, prop.reference_target)

        return self.encode_scalar(property_id, value, context_attributes)

    @staticmethod
    def encode_scalar(
        property_id: str, value: object, context_attributes: Mapping[str, str] | None
    ) -> str:
        """Check a non-null value after any document references have been resolved."""
        try:
            return encode_property_value(
                property_id, value, context_attributes=context_attributes, coerce=True
            )
        except (OverflowError, ValueError) as exc:
            raise MutationError(
                "numeric value is outside the finite range", property_id=property_id
            ) from exc
        except CodecError as exc:
            raise MutationError(str(exc), property_id=property_id) from exc

    @staticmethod
    def _validate_tag_type(element: etree.Element, raw_value: str | None) -> None:
        """Recheck the current ObjectTag value using the proposed type."""
        candidate_attributes = dict(element.attrib)
        if raw_value is None:
            candidate_attributes.pop("TagType", None)
        else:
            candidate_attributes["TagType"] = raw_value
        for key, prop in metadata_for(element).properties.items():
            if prop.codec != "object_tag_value":
                continue
            existing = element.get(prop.xml_name)
            if existing is None and prop.default is not None:
                existing = str(prop.default)
            if existing is not None:
                try:
                    decode_property_value(key, existing, context_attributes=candidate_attributes)
                except CodecError as exc:
                    raise MutationError(str(exc), property_id=key) from exc

    def _dependents(
        self,
        plan: MutationPlan,
        item: CDXMLElement,
        property_id: str,
        *,
        require_label: bool = False,
        target: CDXMLElement | None = None,
    ) -> None:
        """Resolve dependent content first. The layout pass only supplies coordinates."""
        label = ChemicalLabel.capture(item, property_id) if isinstance(item, Node) else None
        solve = on_field(
            item, property_id, target=target, changing_label=label.text if label else None
        )
        if require_label and (label is None or solve is None):
            raise MutationError("cannot synchronize this atom label automatically")
        if label and solve:
            label.stage(plan)
        self.layout.stage(plan, solve)

    def atom_changes(self, node: Node, fields: Mapping[str, object]) -> list[AttributeEdit]:
        """Preflight the same typed chemical fields as for a newly placed node."""
        self._objects.require_current(node, "atom")
        supplied, explicit_id = creation_fields(Node.__spec_id__, fields)
        allowed = {
            Node.node_type.property_id,
            Node.isotope.property_id,
            Node.element.property_id,
            Node.num_hydrogens.property_id,
        }
        if explicit_id is not None or not allowed.issuperset(supplied):
            raise MutationError("an atom update accepts chemical fields only")
        edits: list[AttributeEdit] = []
        target = unwrap(node)
        self.require_owner(node)
        for key, value in supplied.items():
            self.require_target(key)
            prop = PROPERTY_METADATA[key]
            raw, spelling = read_property_attribute(target, prop, key)
            if raw is not None and decode_property_value(key, raw) == value:
                continue
            edit = AttributeEdit(target, key, spelling or prop.xml_name, self.encode(key, value))
            if edit.changes_source():
                edits.append(edit)
        return edits

    def update_atom(self, node: CDXMLElement, *, element: int, num_hydrogens: int | None) -> None:
        """Preflight both inputs and resolve the automatic label only once."""
        if not isinstance(node, Node):
            raise MutationError("update_atom requires an attached Node")
        self._objects.require_current(node, "atom")
        if node.node_type is not NodeType.ELEMENT or node.generic_nickname or node.element_list:
            raise MutationError("update_atom requires an elemental atom")
        if type(element) is not int or not 1 <= element <= 118:
            raise MutationError(
                "element must be an atomic number from 1 to 118",
                property_id=Node.element.property_id,
            )
        if num_hydrogens is not None and (type(num_hydrogens) is not int or num_hydrogens < 0):
            raise MutationError(
                "num_hydrogens must be a nonnegative integer or None",
                property_id=Node.num_hydrogens.property_id,
            )
        edits = self.atom_changes(node, {"element": element, "num_hydrogens": num_hydrogens})
        if not edits:
            return
        plan = MutationPlan(self._objects, "atom update")
        plan.attributes(edits)
        with self.layout.mutating(node):
            if self.layout.enabled:
                self._dependents(
                    plan, node, Node.element.property_id, require_label=bool(node.texts)
                )
            plan.commit()

    def component_inputs(
        self, item: CDXMLElement, fields: frozenset[str], values: Mapping[str, object]
    ) -> tuple[tuple[Control, ...], tuple[Parameter, ...]]:
        """Decode a final drawing target with the same codecs as individual writes.

        The component declares its output bindings. Indexed links, resources and
        structural mutations still require their own transaction operations.
        """
        self._objects.require_current(item, "projected component")
        self.require_owner(item)
        element = unwrap(item)
        controls = controls_for(item)
        inputs: list[Control] = []
        parameters: list[Parameter] = []
        for name, value in values.items():
            key, prop = field_for(element, name)
            self.require_target(key)
            if key not in fields or prop.reference_target or prop.resource_reference:
                raise MutationError(f"undeclared or indexed target {name}", property_id=key)
            raw = self.encode(key, value, context_attributes=codec_context(element, prop))
            decoded = decode_property_value(key, raw) if raw is not None else None
            if slot := binding_for(item, key):
                inputs.append(Control(item, slot, cast(CoordinateValue | None, decoded)))
            elif controls.effect(key) is Effect.DRAWING:
                if getattr(item, prop.name) != decoded:
                    parameters.append(Parameter(item, key, decoded))
            else:
                raise MutationError(f"unsupported drawing input {name}", property_id=key)
        return tuple(inputs), tuple(parameters)

    def project_controls(
        self,
        rows: Mapping[CDXMLElement, tuple[frozenset[str], Mapping[str, object]]],
        parts: tuple[tuple[Control, ...], ...],
        followers: tuple[tuple[CDXMLElement, FollowerTarget], ...],
        *,
        motion: MotionBatch | None = None,
    ) -> None:
        """Validate each component's own contract before solving the shared target."""
        target = GeometryModel()
        parameters: list[Parameter] = []
        for item, (fields, values) in rows.items():
            inputs, settings = self.component_inputs(item, fields, values)
            for control in inputs:
                target.propose(ComponentCoordinate(item, control.slot, control.value, target))
            parameters.extend(settings)
        owners = dict.fromkeys(rows)
        for group in parts:
            parent = group[0].owner.parent
            for part in group:
                owner = part.owner
                self._objects.require_current(owner, "projected component")
                self.require_target(part.property_id)
                self.require_owner(owner)
                if (
                    owner in owners
                    or parent is None
                    or owner.parent is not parent
                    or part.value is None
                    or binding_for(owner, part.property_id) is not part.slot
                    or controls_for(owner).part_target(part.slot, part.value) is None
                ):
                    raise MutationError(
                        f"invalid {part.slot.name} assignment to a composite component"
                    )
                target.propose(ComponentCoordinate(owner, part.slot, part.value, target))
                owners[owner] = None
        for host, follower in followers:
            self._objects.require_current(host, "component host")
            relabel = follower.relabel
            if isinstance(relabel, RetainedRuns):
                if relabel.owner is not host or follower.owners != (host,):
                    raise MutationError("a caption must own its retained runs")
                owners[host] = None
                for param in follower.parameters:
                    run = param.owner
                    self._objects.require_current(run, "caption run")
                    if (
                        not isinstance(run, TextRun)
                        or run.parent is not host
                        or param.property_id != TextRun.face.property_id
                    ):
                        raise MutationError("a caption can only style its own runs")
                    self.encode(param.property_id, param.value)
                    parameters.append(param)
                continue
            if relabel is not None:
                if relabel.node is not host or relabel.text.parent is not host:
                    raise MutationError("an atom must own its replacement label")
                owners[host] = None
            elif host not in rows:
                raise MutationError("a follower requires its own component target")
            for child in follower.owners:
                self._objects.require_current(child, "component follower")
                if child in owners or child.parent is not (host if relabel else host.parent):
                    raise MutationError("a component must own each finalized placement once")
                owners[child] = None
            for field in follower.parameters:
                edge = field.owner
                self._objects.require_current(edge, "component contact")
                if not isinstance(edge, Bond) or not (
                    (field.property_id == Bond.begin_attach.property_id and edge.begin is host)
                    or (field.property_id == Bond.end_attach.property_id and edge.end is host)
                ):
                    raise MutationError("an atom can only assign its own bond contact")
                owners[edge] = None
                parameters.append(field)
        if motion is not None:
            # Static components have passed the same ownership and binding
            # checks as in an ordinary field-only submission.
            motion.independent = frozenset(owners)
            motion.controls.extend(Control(c.owner, c.slot, c.value) for c in target)
            motion.followers.extend(f for _, f in followers)
            motion.parameters.extend(parameters)
            self.layout.project_motions(motion)
            return
        self.layout.project_controls(
            tuple(owners),
            target,
            tuple(parameters),
            parts=bool(parts),
            followers=tuple(f for _, f in followers),
        )

    def write_field(self, element: etree.Element, property_id: str, value: object) -> None:
        self._objects.ensure_attached(element, "edited element")
        property_id, prop = field_for(element, property_id)
        self.require_target(property_id)
        self.require_owner(element)
        if prop.name == "id" and metadata_for(element).id_scope == "document":
            raise MutationError(
                "document-scoped object IDs are read-only; use document.rename_id(...) instead",
                property_id=property_id,
            )
        direct_text = prop.datatype == "spectrum_data"
        if prop.storage == "text" and len(element) and not direct_text:
            raise MutationError(
                f"cannot replace {property_id!r} because the element contains opaque children",
                property_id=property_id,
            )
        raw_value = self.encode(property_id, value, context_attributes=codec_context(element, prop))
        edit: AttributeEdit | None = None
        if prop.storage == "text":
            previous = element.text
        else:
            try:
                previous, spelling = read_property_attribute(element, prop, property_id)
            except CodecError as exc:
                raise MutationError(str(exc), property_id=property_id) from exc
            name = spelling or prop.xml_name
            if name == "TagType":
                self._validate_tag_type(element, raw_value)
            edit = AttributeEdit(element, property_id, name, raw_value)

        item = self._objects.wrap(element) if self.layout.enabled else None
        if item is not None and edit is not None:
            if slot := binding_for(item, property_id):
                # Normalize accepted tuple inputs once. Preserve explicit field
                # assignment even if a damaged legacy object cannot be measured.
                decoded = (
                    cast(CoordinateValue, decode_property_value(property_id, raw_value))
                    if raw_value is not None
                    else None
                )
                self.layout.edit(Control(item, slot, decoded))
                return
            controls = controls_for(item)
            effect = controls.effect(property_id)
            if (
                effect in (Effect.PAINT, Effect.GLYPH_COLOR, Effect.METADATA)
                and not self._objects.raw_exposed
            ):
                # Resource references still use indexed, rollback-safe writes.
                # Neither color nor annotation content can change frame or topology.
                if previous is None:
                    self.layout.prepare_paint(item)
                plan = MutationPlan(
                    self._objects,
                    "annotation update" if effect is Effect.METADATA else "color update",
                    property_id,
                    paint=lambda: self.layout.repaint(
                        item, effect=effect, key=property_id, previous=previous
                    ),
                )
                if isinstance(item, Annotation):
                    activating = property_id == Annotation.keyword.property_id and raw_value in (
                        Hint.AXES,
                        Hint.ZOOM,
                        Hint.TURN,
                    )
                    self.layout.materialize_marker(plan, item, activating=activating)
                plan.attributes([edit])
                plan.commit()
                return
            if (
                effect
                and effect not in (Effect.ATOM_LABEL, Effect.FONT)
                and property_id not in controls.decode_context
                and prop.reference_target is None
                and prop.resource_reference is None
            ):
                # Widths, spacing, visibility, etc. affect geometry but have no
                # index or character-data side effects. Keep them as OM inputs.
                parameter = (
                    decode_property_value(property_id, raw_value) if raw_value is not None else None
                )
                self.layout.edit(Parameter(item, property_id, parameter))
                return

        # Pending native controls above can differ from the retained XML. Only
        # elide fully materialized attributes, after validation and routing.
        # A virtual DTD default still needs to become an explicit attribute.
        plan = MutationPlan(self._objects, "field update", property_id)
        current = (
            self.layout.replacing_reference(plan, item, property_id)
            if item is not None and prop.reference_target is not None
            else None
        )
        if current is not None:
            previous = current.value
        if edit is None:
            plan.text(element, raw_value, clear_tails=direct_text)
        elif property_id == "font.id" and raw_value is not None:
            # Validate the owner before eliding a same-number assignment.
            if not plan_font_id(self._objects, plan, edit):
                return
        elif current is None and not edit.changes_source():
            return
        else:
            plan.attributes([edit])
        targets: tuple[CDXMLElement, ...] = (item,) if item is not None else ()
        linked = (
            reference_members(item, property_id, value)
            if item is not None and prop.reference_target is not None
            else None
        )
        targets += linked or ()
        with self.layout.mutating(*targets, property_id=property_id, links=linked is not None):
            if item is not None and previous != raw_value:
                self._dependents(
                    plan,
                    item,
                    property_id,
                    target=value if isinstance(value, CDXMLElement) else None,
                )
                if prop.reference_target is not None:
                    self.layout.reconnect(plan, (item,))
            plan.commit()
