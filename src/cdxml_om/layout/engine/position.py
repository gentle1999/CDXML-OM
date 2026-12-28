"""Check a position assignment against the same measured anchor used by readers."""

from __future__ import annotations

from math import copysign

from cdxml_om.core.errors import MutationError
from cdxml_om.geometry.operations import Composition, GeometryEdit, Selection, Transform
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.primitives import Vec

# Ink extrema are measured to 0.01 pt. One old edge and one new edge
# can each contribute half a unit of rounding to their difference.
_QUANTUM = 0.01
_EPSILON = 1e-9


def residual(edit: GeometryEdit, candidate: GeometrySource) -> Vec | None:
    if edit.goal is None:
        return None
    actual = Selection(edit.goal.items, candidate).pivot()
    if actual is not None:
        error = edit.goal.target - actual
        largest = max(abs(error.x), abs(error.y))
        tolerance = _QUANTUM / 2 + _EPSILON
        if largest <= tolerance:
            return None
        if largest <= _QUANTUM + _EPSILON:
            # An axis already inside tolerance may sit right beside the next
            # rounding boundary. Preserve it when correcting the other axis.
            return Vec(
                error.x if abs(error.x) > tolerance else 0,
                error.y if abs(error.y) > tolerance else 0,
            )
    raise MutationError("position conflicts with fixed geometry constraints")


def _step(error: float) -> float:
    # A full tick of residual places both extrema on rounding ties. Moving a
    # whole tick flips the parity of both ties and can overshoot by a tick in
    # the opposite direction. Half a tick takes both edges off the boundary.
    if abs(error) >= _QUANTUM - _EPSILON:
        return copysign(_QUANTUM / 2, error)
    return error


def compensate(
    edit: GeometryEdit, before: GeometrySource, error: Vec, *, inherited: bool
) -> GeometryEdit:
    """Correct a rounded extremum once, always starting from the original inputs."""
    assert edit.goal is not None
    move = edit.goal.move
    correction = Transform(move.origin, move.destination + Vec(_step(error.x), _step(error.y)))
    if inherited:
        result = GeometryEdit(before.coords)
        result.transforms[edit.goal.items[0]] = correction
    else:
        selected = Selection(edit.goal.items, before)
        result = Composition(
            selected,
            edit.goal.companions,
            include_external_vertices=edit.goal.include_external_vertices,
        ).transform(correction)
    result.goal = edit.goal
    return result
