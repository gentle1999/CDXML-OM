"""Authoritative controls, hierarchy and constraints. No placed page is retained here."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Set
from contextlib import ExitStack

from cdxml_om._generated.models import Node
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.revisions import RevisionMap
from cdxml_om.geometry.coordinates import Binding, ComponentCoordinate, Role
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION, CoordinateValue
from cdxml_om.geometry.coordinates.inputs import Basis, Initial
from cdxml_om.geometry.coordinates.state import (
    ComponentState,
    Field,
    Parameter,
    Placement,
    ProjectedInput,
    Source,
)
from cdxml_om.geometry.operations import GeometryEdit, Transform
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import INHERITANCE
from cdxml_om.geometry.operations.controls.dependencies import MotionKind
from cdxml_om.geometry.operations.local import LocalControl, offset, reference_scope
from cdxml_om.geometry.operations.poses import Pose
from cdxml_om.geometry.page.measure import Container
from cdxml_om.geometry.visibility import Scope, containers, enclosing

from ..plan import Layout, Projector
from .constraints import FrameBounds, Relative, Suspended
from .inheritance import InheritanceIndex
from .rules import Bindings, DerivedRule, InputRule, Key, Rebind, Rule, rebind


class Scene(Bindings):
    """Local values and their output order survive disposal of any solution."""

    def __init__(self, basis: Basis | None = None) -> None:
        super().__init__(basis)
        self._rules = RevisionMap[CDXMLElement, dict[Key, Rule]]()
        self.restrictions = InheritanceIndex()
        self._followers: dict[CDXMLElement, set[tuple[CDXMLElement, Key]]] = {}

    def __bool__(self) -> bool:
        return bool(self._rules or self.poses.inherited)

    def changes(
        self,
    ) -> Callable[[], Iterator[tuple[CDXMLElement, str | None, Callable[[ExitStack], None]]]]:
        """A sparse inverse for typed controls touched by one preview.

        The inverse retains original control rules and axes only. Cached output
        coordinates are never fed back to a subsequent logical edit.
        """
        rows = self._rules.changes()
        poses = self.poses.changes()

        def changes() -> Iterator[tuple[CDXMLElement, str | None, Callable[[ExitStack], None]]]:
            prior: dict[Scope, tuple[Transform, bool]] = {}
            for scope, transform, inherited, restore in poses():
                prior[scope] = transform, inherited
                yield scope, None, restore
            for owner, _, old in rows():
                previous: dict[Key, Rule] = old or {}
                current = self._rules.get(owner, {})
                for key in dict.fromkeys((*previous, *current)):
                    rule = previous.get(key)
                    if rule != current.get(key):
                        name = key if isinstance(key, str) else key.property_id
                        basis = None
                        if rule is None and not isinstance(key, str):
                            frame = reference_scope(owner, key)
                            if frame is not None and (source := self.inputs.get(owner, key)):
                                if source.explicit and source.value is not None:
                                    basis = self.poses.source_basis(frame, prior)
                        yield owner, name, self._restore_rule(owner, key, rule, basis)

        return changes

    def _restore_rule(
        self, owner: CDXMLElement, key: Key, original: Rule | None, basis: Transform | None
    ) -> Callable[[ExitStack], None]:
        def restore(undo: ExitStack) -> None:
            if original is not None:
                self.publish(owner, key, original, undo)
                return
            if basis is not None and not isinstance(key, str):
                scope = reference_scope(owner, key)
                if scope is not None and self.poses.source_basis(scope) != basis:
                    # The source belonged to an earlier parent. Restore its local
                    # input without undoing a surviving gesture on that parent.
                    source = self.inputs.get(owner, key)
                    assert source is not None
                    local = LocalControl.bind(owner, key, source.value, basis)
                    rule = InputRule(local, Source.TRANSFORM, True, (scope,))
                    self.publish(owner, key, rule, undo)
                    return
            self.release(owner, key, undo)

        return restore

    def pin(self) -> Callable[[Scene, Rebind], None]:
        """Capture the current control rules without measuring or visiting their owners."""
        rows = self._rules.pin()
        frames = self.origins.pin()
        poses = self.poses.pin()

        def restore(other: Scene, match: Rebind) -> None:
            for original, frame in frames().items():
                current = match(original)
                assert isinstance(current, Container)
                other.origins[current] = frame
            for source, row in rows().items():
                target = match(source)
                # Some constraints use a delta from the authored value. Activate
                # that value while this branch is still in its source axes.
                for key, rule in row.items():
                    if isinstance(rule.control, Suspended) and not isinstance(key, str):
                        key.input(target)
                other._rules[target] = {
                    key: rebind(rule, target, match) for key, rule in row.items()
                }
            poses(other.poses, match)

        return restore

    def clear(self) -> None:
        self.inputs.clear()
        self.poses.clear()
        self._rules.clear()
        self.restrictions.clear()
        self._followers.clear()
        self.origins.clear()

    def discard(self, owner: CDXMLElement, undo: ExitStack) -> None:
        """Retire only the departing component's bindings and local axes."""
        self.inputs.discard(owner, undo)
        self.poses.discard(owner, undo)
        if row := self._rules.get(owner):
            for key in reversed(tuple(row)):
                self.release(owner, key, undo)
        if isinstance(owner, Container) and owner in self.origins:
            undo.callback(self.origins.__setitem__, owner, self.origins.pop(owner))

    def get(self, owner: CDXMLElement, key: Key) -> Rule | None:
        row = self._rules.get(owner)
        return row.get(key) if row else None

    def frame_margins(self, owner: CDXMLElement) -> BoundingBox | None:
        """Read four signed edge offsets without remeasuring the underlying ink."""
        rule = self.get(owner, BOX)
        if rule is None or not isinstance(rule.control, Relative):
            return None
        margins = offset(BoundingBox(0, 0, 0, 0), rule.control.delta)
        assert isinstance(margins, BoundingBox)
        return margins

    def entries(self, item: CDXMLElement | None = None) -> Iterator[tuple[CDXMLElement, Key, Rule]]:
        for owner in self._rules if item is None else (item,):
            if row := self._rules.get(owner):
                for key, rule in row.items():
                    yield owner, key, rule

    def control_axes(self, owner: CDXMLElement, key: Key) -> Transform | None:
        """Dependencies of a local projection that can change without a rule write."""
        rule = self.get(owner, key)
        if isinstance(rule, DerivedRule) and isinstance(owner, Scope):
            return self.poses.world(owner)
        if not rule or not isinstance(rule.control, LocalControl) or not rule.drivers:
            return None
        parent = rule.drivers[0]
        assert isinstance(parent, Scope)
        return self.poses.world(parent)

    def can_inherit(self, scope: Scope, kind: MotionKind = MotionKind.DRAG) -> bool:
        return self.poses.can_inherit(scope) and self.restrictions.permits(scope, kind)

    def source_value(
        self,
        owner: CDXMLElement,
        slot: Binding,
        initial: Initial,
        *,
        state: ComponentState | None = None,
        pending: dict[Scope, Pose] | None = None,
    ) -> CoordinateValue | None:
        """Resolve one untouched authored control without expanding any siblings."""
        if not initial.explicit or not (self.poses.inherited or pending):
            return initial.value
        policy = INHERITANCE.get(type(owner))
        if policy is None or slot not in policy.slots:
            return initial.value
        transform = self.poses.source_map(reference_scope(owner, slot), pending)
        if transform.identity:
            return initial.value
        # A provisional transform never publishes into the live projection cache.
        row = state.projections.get(owner) if state is not None else None
        if row and (last := row.get(slot)):
            if last.initial is initial and last.transform == transform:
                return last.value
        value = LocalControl(initial.value).project(owner, slot, transform)
        if state is not None:
            state.project(owner, slot, ProjectedInput(initial, transform, value))
        return value

    def projected(
        self,
        pending: dict[Scope, Pose],
        *,
        anchors: dict[Node, Initial | LocalControl] | None = None,
    ) -> Projector:
        """Use the same local inputs and transform order for trial and published ink."""

        def project(
            view: GeometrySource, owner: CDXMLElement, slot: Binding, current: CoordinateValue
        ) -> CoordinateValue | None:
            if not any(parent in pending for parent in containers(owner)):
                return current
            if anchors and slot is POSITION and isinstance(owner, Node):
                if anchor := anchors.get(owner):
                    if isinstance(anchor, Initial):
                        return self.source_value(owner, slot, anchor, pending=pending)
                    basis = self.poses.world(reference_scope(owner, slot), pending)
                    return anchor.project(owner, slot, basis)
            if rule := self.get(owner, slot):
                if isinstance(rule.control, LocalControl) and rule.present:
                    basis = self.poses.world(reference_scope(owner, slot), pending)
                    return rule.control.project(owner, slot, basis)
                if isinstance(owner, Scope) and isinstance(rule, DerivedRule):
                    if isinstance(rule.control, Relative):
                        return rule.control.project(owner, slot, view)
                    if isinstance(rule.control, FrameBounds) and isinstance(owner, Container):
                        return self.frame_bounds(owner, rule.control, view, pending)
                return current
            # Live XML bypasses the input cache and already has its last projection.
            initial = self.inputs.get(owner, slot) or Initial(current, slot.explicit(owner))
            return self.source_value(owner, slot, initial, pending=pending)

        return project

    def trial(self, pending: dict[Scope, Pose]) -> Projector:
        """Keep exceptional arithmetic errors inside the edit's rollback boundary."""
        projection = self.projected(pending)
        verify = {
            scope
            for scope, pose in pending.items()
            if self.poses.scales.needs_check(scope, pose.local)
        }
        if verify:
            view = Layout(projection)
            for owner in self.subtrees(verify):
                if isinstance(owner, Scope):
                    self.poses.world(owner, pending)
                if policy := INHERITANCE.get(type(owner)):
                    for slot in policy.slots:
                        if slot.explicit(owner):
                            view.coords.value(owner, slot)
        return projection

    @staticmethod
    def subtrees(scopes: Set[Scope]) -> Iterator[CDXMLElement]:
        for scope in scopes:
            parent = enclosing(scope)
            if parent is not None and any(outer in scopes for outer in containers(parent)):
                continue
            stack: list[CDXMLElement] = [scope]
            while stack:
                current = stack.pop()
                yield current
                stack.extend(reversed(current.children))

    def inherited(
        self,
        item: CDXMLElement | None = None,
        *,
        scopes: set[Scope] | None = None,
        state: ComponentState | None = None,
    ) -> Iterator[Placement]:
        """Expand only for export or when replacing the source's coordinate frame."""
        if not self.poses.inherited:
            return
        if item is not None:
            if not any(o in self.poses.inherited for o in containers(item)):
                return
            owners: Iterable[CDXMLElement] = (item,)
        else:
            owners = self.subtrees(self.poses.inherited if scopes is None else scopes)
        for owner in owners:
            if policy := INHERITANCE.get(type(owner)):
                for slot in policy.slots:
                    if self.get(owner, slot) is not None or reference_scope(owner, slot) is None:
                        continue
                    if state is not None and (initial := self.inputs.get(owner, slot)):
                        if not initial.explicit:
                            continue
                        value = self.source_value(owner, slot, initial, state=state)
                    elif slot.explicit(owner):
                        # The input adapter imports the authored value on the first read.
                        value = slot.input(owner)
                    else:
                        continue
                    yield Placement(ComponentCoordinate(owner, slot, value), Source.TRANSFORM)

    def expand(self, scopes: set[Scope], view: GeometrySource, undo: ExitStack) -> None:
        """Preserve the current geometry when a structural edit replaces its axes."""
        if not scopes:
            return
        for placement in self.inherited(scopes=scopes):
            rule = self.bind(placement.field, placement.source, view)
            self.publish(*rule, undo)
        for scope in scopes:
            self.poses.expand(scope, undo)

    def followers(
        self, drivers: Iterable[CDXMLElement], motions: set[Scope]
    ) -> Iterator[tuple[CDXMLElement, Key, Rule]]:
        """A dependency can change while the output stays pinned to its old place."""
        seen: set[tuple[CDXMLElement, Key]] = set()
        for driver in drivers:
            for entry in self._followers.get(driver, ()):
                if entry not in seen:
                    owner, key = entry
                    rule = self._rules[owner][key]
                    if isinstance(rule, DerivedRule) or driver in motions:
                        seen.add(entry)
                        yield owner, key, rule

    def _unlink(self, owner: CDXMLElement, key: Key, rule: Rule) -> None:
        for driver in rule.drivers:
            # Cancellation can leave only some of the driver's edges in
            # place. The inverse must also work on that partial index.
            if (entries := self._followers.get(driver)) is None:
                continue
            entries.discard((owner, key))
            if not entries:
                del self._followers[driver]

    def _put(self, owner: CDXMLElement, key: Key, rule: Rule | None) -> None:
        row = self._rules.writable(owner, lambda fields: fields.copy())
        self.restrictions.replace(owner, key, rule)
        current = row.get(key)
        if current is not None and (rule is None or current.drivers != rule.drivers):
            self._unlink(owner, key, current)
        if rule is None:
            row.pop(key, None)
        else:
            row[key] = rule
            # Reattach even when an interrupted unlink left the earlier
            # rule installed. Set insertion is idempotent for intact edges.
            for driver in rule.drivers:
                self._followers.setdefault(driver, set()).add((owner, key))

    def prepare(self, edit: GeometryEdit, before: GeometrySource) -> dict[Scope, Pose]:
        """Project unchanged local points from the proposed hierarchy in a single step.

        Non-rigid placements, dimensions and upright labels keep their component
        rules. A member edited directly has no matching motion on its parent.
        """
        changes = self.poses.prepare(edit, before)
        if not changes or not self.poses:
            return changes
        maps: dict[Scope, Transform] = {}
        for field in tuple(edit.controls.changes()):
            if field.role not in (
                Role.ANCHOR,
                Role.AXIS,
                Role.ENDPOINT,
                Role.CORNER,
                Role.CURVE,
                Role.HANDLES,
                Role.BASELINE,
            ):
                continue
            owner, slot = field.owner, field.slot
            if (owner, slot) in edit.fixed:
                continue
            scope = reference_scope(owner, slot)
            if scope is None or scope not in edit.transforms:
                continue
            if edit.transforms.get(owner) != edit.transforms[scope]:
                continue
            if rule := self.get(owner, slot):
                if not isinstance(rule.control, LocalControl):
                    continue
                control = rule.control
            elif (
                self.poses.inherited
                and (policy := INHERITANCE.get(type(owner)))
                and slot in policy.slots
                and (initial := self.inputs.get(owner, slot))
                and initial.explicit
                and self.poses.source_map(scope) == self.poses.world(scope)
            ):
                # This control still lives in the imported axes. A turn of
                # a nested group must project it just once, like a bound control.
                control = LocalControl(initial.value)
            else:
                continue
            if control.value is None:
                continue
            if scope not in maps:
                maps[scope] = self.poses.world(scope, changes)
            projected = control.project(owner, slot, maps[scope])
            if projected != field.value:
                edit.controls.propose(ComponentCoordinate(owner, slot, projected, edit.controls))
        return changes

    def bind(
        self,
        field: Field,
        source: Source,
        view: GeometrySource,
        changes: dict[Scope, Pose] | None = None,
    ) -> tuple[CDXMLElement, Key, Rule]:
        owner = field.owner
        key = field.property_id if isinstance(field, Parameter) else field.slot
        previous = self.get(owner, key)
        return owner, key, self.bind_rule(field, source, view, previous, changes)

    def publish(self, owner: CDXMLElement, key: Key, rule: Rule, undo: ExitStack) -> None:
        if owner not in self._rules:
            undo.callback(self._rules.pop, owner, None)
            self._rules[owner] = {}
        previous = self._rules[owner].get(key)
        if previous != rule:
            undo.callback(self._put, owner, key, previous)
            self._put(owner, key, rule)

    def release(self, owner: CDXMLElement, key: Key, undo: ExitStack) -> None:
        """A materialized field is now authoritative in the retained component."""
        if previous := self.get(owner, key):
            undo.callback(self._put, owner, key, previous)
            self._put(owner, key, None)
            if not self._rules[owner]:
                undo.callback(self._rules.__setitem__, owner, self._rules.pop(owner))
