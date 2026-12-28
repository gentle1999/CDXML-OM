"""Bridge document transactions, the logical model and CDXML output."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, replace
from dataclasses import field as data_field
from functools import partial

from lxml import etree

from cdxml_om._generated.models import (
    Annotation,
    Arrow,
    Bond,
    CDXMLRoot,
    Fragment,
    Graphic,
    Group,
    Node,
    Page,
    Text,
    TextRun,
)
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import Point2D, Point3D
from cdxml_om.core.handles import UndoLog, restore_writer
from cdxml_om.core.markers import Hint, MarkerValue, decode_marker
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectReference, ObjectRegistry
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.core.schema.annotations import annotation_link
from cdxml_om.core.schema.attributes import AttributeEdit
from cdxml_om.core.schema.bindings import field_id
from cdxml_om.core.views import NumericInput
from cdxml_om.geometry.coordinates import GeometryModel, binding_for
from cdxml_om.geometry.coordinates.bindings import (
    BOX,
    POSITION,
    RUN_SIZE,
    XYZ,
    Binding,
    CoordinateValue,
    Writer,
)
from cdxml_om.geometry.coordinates.inputs import Initial, InitialParameter
from cdxml_om.geometry.coordinates.state import (
    Control,
    ControlRead,
    Parameter,
    Placement,
    Query,
    Source,
)
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations import GeometryEdit, Selection
from cdxml_om.geometry.operations.authored import axes
from cdxml_om.geometry.operations.context import FollowerTarget
from cdxml_om.geometry.operations.controls import METADATA_ONLY, controls_for
from cdxml_om.geometry.operations.following import MotionFollowers
from cdxml_om.geometry.operations.gestures import MotionBatch
from cdxml_om.geometry.operations.markers import (
    Host,
    InferredFrame,
    inferred_frames,
    moved_axes,
    promoted_axes,
)
from cdxml_om.geometry.operations.pens import PEN_FIELDS
from cdxml_om.geometry.visibility import Scope, containers
from cdxml_om.layout import Reflow, on_membership
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.layout.plan import Layout
from cdxml_om.layout.scene import savepoint
from cdxml_om.layout.schedule import MutationRead, Operation

from .importer import Importer
from .links import LinkProjection
from .projection import CDXMLProjection, Encode, ProjectedTree
from .sources import SourceIndex
from .transaction import MutationPlan


@dataclass(slots=True)
class _Insertion:
    """Collect the direct children of a newly placed branch in native order."""

    parent: Group | Page
    appended: list[CDXMLElement] = data_field(default_factory=list[CDXMLElement])
    ordered: bool = True


class GeometrySession:
    """Keep renderer-independent edits typed until the next geometry read."""

    def __init__(self, objects: ObjectRegistry, encode: Encode, controls: Importer) -> None:
        self._objects = objects
        self._sources = SourceIndex(objects)
        self.model = LogicalGeometry(self._sources, basis=controls.basis)
        self._controls = controls
        self.projection = CDXMLProjection(self.model, encode)
        self._links = LinkProjection(objects, self.projection, self._sources)
        self.model.solver.project_links = self._links
        self.model.solver.capture_frames = self._motion_frames
        self.model.axes.independent = self._independent_frame
        self.model.schedule.shared_frame = self._shared_frame
        self.enabled = True
        self._syncing = False
        self._constructing = False
        self._insertion: _Insertion | None = None
        self._undo: ExitStack | None = None
        self._failed_read: BaseException | None = None
        self._followers: MotionFollowers | None = None

    def _shared_frame(self, group: Group) -> bool:
        return (
            self.model.solver.native_metadata
            and self._controls.frames.has_members(unwrap(group))
            and axes(group) is None
        )

    def _independent_frame(self, scope: Scope) -> bool:
        return (
            self.enabled
            and not self._objects.raw_exposed
            and self._controls.frames.carries(unwrap(scope))
            and self.model.schedule.topology.independent(scope)
        )

    def _motion_frames(self, owners: Iterable[CDXMLElement]) -> tuple[InferredFrame, ...]:
        if not self._controls.frames:
            return ()
        return inferred_frames(
            self._frame_members(owners), self.model.drawing, self._independent_frame
        )

    def _frame_members(
        self,
        owners: Iterable[CDXMLElement],
        *,
        carried: Iterable[CDXMLElement] | None = None,
    ) -> Iterator[tuple[Group, Host]]:
        """Find declared child frames sharing a moved or remeasured group."""
        frames = self._controls.frames
        if not frames:
            return
        selected = set(owners)
        enclosing = {
            unwrap(group)
            for item in selected
            for group in containers(item)
            if isinstance(group, Group)
        }
        branches = selected if carried is None else carried
        for parent, child in frames.members(enclosing, map(unwrap, branches)):
            owner, member = self._objects.wrap(parent), self._objects.wrap(child)
            if isinstance(owner, Group) and isinstance(member, Host):
                yield owner, member

    @contextmanager
    def recording(self, undo: ExitStack) -> Generator[None, None, None]:
        """Keep a failed plan isolated even when its enclosing batch continues."""
        undo.callback(setattr, self.model, "version", self.model.version)
        self.projection.preserve(undo)
        with restore_writer(self, "_undo"):
            self._undo = undo
            with (
                self._sources.tracking(undo),
                self.model.state.tracking(undo),
                self.model.drawing.tracking(undo),
            ):
                yield

    @contextmanager
    def constructing(self, parent: Page | Group | None = None) -> Generator[None, None, None]:
        """Insert already placed subtrees and measure the existing boundary once.

        Canvas owns the target OM. Only new components may be written here.
        Reuse the normal insert path when a transformed branch needs to rebase
        its children or preserve an ancestor's as-yet unmeasured origin.
        """
        self.resolve(self.model.schedule.boundary(parent))
        transaction = self._objects.__cdxml_transaction__
        refresh = None
        update = None
        insertion = None
        if parent is not None:
            if (
                transaction is None
                or self.model.membership.inherits_pose(parent)
                or self.model.poses.basis(parent) is not None
            ):
                yield
                return
            refresh = on_membership(parent)
            update = self.model.drawing.update_for(parent)
            if update is not None:
                insertion = _Insertion(parent)
        previous, self._insertion = self._insertion, insertion
        enabled, self.enabled = self.enabled, False
        constructing, self._constructing = self._constructing, transaction is not None
        try:
            yield
        finally:
            self.enabled = enabled
            self._constructing = constructing
            self._insertion = previous
        if refresh is not None and transaction is not None:
            if update and insertion and insertion.ordered and insertion.appended:
                refresh = replace(
                    refresh, update=replace(update, appended=tuple(insertion.appended))
                )
            self.model.solver.reflow(refresh, transaction)
            self.projection.invalidate()

    @contextmanager
    def batch(self, *, native: bool = False) -> Generator[None, None, None]:
        """Publish a compound edit as one change, retaining inverses only until success.

        An adapter owns the metadata it projects. Public document transactions
        keep native ownership of derived frames and references.
        """
        if self._objects.transaction is not None:
            raise RuntimeError("a layout batch is already active")
        if self._objects.raw_exposed:
            raise RuntimeError(
                "finish editing writable XML and call reindex() before a transaction"
            )
        revision = self.model.version
        schedule = self.model.schedule
        # A projection shares its caller's journal until the drawing, object
        # identities and accepted page edits have all been published. A native
        # batch with no enclosing publication owns its own commit boundary.
        outer = self._undo
        with nullcontext(outer) if outer is not None else savepoint() as undo:
            # Release the writer before dropping the inverses. If interrupted
            # during release, rollback also clears the registry and read guard.
            undo.callback(setattr, self, "_failed_read", None)
            try:
                with (
                    schedule.isolate(revision, undo, links=bool(self._links)) as commit,
                    self.recording(undo),
                    self.model.solver.metadata_owner(native=native),
                ):
                    undo.callback(self._objects.__cdxml_set_transaction__, None)
                    self._objects.__cdxml_set_transaction__(undo)
                    yield
                    self.resolve(schedule.boundary())
                    self._sources.finish_batch()
                commit()
            finally:
                self._objects.__cdxml_set_transaction__(None)
                self._failed_read = None

    @contextmanager
    def savepoint(self) -> Generator[None, None, None]:
        """Isolate one native subtransaction without forcing the outer queue."""
        parent = self._objects.__cdxml_transaction__
        if parent is None or self._undo is not parent:
            raise RuntimeError("a savepoint requires an active native transaction")
        self._check_read_failure()
        schedule = self.model.schedule
        with savepoint(parent, nested=True) as undo:
            undo.callback(setattr, self, "_failed_read", None)
            with (
                schedule.isolate(self.model.version, undo, links=bool(self._links)) as commit,
                self.recording(undo),
                self._objects.__cdxml_nested_transaction__(undo),
            ):
                assert isinstance(undo, UndoLog)
                undo.defer()
                yield
                # Even a caught failed read invalidates the innermost draft.
                self._check_read_failure()
            commit()

    def before_change(self, append_to: etree.Element | None) -> None:
        if append_to is None:
            # Explicit whole-document operations, such as tag normalization.
            self.resolve()
            return
        if self.model.edited and not self._syncing and not self._objects.raw_exposed:
            self.projection.remember_order(self._objects.wrap(append_to), self._undo)

    @contextmanager
    def mutating(
        self,
        *members: CDXMLElement,
        parent: CDXMLElement | None = None,
        inserted: type[CDXMLElement] | None = None,
        property_id: str | None = None,
        links: bool = False,
    ) -> Generator[None, None, None]:
        """Preserve the old inputs for one indexed or membership transaction.

        Discover the participants before changing the tree. Capture old frames
        and solve the candidate against published controls only, so a nested
        page measurement cannot consume a pending sibling's operation.
        """
        if not self.model.pending and not self._links:
            yield
            return
        if inserted is None and property_id is None and len(members) == 1:
            target = members[0]
            if isinstance(target, Bond):
                # Deletion and ID changes inspect incoming links, including
                # a new crossing caused by an endpoint in another fragment.
                self.require_field(target, Bond.crossing_bonds.property_id)
        effect = Effect.NONE
        if property_id is not None and members:
            owner = members[0]
            declared = controls_for(owner).effect(property_id)
            if isinstance(owner, CDXMLRoot) or declared is Effect.FONT:
                effect = declared
        read = MutationRead(members, parent, inserted, effect, links)
        self.resolve(read)
        with self.model.published():
            yield

    def label_cleanup(self, fragment: Fragment) -> tuple[Node, ...]:
        schedule = self.model.schedule
        if self._objects.raw_exposed:
            schedule.topology.clear()
        return tuple(schedule.cleanup(fragment))

    def removing(self, item: CDXMLElement, parent: CDXMLElement) -> AbstractContextManager[None]:
        """A private nickname sheet leaves with its host but has its own writer queue."""
        private: tuple[CDXMLElement, ...] = ()
        if self.model.pending or self._links:
            private = tuple(
                owner
                for owner in self._objects.wrapped_subtree(unwrap(item))
                if owner is not item
                and isinstance(owner, (Fragment, Group))
                and isinstance(owner.parent, Node)
            )
        return self.mutating(item, *private, parent=parent, links=True)

    def prepare_paint(self, owner: CDXMLElement) -> None:
        """Preserve attribute insertion order without consuming unrelated motions."""
        if self.model.schedule.has_input(owner):
            self.resolve(ControlRead((owner,)))
        if self.model.edited:
            self.projection.remember_order(owner, self._undo)

    def repaint(
        self, owner: CDXMLElement, *, effect: Effect, key: str, previous: str | None
    ) -> None:
        if effect is Effect.GLYPH_COLOR:
            self.model.drawing.repaint(owner)
        elif (
            isinstance(owner, Annotation)
            and self._followers is not None
            and (
                owner.keyword == Hint.FOLLOW
                or (key == Annotation.keyword.property_id and previous == Hint.FOLLOW)
            )
        ):
            # The annotation index was just rebound. Queued gestures retain
            # their selection, but the next gesture must see the new link.
            self._followers = None
        self._local_change()

    def inserting(
        self, parent: etree.Element, members: list[CDXMLElement], *, append: bool
    ) -> None:
        if self._insertion and unwrap(self._insertion.parent) is parent:
            self._insertion.ordered &= append
            self._insertion.appended.extend(members)

    def appending_metadata(
        self, plan: MutationPlan, parent: etree.Element, members: list[CDXMLElement]
    ) -> bool:
        """New nonprinting records have no controls or inheritance exceptions.

        Reserve the regular insertion path for annotation references. Their
        intended parent is known before they are attached to the tree.
        """
        if type(members[0]) not in METADATA_ONLY or self._objects.raw_exposed:
            return False
        if (
            self.model.pending
            and self.model.solver.native_metadata
            and any(isinstance(row, Annotation) and row.keyword == Hint.AXES for row in members)
            and isinstance(owner := self._objects.wrap(parent), Host)
        ):
            # An annotation introduced now cannot participate in older gestures.
            self._require_axes(owner, changing=True)
        if any(annotation_link(unwrap(row), parent=parent) for row in members):
            return False
        plan.nonprinting(self._local_change)
        return True

    def appending_resources(self, plan: MutationPlan, kind: str) -> bool:
        """Creation reserves unused IDs and palette positions before committing.

        Previously bound rows keep their meaning. An initial palette may
        materialize implicit white/black rows with existing users, though.
        """
        if kind not in ("color", "color_table", "font", "font_table") or self._objects.raw_exposed:
            return False
        if kind == "color_table" and not self._objects.__cdxml_resources__.values(
            "color"
        ).isdisjoint((2, 3)):
            return False
        plan.nonprinting(self._local_change)
        return True

    def _local_change(self, _touched: set[etree.Element] | None = None) -> None:
        """The owning component has already refreshed its ink and placements."""
        self.model.advance()
        self.projection.invalidate()

    def changing(self, element: etree.Element, undo: ExitStack) -> None:
        if not self._syncing and self.model.poses.unmeasured:
            owner = self._objects.wrap(element)
            if isinstance(owner, CDXMLRoot):
                self.model.axes.before_defaults(undo)
            else:
                self.model.axes.before_edit((owner,), undo)

    def changed(self, touched: set[etree.Element] | None = None, *, measured: bool = False) -> None:
        self._followers = None
        pages = self._sources.refresh(touched, constructing=self._constructing)
        if not self._syncing:
            self.model.changed(pages, measured=measured)
        if self._objects.raw_exposed:
            # In live mode every placement was applied to XML in this transaction.
            self._links.clear()
            self.model.clear()
        self.projection.invalidate()

    def reset(self) -> None:
        self._followers = None
        self._sources.invalidate()
        self._links.clear()
        self.model.clear()
        self.projection.discard()

    def retire(self, plan: MutationPlan, subtree: etree.Element) -> None:
        """Discard detached controls inside the same plan as their XML removal."""

        def apply(undo: ExitStack) -> None:
            for owner in self._objects.wrapped_subtree(subtree):
                if isinstance(owner, Scope):
                    self.model.drawing.retire(owner)
                elif isinstance(owner, Bond):
                    self._links.hints.retire(owner, undo)
                self.model.discard(owner, undo)
                self.projection.retire(owner, undo)

        plan.dependent(apply)

    def numeric(self, owner: CDXMLElement, key: str) -> NumericInput | None:
        """Numeric views over direct text and context-sensitive inputs share the import row."""
        element = unwrap(owner)
        if self.enabled and not self._objects.raw_exposed and self._objects.attached(element):
            fact = self._controls.read(element, getattr(owner, "__spec_id__", ""), key)
            if isinstance(fact, InitialParameter) and isinstance(fact.value, NumericInput):
                return fact.value
        return None

    def read_marker(self, owner: Annotation, reader: FieldReader) -> MarkerValue | None:
        """Read the authored control without formatting and reparsing its CDXML spelling."""
        key = Annotation.content.property_id
        self.require_field(owner, key)
        value = self.read_input(owner, key, reader, marker=True)
        if isinstance(value, MarkerValue):
            return value
        if (
            not self.enabled
            or self._objects.raw_exposed
            or not self._objects.attached(unwrap(owner))
        ):
            return decode_marker(owner.keyword, value if isinstance(value, str) else None)
        return None

    def read_input(
        self, owner: CDXMLElement, key: str, reader: FieldReader, *, marker: bool = False
    ) -> object:
        """Resolve one control against the typed basis and accepted local changes."""
        element = unwrap(owner)
        if self.model.pending or self.model.edited:
            if (field := self.model.read(owner, key)) is not None:
                if field.value is None:
                    return reader.read_field(element, key, cleared=True)
                if isinstance(field.value, MarkerValue) and not marker:
                    return field.value.encode()
                return field.value
        if not self.enabled or self._objects.raw_exposed:
            return reader.read_field(element, key)
        fact = self._controls.read(element, getattr(owner, "__spec_id__", ""), key)
        if not isinstance(fact, (Initial, InitialParameter)) or not self._objects.attached(element):
            return reader.read_field(element, key)
        if isinstance(fact, InitialParameter):
            if isinstance(fact.value, (MarkerValue, NumericInput)) and not marker:
                # A string-valued OM field exposes the original spelling. Only
                # the typed marker participates in a transform or measurement.
                return reader.read_field(element, key)
            return fact.value
        slot = binding_for(owner, key)
        assert slot is not None
        inputs = self.model.inputs
        if inputs.get(owner, slot) is not fact:
            inputs.import_control(owner, slot, fact, self._undo)
        return self.model.scene.source_value(owner, slot, fact, state=self.model.state)

    def is_explicit(self, owner: CDXMLElement, key: str, reader: FieldReader) -> bool:
        if self.model.pending or self.model.edited:
            self.require_field(owner, key, presence=True)
            if (present := self.model.present(owner, key)) is not None:
                return present
        if not self._objects.raw_exposed and self.enabled:
            fact = self._controls.read(unwrap(owner), getattr(owner, "__spec_id__", ""), key)
            if isinstance(fact, (Initial, InitialParameter)) and self._objects.attached(
                unwrap(owner)
            ):
                return fact.explicit
        return reader.is_explicit(unwrap(owner), key)

    def project_parts(
        self, slot: Binding, assignments: tuple[tuple[CDXMLElement, CoordinateValue], ...]
    ) -> None:
        if not assignments:
            return
        undo = self._objects.__cdxml_transaction__
        if undo is None or not self.enabled:
            raise RuntimeError("a component target needs an active projection batch")
        owners = tuple(owner for owner, _ in assignments)
        for owner in owners:
            self._objects.require_current(owner, "projected component")
            if binding_for(owner, slot.property_id) is not slot:
                raise ValueError(f"invalid {slot.name} for {type(owner).__name__}")
        if len(set(owners)) != len(owners):
            raise ValueError("a component cannot assign a part twice")
        self.resolve(ControlRead(owners))
        with self.model.published():
            self.model.project_parts(slot, assignments, undo)
        self._local_change()

    def project_motions(self, batch: MotionBatch) -> None:
        """Only a component inside this gesture can supply final typed controls."""
        undo = self._objects.__cdxml_transaction__
        if undo is None or not self.enabled or not self.projection.logical_inputs:
            raise RuntimeError("a component motion needs an active projection batch")
        commands, targets = batch.commands, batch.controls
        slots: set[tuple[CDXMLElement, Binding]] = set()
        owners: dict[CDXMLElement, None] = {}
        pens: set[CDXMLElement] = set()
        for command in commands:
            for item in command.targets:
                self._objects.require_current(item, "gesture target")
                owners[item] = None
            for pen in command.pen_targets:
                self._objects.require_current(pen.owner, "stroke target")
                if pen.owner in pens:
                    raise ValueError("a gesture cannot assign a stroke twice")
                pens.add(pen.owner)
            command.check(Selection(command.targets, Layout()))
        if len(commands) == 1 and not (targets or batch.followers or batch.parameters):
            self.edit(commands[0])
            return
        for target in targets:
            owner, slot = target.owner, target.slot
            self._objects.require_current(owner, "projected component")
            if (owner, slot) in slots or binding_for(owner, slot.property_id) is not slot:
                raise ValueError("a motion must own each component control exactly once")
            if isinstance(owner, Node) and not (
                (slot is POSITION and type(target.value) is Point2D)
                or (slot is XYZ and type(target.value) is Point3D and XYZ.explicit(owner))
            ):
                raise ValueError("a moving vertex requires a typed planar or spatial position")
            slots.add((owner, slot))
            owners[owner] = None
        for follower in batch.followers:
            for participant in follower.owners:
                self._objects.require_current(participant, "gesture follower")
                owners[participant] = None
        for param in batch.parameters:
            self._objects.require_current(param.owner, "gesture parameter")
            owners[param.owner] = None
        self.resolve(ControlRead((*owners, *pens)))
        with self.model.published():
            self.model.project_motions(batch, undo)
        self._local_change()

    def project_labels(self, target: GeometryModel) -> None:
        """Validate all baseline controls, including those on other reaction sheets."""
        owners: dict[Text, None] = {}
        for change in target:
            owner = change.owner
            self._objects.require_current(owner, "projected caption")
            if (
                not isinstance(owner, Text)
                or not isinstance(node := owner.parent, Node)
                or not node.document.__cdxml_logical_label__(node)
                or change.slot not in (POSITION, BOX)
            ):
                raise ValueError("a delegated caption must own its baseline and frame")
            owners[owner] = None
        if owners:
            self._project(tuple(owners), target, ())

    def project_geometry(self, target: GeometryModel, writes: tuple[Binding, ...]) -> None:
        """Validate the complete sibling target before publishing any of its parts."""
        changes = tuple(target)
        if not changes:
            return
        owners = tuple(dict.fromkeys(change.owner for change in changes))
        # A sibling stack may also supply the sizes of those captions' runs.
        # Keep the same owner check on the captions and all their content.
        sized = (
            self.projection.logical_inputs
            and RUN_SIZE in writes
            and POSITION in writes
            and BOX in writes
            and all(isinstance(owner, (Text, TextRun)) for owner in owners)
        )
        parent = None
        for owner in owners:
            self._objects.require_current(owner, "projected component")
            container = owner.parent
            if sized and isinstance(owner, TextRun) and isinstance(container, Text):
                container = container.parent
            if parent is None:
                parent = container
            if parent is None or container is not parent:
                raise ValueError("a composite target needs a single parent")
        for change in changes:
            slot = change.slot
            if slot not in writes or binding_for(change.owner, slot.property_id) is not slot:
                raise ValueError(f"undeclared component target {slot.name}")
        if self._constructing:
            # A new subtree is already inside its enclosing membership solve.
            for change in changes:
                setattr(change.owner, change.slot.name, change.value)
            return
        self._project(owners, target, ())

    def project_controls(
        self,
        owners: tuple[CDXMLElement, ...],
        target: GeometryModel,
        parameters: tuple[Parameter, ...],
        *,
        parts: bool,
        followers: tuple[FollowerTarget, ...],
    ) -> None:
        self._project(
            owners, target, parameters, joint=parts or len(owners) > 1, followers=followers
        )

    def _project(
        self,
        owners: tuple[CDXMLElement, ...],
        target: GeometryModel,
        parameters: tuple[Parameter, ...],
        *,
        joint: bool = False,
        followers: tuple[FollowerTarget, ...] = (),
    ) -> None:
        """Publish one typed target without exposing partially solved handles."""
        undo = self._objects.__cdxml_transaction__
        if undo is None or not self.enabled:
            raise RuntimeError("a component target needs an active projection batch")
        if not followers and not parameters and next(iter(target), None) is None:
            return
        self.resolve(ControlRead(owners))
        with self.model.published():
            self.model.axes.before_edit(owners, undo)
            self.model.solver.project(target, parameters, undo, joint=joint, followers=followers)
        self._local_change()

    def companions(self, items: tuple[CDXMLElement, ...]) -> tuple[CDXMLElement, ...]:
        """Resolve authored motion links at submission, before the next structural edit."""
        if self._followers is None:
            if (undo := self._objects.__cdxml_transaction__) is not None:
                undo.callback(setattr, self, "_followers", None)
            self._followers = MotionFollowers(self._objects.__cdxml_marker_links__(Hint.FOLLOW))
        return self._followers.companions(items, self.model.drawing)

    def edit(self, operation: Operation) -> None:
        if (
            isinstance(operation, Control)
            and self.model.solver.native_metadata
            and (following := self.companions((operation.owner,)))
        ):
            operation = replace(operation, companions=following)
        if self._objects.raw_exposed:
            # An existing lxml handle must observe the same change, even when
            # the final index update fails. Both writes share one undo stack.
            plan = MutationPlan(self._objects, "live geometry edit")
            plan.dependent(lambda undo: self.model.apply(operation, undo))
            self._project_live(plan)
            plan.commit()
        else:
            self.model.append(operation)
            self.projection.invalidate()

    def _project_live(self, plan: MutationPlan) -> None:
        plan.derived_attributes(lambda _undo: self.projection.edits())

    def joining(
        self, plan: MutationPlan, parent: CDXMLElement, members: Iterable[CDXMLElement]
    ) -> None:
        if bind := self.model.membership.joining(parent, members):
            plan.dependent(bind)

    def retain_detached(
        self, plan: MutationPlan, owner: CDXMLElement, *, keep_children: bool = False
    ) -> None:
        """References to a detached object still expose its last typed coordinates."""
        if not self.model.edited:
            return
        leaving: Iterable[CDXMLElement]
        if keep_children:
            leaving = (owner,)
        elif self.model.poses.inherited:
            # A departing member may own unobserved controls under a translated
            # parent. Keep its last coordinates even for a later child lookup.
            leaving = (
                self._objects.wrap(node)
                for node in unwrap(owner).iter()
                if isinstance(node.tag, str)
            )
        else:
            leaving = self._objects.wrapped_subtree(unwrap(owner))
        members = tuple(leaving)
        plan.attributes(edit for item in members for edit in self.projection.edits(item))

        def release(undo: ExitStack) -> None:
            # The departing controls are now materialized. A later edit in the
            # same transaction must not ask a former follower for its lost parent.
            # Release in reverse order so undo restores the output field order.
            for member in members:
                for _, key, _ in reversed(tuple(self.model.scene.entries(member))):
                    if isinstance(key, str):
                        self._links.hints.materializing(member, key, undo)
                    self.model.scene.release(member, key, undo)
                if isinstance(member, Scope):
                    self.model.poses.expand(member, undo)
                self.model.inputs.discard(member, undo)
                self.model.state.discard(member, undo)

        plan.dependent(release)

    def reconnect(self, plan: MutationPlan, sources: Iterable[CDXMLElement]) -> None:
        if self.model.edited:
            plan.dependent(self.model.membership.reconnect(sources))

    def reference_id(
        self, element: etree.Element, name: str, reader: FieldReader
    ) -> int | tuple[int, ...] | None:
        """Projected numeric IDs must match typed links, including a cleared row."""
        key = Bond.crossing_bonds.property_id
        if field_id(Bond.__spec_id__, name) == key:
            if field := self._projected_reference(self._objects.wrap(element), key):
                return self._objects.reference_ids(self._links.hints.targets(field)) or None
        return reader.raw_reference_id(element, name)

    def _projected_reference(self, item: CDXMLElement, key: str) -> Parameter | None:
        if not isinstance(item, Bond) or key != Bond.crossing_bonds.property_id:
            return None
        self.require_field(item, key)
        if self.model.scene.get(item, key) is None:
            return None
        field = self.model.read(item, key)
        assert isinstance(field, Parameter)
        return field

    def replacing_reference(
        self, plan: MutationPlan, item: CDXMLElement, key: str
    ) -> AttributeEdit | None:
        """Give an explicit indexed edit the latest projected row and its ownership."""
        if not (field := self._projected_reference(item, key)):
            return None
        current = self.projection.attribute(Placement(field, Source.TRANSFORM))

        def release(undo: ExitStack) -> None:
            self._links.hints.materializing(item, key, undo)
            self.model.scene.release(item, key, undo)
            self.model.state.discard(item, undo)

        plan.dependent(release)
        return current

    def renaming_references(
        self, target: CDXMLElement, old_id: int, new_id: int
    ) -> tuple[list[ObjectReference], Callable[[ExitStack], None] | None]:
        return self._links.hints.renaming(target, old_id, new_id)

    def preserve_links(self, plan: MutationPlan, targets: Iterable[etree.Element]) -> None:
        """Keep external dependents readable when a document ID stops resolving."""
        if not self.model.edited:
            return
        leaving = set(targets)
        links = {
            (ref.source, ref.property_id)
            for element in leaving
            if self._objects.document_id_for(element) is not None
            for ref in self._objects.__cdxml_references_to__(self._objects.wrap(element))
            if unwrap(ref.source) not in leaving
        }
        if links:
            # A deliberately dangling reference must keep its last numeric ID,
            # even after the referenced wrapper is detached or renamed.
            plan.attributes(
                edit
                for item, key in links
                if (edit := self.replacing_reference(plan, item, key)) is not None
            )
            self.reconnect(plan, {item for item, _ in links})

    def reparent(
        self, plan: MutationPlan, members: Iterable[etree.Element], removed: Group | None = None
    ) -> None:
        members = tuple(members)
        plan.dependent(partial(self._controls.frames.reparent, members))
        if removed is not None:
            for marker in promoted_axes(removed, self.model.drawing):
                assert isinstance(marker.owner, Annotation)
                self.materialize_marker(plan, marker.owner)
                plan.attributes([self.projection.attribute(Placement(marker, Source.TRANSFORM))])
        if self.model.edited or self.model.poses.has_frames:
            moved = (obj for node in members for obj in self._objects.wrapped_subtree(node))
            plan.dependent(self.model.membership.reparent(moved, removed))

    def controls(self, plan: MutationPlan, edit: GeometryEdit) -> None:
        """Manual mode writes only the gesture's explicit controls."""
        view = self.model.drawing
        plan.attributes(
            self.projection.attribute(Placement(change, Source.TRANSFORM))
            for change in (*edit.controls, *edit.strokes, *moved_axes(edit, view))
        )
        members = self._frame_members((), carried=edit.transforms)
        for frame in inferred_frames(members, view):
            plan.derived_attributes(partial(self._manual_frame, edit, frame))

    def _manual_frame(
        self, edit: GeometryEdit, frame: InferredFrame, _undo: ExitStack
    ) -> Iterator[AttributeEdit]:
        # Manual mode has written the selected coordinates directly to the tree.
        for marker in frame.changes(Layout(), edit):
            yield self.projection.attribute(Placement(marker, Source.TRANSFORM))

    def require_markers(self, owner: CDXMLElement | None) -> None:
        """Resolve new metadata rows only when their collection is observed."""
        if (
            self.model.pending
            and not self.model.reading
            and self.model.solver.native_metadata
            and (query := self.model.schedule.marker_read(owner)) is not None
        ):
            self.resolve(query)

    def _require_marker(self, row: Annotation, *, activating: bool = False) -> None:
        if not self.model.pending or not self.model.solver.native_metadata:
            return
        parent = row.parent
        if not activating and row.keyword in (Hint.ZOOM, Hint.TURN):
            if parent is not None:
                self.require_markers(parent)
            return
        if not isinstance(parent, Host) or (not activating and row.keyword != Hint.AXES):
            return
        self._require_axes(parent, changing=activating)

    def _require_axes(self, parent: Host, *, changing: bool) -> None:
        if isinstance(group := parent.parent, Group):
            # A sibling can move the group's inferred pivot without moving this host.
            with self.model.published():
                inferred = axes(group) is None
            if inferred:
                self.resolve(ControlRead((group,)))
                return
        if (
            not isinstance(parent, Scope)
            or not self.model.schedule.stable_axes(parent)
            or (
                changing
                and isinstance(parent, Group)
                and self._controls.frames.carries(unwrap(parent))
            )
        ):
            self.resolve(ControlRead((parent,)))

    def materialize_marker(
        self, plan: MutationPlan, row: Annotation, *, activating: bool = False
    ) -> None:
        """A direct edit or retirement must supersede any deferred frame content."""
        key = Annotation.content.property_id
        if self.model.pending:
            self._require_marker(row, activating=activating or row.keyword == Hint.AXES)
        if self.model.scene.get(row, key) is None:
            return
        plan.attributes(self.projection.edits(row))

        def release(undo: ExitStack) -> None:
            self.model.scene.release(row, key, undo)
            self.model.state.discard(row, undo)

        plan.dependent(release)

    def require_field(self, item: CDXMLElement, key: str, *, presence: bool = False) -> None:
        # Identity, relationships and non-spatial inputs are independent of
        # placements. A field traversal must not render a pending selection.
        if isinstance(item, Bond) and key == Bond.crossing_bonds.property_id:
            if not self.model.reading and (self.model.pending or self._links):
                self.resolve(
                    self.model.crossing_read(
                        item, self._links.incident, self._links.hints.peers(item)
                    )
                )
            return
        if not self.model.pending:
            return
        if isinstance(item, Annotation) and key == Annotation.content.property_id:
            self._require_marker(item)
            return
        if key in PEN_FIELDS and isinstance(item, (Bond, Graphic, Arrow)):
            if self.model.schedule.scales_strokes(item):
                self.resolve(ControlRead((item,)))
            return
        if (slot := binding_for(item, key)) is None:
            return
        if controls_for(item).writer(slot) is Writer.ASSIGNMENT:
            # The logical input index already contains the latest assignment,
            # including a clear. No queued motion can supersede it.
            return
        if isinstance(item, CDXMLRoot) and slot is BOX and presence:
            # Only the actual edges of an authored crop depend on the drawing.
            return
        self.resolve(ControlRead((item,), slot))

    def _check_read_failure(self) -> None:
        if self._failed_read is not None:
            raise MutationError(
                f"cannot commit after a failed layout read: {self._failed_read}"
            ) from self._failed_read

    def resolve(self, owner: Query | MutationRead = None) -> None:
        self._check_read_failure()
        if self.model.reading or (not self.model.pending and not self._links):
            return
        try:
            with self._links.reading(owner):
                if self.model.pending and (
                    owner is None
                    or isinstance(owner, MutationRead)
                    or self.model.schedule.waiting(owner)
                ):
                    try:
                        self.model.resolve(owner, transaction=self._objects.__cdxml_transaction__)
                    finally:
                        self.projection.invalidate()
        except BaseException as exc:
            # A caller can catch an implicit read failure inside a transaction.
            # Its earlier flushes still belong to this failed unit of work.
            if self._objects.transaction is not None and self.model.solver.native_metadata:
                self._failed_read = exc
            raise

    def clear_cache(self) -> None:
        self.model.evict()
        self.projection.invalidate()

    def output(self, tree: etree.ElementTree) -> ProjectedTree | None:
        self.resolve()
        return self.projection.project(tree)

    def attributes(self, item: CDXMLElement) -> dict[str, str]:
        if self.model.pending and controls_for(item).fixed_attributes:
            return self.projection.attributes(item, pending=self.model.schedule.assignments(item))
        if isinstance(item, Bond):
            self.require_field(item, Bond.crossing_bonds.property_id)
        if isinstance(item, Annotation):
            self._require_marker(item)
        self.resolve(ControlRead((item,)))
        return self.projection.attributes(item)

    def configure(self, enabled: bool) -> None:
        """Only the owning batch can change how its individual fields are placed."""
        if self._objects.transaction is not None:
            if enabled != self.enabled:
                raise MutationError("cannot change auto_layout inside a layout batch")
            return
        if not enabled:
            self.synchronize()
            self.reset()
        self.enabled = enabled

    def synchronize(self, *, reindexing: bool = False) -> None:
        """Hand off to writable XML and announce the loss of session references."""
        if self._objects.transaction is not None:
            raise MutationError("cannot expose writable XML or reindex inside a layout batch")
        if self._syncing or self._objects.raw_exposed:
            return
        self.resolve()
        displaced = self.model.poses.has_frames or bool(self.model.origins)
        if self.model.edited:
            self._syncing = True
            try:
                plan = MutationPlan(self._objects, "synchronize geometry")
                plan.attributes(self.projection.edits())
                plan.commit()
                self.projection.discard()
            finally:
                self._syncing = False
        self._links.clear()
        self.model.clear()
        # Reindex publishes its own revision once the new identities are ready.
        if displaced and not reindexing:
            self.model.advance()

    def stage(self, plan: MutationPlan, solve: Reflow | None) -> None:
        """Membership and indexed writes require the old and new tree in one transaction."""
        if solve is None:
            return

        # The solver publishes the new page or explicitly evicts the affected
        # plans. Retain that decision when committing the XML and source index.
        if (
            solve.update is not None
            and solve.update.effect in (Effect.METRICS, Effect.RUN_SIZE)
            and not self._objects.raw_exposed
        ):
            # Neither a run's characters nor its metrics change the tree,
            # links or inheritance eligibility. The solver replaced its ink.
            plan.after_change(self._local_change)
        elif not solve.geometry_affected or solve.update is not None:
            plan.after_change(lambda touched: self.changed(touched, measured=True))
        if not solve.geometry_affected:
            return
        frames: tuple[InferredFrame, ...] = ()
        if solve.participants and self.model.solver.native_metadata and self._controls.frames:
            # Adding or retiring a member can shift the enclosing group's center.
            # No descendant group was transported by this structural edit.
            members = self._frame_members(solve.participants, carried=())
            frames = inferred_frames(members, self.model.drawing)
        plan.dependent(lambda undo: self.model.solver.reflow(solve, undo, frames=frames))
        if self._objects.raw_exposed:
            self._project_live(plan)
