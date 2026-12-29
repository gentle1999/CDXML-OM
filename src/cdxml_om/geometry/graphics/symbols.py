"""Charge, electron and transition-state symbols with directed handles."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om._generated.enums import SymbolType
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, bounds, expand, grid_units

from ..paths import Line


@dataclass(frozen=True, slots=True)
class Circle:
    center: Vec
    radius: float
    filled: bool = True


@dataclass(frozen=True, slots=True)
class Symbol:
    lines: tuple[Line, ...]
    circles: tuple[Circle, ...]
    width: float
    frame: BoundingBox


def _dagger(origin: Vec, axis: Vec, double: bool, width: float) -> Symbol:
    # The first point is the center of the symbol, not an end of the stem.
    direction = axis.unit()
    stem = axis * 0.4 + direction * (width / 2)
    bar = (axis * 0.2 + direction * (width / 2)).right()
    strokes = [Line(origin - stem, origin + stem)]
    points = [origin - stem, origin + stem]
    for fraction in (-0.2, 0.2) if double else (-0.2,):
        center = origin + axis * fraction
        strokes.append(Line(center - bar, center + bar))
        points.extend((center - bar, center + bar))
    return Symbol(tuple(strokes), (), width * 0.8, expand(bounds(points), width / 2))


def symbol_geometry(kind: SymbolType | None, a: Vec, b: Vec, width: float) -> Symbol | None:
    dots: tuple[Circle, ...] = ()
    strokes: list[Line] = []
    axis = b - a
    if kind in (SymbolType.DAGGER, SymbolType.DOUBLE_DAGGER):
        return _dagger(a, axis, kind == SymbolType.DOUBLE_DAGGER, width)
    if kind in (SymbolType.ELECTRON, SymbolType.LONE_PAIR):
        points = (a, b) if kind == SymbolType.LONE_PAIR else (a,)
        # For a pair the two handles are the dot centers. The diameter
        # follows their separation, independently of the document pen.
        dot = axis.length * (2 if kind == SymbolType.LONE_PAIR else 1) / 9
        return Symbol(
            (),
            tuple(Circle(p, dot) for p in points),
            width * 0.8,
            expand(expand(bounds(points), dot), width / 2),
        )

    # A plain charge is centered at a. The length of the handle controls
    # its size even if the handle is diagonal (e.g. experiment B06).
    center = a
    radius = axis.length * 2 / 9 + width / 2
    extent = radius
    if kind in (SymbolType.RADICAL_CATION, SymbolType.RADICAL_ANION):
        dot = axis.length * 2 / 9
        dots = (Circle(a, dot),)
        center = b
        radius = extent = axis.length * 4 / 9 + width / 2
    elif kind in (SymbolType.CIRCLE_PLUS, SymbolType.CIRCLE_MINUS):
        # The circle follows twice the unpadded charge arm, rounded to a
        # twentieth of a point, plus half the symbol's own stroke width.
        extent = round(grid_units(axis.length * 4 / 9, 1 / 20)) / 20 + width * 0.4
        dots = (Circle(a, extent, filled=False),)
    elif kind not in (SymbolType.PLUS, SymbolType.MINUS):
        return None
    for arm in (Vec(radius, 0), Vec(0, radius)):
        strokes.append(Line(center - arm, center + arm))
        if kind in (SymbolType.MINUS, SymbolType.CIRCLE_MINUS, SymbolType.RADICAL_ANION):
            break
    if not dots:
        # Both arms have flat caps. Their reach already includes half a pen.
        height = radius if len(strokes) == 2 else width * 0.4
        corner = Vec(radius, height)
        return Symbol(tuple(strokes), (), width * 0.8, bounds((center - corner, center + corner)))
    return Symbol(
        tuple(strokes), dots, width * 0.8, expand(expand(bounds((a, center)), extent), width / 2)
    )
