"""Fit planar bond headings once, before materializing new or edited atom poses."""

from __future__ import annotations

from cmath import phase, rect
from dataclasses import replace
from math import cos, pi, radians, remainder, sin
from typing import TYPE_CHECKING

from ..chemistry import BondStyle

if TYPE_CHECKING:
    from ..importers.model import Depiction, ViewSelector


def center(points: tuple[complex, ...]) -> complex:
    xs = [p.real for p in points]
    ys = [p.imag for p in points]
    return complex(min(xs) + max(xs), min(ys) + max(ys)) / 2


def _zigzag(drawing: Depiction, angle: float | None) -> tuple[complex, ...] | None:
    """Apply the document's chain angle only to a single open saturated path."""
    n = len(drawing.atoms)
    if angle is None or n < 3 or len(drawing.bonds) != n - 1:
        return None
    neighbors: list[list[int]] = [[] for _ in range(n)]
    for bond in drawing.bonds:
        if bond.order != 1 or bond.style is not BondStyle.SOLID:
            return None
        neighbors[bond.begin].append(bond.end)
        neighbors[bond.end].append(bond.begin)
    ends = [i for i, row in enumerate(neighbors) if len(row) == 1]
    if len(ends) != 2 or any(len(row) > 2 for row in neighbors):
        return None
    dx, dy = sin(radians(angle / 2)), cos(radians(angle / 2))
    atom = ends[0]
    positions: dict[int, complex] = {}
    while atom not in positions:
        i = len(positions)
        positions[atom] = complex(i * dx, i % 2 * dy)
        for other in neighbors[atom]:
            if other not in positions:
                atom = other
                break
    if len(positions) != n:
        return None
    return tuple(positions[i] for i in range(n))


def _orient(
    source: tuple[complex, ...], points: tuple[complex, ...], drawing: Depiction
) -> complex:
    """Keep the nearest proper rotation favouring multiples of fifteen degrees."""
    direction = 0j
    grid = 0j
    for b in drawing.bonds:
        old = source[b.end] - source[b.begin]
        new = points[b.end] - points[b.begin]
        heading = new / abs(new)
        if old:
            direction += old / abs(old) * heading.conjugate()
        # All headings fifteen degrees apart coincide on the 24th harmonic.
        grid += heading**24
    angle = phase(direction) if abs(direction) > 1e-8 else 0.0
    if abs(grid) > 1e-8:
        angle -= remainder(angle + phase(grid) / 24, pi / 12)
    return rect(1.0, angle)


def fit(
    drawing: Depiction,
    angle: float | None,
    *,
    original: tuple[complex, ...] | None = None,
    mirror: bool = False,
    select_view: ViewSelector | None = None,
) -> Depiction:
    """Keep calibrated projections intact. Re-centre the box after a planar turn."""
    if any(a.depth is not None or a.stereo_center for a in drawing.atoms):
        return drawing
    if select_view and drawing.planar_acceptor is not None:
        # No stereo assignment means there is no camera to reconstruct.
        # Optimize only the roll of the existing planar donor directions.
        return select_view(iter((drawing,))) or drawing
    supplied = tuple(complex(*a.position) for a in drawing.atoms)
    path = _zigzag(drawing, angle)
    points = path or supplied
    if mirror:
        points = tuple(p.conjugate() for p in points)
    rotation = _orient(original or supplied, points, drawing)
    if path is None and not mirror and abs(rotation - 1) < 1e-12:
        return drawing
    trial = tuple(p * rotation for p in points)
    anchor = center(trial)
    atoms = tuple(
        replace(row, position=(p.real - anchor.real, p.imag - anchor.imag))
        for row, p in zip(drawing.atoms, trial, strict=True)
    )
    return replace(drawing, atoms=atoms)
