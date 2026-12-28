"""Immutable coordinate values and unit-independent geometry primitives."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Point2D:
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class Point3D:
    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class BoundingBox:
    left: float
    top: float
    right: float
    bottom: float


def quarter_turn(x: float, y: float, degrees: float) -> tuple[float, float] | None:
    """Exchange axes exactly for right-angle rotations, in any coordinate unit."""
    if degrees % 90:
        return None
    turn = degrees % 360
    if turn == 90:
        return -y, x
    if turn == 180:
        return -x, -y
    if turn == 270:
        return y, -x
    return x, y


__all__ = ["BoundingBox", "Point2D", "Point3D"]
