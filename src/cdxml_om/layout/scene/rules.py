"""Disjoint input and output rules for the logical drawing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import ClassVar, Literal, TypeAlias, cast

from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.revisions import RevisionMap
from cdxml_om.geometry.coordinates import Binding, ComponentCoordinate
from cdxml_om.geometry.coordinates.bindings import BOX, CoordinateValue
from cdxml_om.geometry.coordinates.inputs import Basis, Inputs
from cdxml_om.geometry.coordinates.state import Control, Field, Parameter, Placement, Source
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.local import LocalControl, axes, reference_scope
from cdxml_om.geometry.operations.poses import Pose, Poses
from cdxml_om.geometry.page.measure import Container
from cdxml_om.geometry.visibility import Scope

from .bounds import ManualFrame
from .constraints import Absent, FrameBounds, Relative, Suspended

Key: TypeAlias = Binding | str


@dataclass(frozen=True, slots=True)
class InputRule:
    """An editable parameter or control in its declared axes."""

    control: LocalControl | Parameter
    source: Literal[Source.TRANSFORM, Source.AUTHORED]
    inherited_spelling: bool
    drivers: tuple[CDXMLElement, ...] = ()

    @property
    def present(self) -> bool:
        return self.control.value is not None


@dataclass(frozen=True, slots=True)
class DerivedRule:
    """A dependency, never a local control containing a measured output."""

    control: Relative | FrameBounds | Absent | Suspended
    inherited_spelling: bool
    drivers: tuple[CDXMLElement, ...] = ()
    source: ClassVar[Source] = Source.DERIVED

    @property
    def present(self) -> bool:
        return not isinstance(self.control, Absent)


Rule: TypeAlias = InputRule | DerivedRule
Rebind: TypeAlias = Callable[[CDXMLElement], CDXMLElement]


def rebind(rule: Rule, owner: CDXMLElement, match: Rebind) -> Rule:
    """Resolve references in a historical rule against its own document."""
    drivers = tuple(map(match, rule.drivers))
    if isinstance(rule, DerivedRule):
        derived = rule.control
        if isinstance(derived, Relative):
            derived = replace(derived, drivers=tuple(map(match, derived.drivers)))
        return replace(rule, control=derived, drivers=drivers)
    control = rule.control
    if isinstance(control, Parameter):
        value = control.value
        if isinstance(value, CDXMLElement):
            value = match(value)
        elif isinstance(value, (tuple, list)):
            items = cast(tuple[object, ...] | list[object], value)
            if any(isinstance(item, CDXMLElement) for item in items):
                value = tuple(match(v) if isinstance(v, CDXMLElement) else v for v in items)
        control = replace(control, owner=owner, value=value)
    return replace(rule, control=control, drivers=drivers)


class Bindings:
    """Bind and evaluate rules against the logical inputs, independently of any cache."""

    def __init__(self, basis: Basis | None = None) -> None:
        self.inputs = Inputs(basis)
        self.poses = Poses()
        self.origins = RevisionMap[Container, ManualFrame]()

    def frame_bounds(
        self,
        owner: Container,
        control: FrameBounds,
        view: GeometrySource,
        changes: dict[Scope, Pose] | None = None,
    ) -> BoundingBox:
        origin = self.origins[owner].measure(owner, self.poses, changes)
        if control.fit_ink:
            return origin.fit(view.measure_extent(owner)) or origin.saved
        return origin.saved

    def resolve(self, owner: CDXMLElement, key: Key, rule: Rule, view: GeometrySource) -> Placement:
        field: Field
        control = rule.control
        if isinstance(control, Parameter):
            field = control
        else:
            assert not isinstance(key, str)
            value: CoordinateValue | None
            if isinstance(control, LocalControl):
                value = control.project(owner, key, axes(self.poses, owner, key))
            elif isinstance(control, Relative):
                value = control.project(owner, key, view)
            elif isinstance(control, FrameBounds):
                assert isinstance(owner, Container)
                value = self.frame_bounds(owner, control, view)
            elif isinstance(control, Suspended):
                value = control.project(
                    owner, key, self.inputs.get(owner, key), axes(self.poses, owner, key)
                )
            else:
                value = None
            field = (
                Control(owner, key, value)
                if rule.source is Source.AUTHORED
                else ComponentCoordinate(owner, key, value, view.coords)
            )
        return Placement(field, rule.source, rule.inherited_spelling)

    def bind_rule(
        self,
        field: Field,
        source: Source,
        view: GeometrySource,
        previous: Rule | None,
        changes: dict[Scope, Pose] | None,
    ) -> Rule:
        inherited = source is not Source.AUTHORED and (
            previous is None or previous.inherited_spelling
        )
        if isinstance(field, Parameter):
            assert source is not Source.DERIVED
            return InputRule(field, source, inherited)
        owner, slot, value = field.owner, field.slot, field.value
        scope = reference_scope(owner, slot)
        drivers: tuple[CDXMLElement, ...] = (scope,) if scope else ()
        initial = self.inputs.get(owner, slot)
        if source is Source.DERIVED:
            if value is None:
                return DerivedRule(Absent(), inherited)
            if not isinstance(value, (Point2D, BoundingBox)):
                raise TypeError(f"{slot.name} has no placement constraint")
            # Once temporary overflow recedes, prefer the authored edges.
            # Reconstructing a large margin by subtracting two ink positions
            # again after each drag would make inverse moves drift.
            if slot is BOX and isinstance(owner, Container) and (manual := self.origins.get(owner)):
                origin = manual.measure(owner, self.poses, changes)
                if origin.saved == value:
                    return DerivedRule(FrameBounds(), inherited, drivers)
                # Overflow can change when an amended child returns to its
                # source axes. Only tight frames have a constant ink offset.
                if origin.fit(view.measure_extent(owner)) == value:
                    return DerivedRule(FrameBounds(fit_ink=True), inherited, (owner,))
            if relative := Relative.bind(owner, slot, value, view):
                return DerivedRule(relative, inherited, relative.drivers)
            if slot is BOX and isinstance(owner, Container) and owner in self.origins:
                frame = ManualFrame.reference(owner)
                return DerivedRule(FrameBounds(), inherited, (frame,) if frame else ())
            pose = self.poses.world(scope, changes)
            suspended = Suspended.bind(owner, slot, value, initial, pose)
            return DerivedRule(suspended, inherited, drivers)

        basis = initial.value if initial else None
        proposed = self.poses.world(scope, changes)
        if previous and isinstance(previous.control, LocalControl):
            control = previous.control
            basis = control.value
            if (
                changes
                and source is Source.TRANSFORM
                and control.rounding
                and control.project(owner, slot, proposed) == value
            ):
                # A parent motion preserves the exact authored float for a
                # later return to the original axes, including after expansion.
                return InputRule(control, source, inherited, drivers)
        local = LocalControl.bind(owner, slot, value, proposed, basis)
        return InputRule(local, source, inherited, drivers)
