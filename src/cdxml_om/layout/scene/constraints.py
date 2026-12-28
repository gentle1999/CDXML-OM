"""Build relative constraints from the owning component's dependency declaration."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import Binding, CoordinateValue
from cdxml_om.geometry.coordinates.inputs import Initial
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.local import (
    Correction,
    LocalControl,
    ProjectionCorrection,
    difference,
    offset,
)
from cdxml_om.geometry.operations.transform import Transform

from ..plan import INCOMPLETE


@dataclass(frozen=True, slots=True)
class Relative:
    """A baseline displacement, frame margins, or a directed handle convention."""

    delta: Correction | None
    drivers: tuple[CDXMLElement, ...]

    @classmethod
    def bind(
        cls, owner: CDXMLElement, slot: Binding, value: Point2D | BoundingBox, view: GeometrySource
    ) -> Relative | None:
        try:
            basis = controls_for(owner).basis(slot, view)
        except INCOMPLETE:
            # A low-level reference edit can intentionally leave an endpoint
            # dangling. The caller will suspend this relationship until repair.
            return None
        return cls(difference(value, basis.value), basis.drivers) if basis else None

    def project(
        self, owner: CDXMLElement, slot: Binding, view: GeometrySource
    ) -> Point2D | BoundingBox:
        reference = controls_for(owner).basis(slot, view)
        if reference is None:
            raise ValueError(f"{type(owner).__name__} lost its {slot.name} reference")
        result = offset(reference.value, self.delta)
        assert isinstance(result, (Point2D, BoundingBox))
        return result


@dataclass(frozen=True, slots=True)
class Absent:
    """The result of removing a previously saved optional placement."""


@dataclass(frozen=True, slots=True)
class FrameBounds:
    """Project the authored rectangle and any current overflow from its contents."""

    fit_ink: bool = False


@dataclass(frozen=True, slots=True)
class Suspended:
    """Displacement from an imported control while its normal reference is unavailable.

    An intentionally dangling link still needs to render at the last agreed
    position. Store an offset in the original axes and retain no dangling object.
    Repair can bind to the component reference again.
    """

    delta: Correction | None
    rounding: ProjectionCorrection | None
    rectangle: bool

    @staticmethod
    def _base(initial: Initial | None, rectangle: bool) -> Point2D | BoundingBox:
        if initial and isinstance(initial.value, (Point2D, BoundingBox)):
            return initial.value
        return BoundingBox(0, 0, 0, 0) if rectangle else Point2D(0, 0)

    @classmethod
    def bind(
        cls,
        owner: CDXMLElement,
        slot: Binding,
        value: Point2D | BoundingBox,
        initial: Initial | None,
        pose: Transform,
    ) -> Suspended:
        rectangle = isinstance(value, BoundingBox)
        base = cls._base(initial, rectangle)
        local = LocalControl.bind(owner, slot, value, pose, base)
        assert local.value is not None
        return cls(difference(local.value, base), local.rounding, rectangle)

    def project(
        self, owner: CDXMLElement, slot: Binding, initial: Initial | None, pose: Transform
    ) -> CoordinateValue | None:
        value = offset(self._base(initial, self.rectangle), self.delta)
        return LocalControl(value, self.rounding).project(owner, slot, pose)
