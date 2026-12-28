"""Reversible conversion of component controls between authored and sheet axes."""

from __future__ import annotations

from dataclasses import dataclass
from math import copysign, fsum, isfinite

from cdxml_om._generated.models import EmbeddedObject
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

from .._registry import controls_for
from ..coordinates.bindings import (
    ANGLE,
    BOX,
    OFFSET,
    ROTATION_UNITS_PER_DEGREE,
    Binding,
    CoordinateValue,
)
from ..coordinates.model import finite
from ..primitives import Vec
from ..visibility import Scope
from .poses import Poses
from .transform import Transform, midpoint, point2


def reference_scope(owner: CDXMLElement, slot: Binding) -> Scope | None:
    return controls_for(owner).axes(slot)


def axes(poses: Poses, owner: CDXMLElement, slot: Binding) -> Transform:
    return poses.world(reference_scope(owner, slot))


def _map(
    owner: CDXMLElement, slot: Binding, value: CoordinateValue | None, pose: Transform
) -> CoordinateValue | None:
    if pose.identity or value is None:
        return value
    if isinstance(value, Point2D) and slot is OFFSET:
        return point2(pose.vector(Vec.of(value)).cleaned())
    if isinstance(value, BoundingBox) and slot is BOX and isinstance(owner, EmbeddedObject):
        center = midpoint(value)
        return Transform(center, pose.apply(center), factor=pose.factor).pair(value)
    if isinstance(value, (Point2D, Point3D, BoundingBox)):
        return controls_for(owner).map_control(slot, value, pose)
    if isinstance(value, tuple):
        if value and isinstance(value[0], Point3D):
            return tuple(pose.spatial(p) for p in value if isinstance(p, Point3D))
        return tuple(pose.point(p) for p in value if isinstance(p, Point2D))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return (
            value + pose.degrees * ROTATION_UNITS_PER_DEGREE
            if slot is ANGLE
            else value * pose.factor
        )
    return value


def _components(value: CoordinateValue | None) -> tuple[float, ...]:
    if isinstance(value, (Point2D, Point3D)):
        return value.x, value.y
    if isinstance(value, BoundingBox):
        return value.left, value.top, value.right, value.bottom
    if isinstance(value, tuple):
        return tuple(axis for p in value for axis in (p.x, p.y))
    if isinstance(value, (float, int)):
        return (value,)
    return ()


# Keep the low part only when cancellation would lose precision. A new projection
# must round to exactly the same float even on a page far from the origin.
@dataclass(frozen=True, slots=True)
class Correction:
    delta: tuple[float, ...]
    low: tuple[float, ...]
    negative_zeros: tuple[int, ...]


def _zero_signs(values: tuple[float, ...]) -> tuple[int, ...]:
    return tuple(i for i, v in enumerate(values) if v == 0 and copysign(1.0, v) < 0)


def difference(value: CoordinateValue, base: CoordinateValue) -> Correction | None:
    a, b = _components(value), _components(base)
    signs = _zero_signs(a)
    if value == base and signs == _zero_signs(b):
        return None
    delta = tuple(x - y for x, y in zip(a, b, strict=True))
    low: tuple[float, ...] = ()
    if any(y + d != x for x, y, d in zip(a, b, delta, strict=True)):
        low = tuple(fsum((x, -y, -d)) for x, y, d in zip(a, b, delta, strict=True))
    return Correction(delta, low, signs)


def offset(base: CoordinateValue, adjustment: Correction | None) -> CoordinateValue:
    if adjustment is None:
        return base
    values = _components(base)

    def add(i: int, v: float) -> float:
        d = adjustment.delta[i]
        result = fsum((v, d, adjustment.low[i])) if adjustment.low else v + d
        if result == 0:
            return -0.0 if i in adjustment.negative_zeros else 0.0
        return result

    changed = iter(add(i, v) for i, v in enumerate(values))
    if isinstance(base, Point2D):
        return Point2D(next(changed), next(changed))
    if isinstance(base, Point3D):
        return Point3D(next(changed), next(changed), base.z)
    if isinstance(base, BoundingBox):
        return BoundingBox(next(changed), next(changed), next(changed), next(changed))
    if isinstance(base, tuple):
        if base and isinstance(base[0], Point3D):
            return tuple(
                Point3D(next(changed), next(changed), p.z) for p in base if isinstance(p, Point3D)
            )
        return tuple(Point2D(next(changed), next(changed)) for _ in base)
    return next(changed)


@dataclass(frozen=True, slots=True)
class ProjectionCorrection:
    """Restore the exact input float only in the axes that caused its roundoff."""

    axes: Transform
    adjustment: Correction


@dataclass(frozen=True, slots=True)
class LocalControl:
    """One local control. Ordinary inherited gestures keep the same authored value."""

    value: CoordinateValue | None
    rounding: ProjectionCorrection | None = None

    @property
    def bounded(self) -> bool:
        """Use the same headroom for explicit controls and lazy file inputs."""
        return all(isfinite(axis * axis) for axis in _components(self.value))

    @classmethod
    def bind(
        cls,
        owner: CDXMLElement,
        slot: Binding,
        value: CoordinateValue | None,
        pose: Transform,
        previous: CoordinateValue | None = None,
    ) -> LocalControl:
        if value is None or pose.identity:
            return cls(value)

        def corrected(local: CoordinateValue, projected: CoordinateValue) -> LocalControl:
            error = difference(value, projected)
            return cls(local, ProjectionCorrection(pose, error) if error else None)

        if previous is not None:
            projected = _map(owner, slot, previous, pose)
            if projected is not None and projected == value:
                return corrected(previous, projected)
        local = _map(owner, slot, value, pose.inverse())
        check = _map(owner, slot, local, pose)
        if not finite(local) or not finite(check):
            raise MutationError(f"{slot.name} exceeds the finite coordinate range")
        if check is None or local is None:
            return cls(local)
        return corrected(local, check)

    def project(
        self, owner: CDXMLElement, slot: Binding, pose: Transform
    ) -> CoordinateValue | None:
        result = _map(owner, slot, self.value, pose)
        if self.rounding and result is not None and self.rounding.axes == pose:
            result = offset(result, self.rounding.adjustment)
        if not finite(result):
            raise MutationError(f"{slot.name} exceeds the finite coordinate range")
        return result
