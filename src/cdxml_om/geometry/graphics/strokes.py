"""Centerlines, decorations and pen extents for directed strokes and curves."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om.core.geometry import BoundingBox

from ..paths import Line, Path
from .heads import Head


@dataclass(frozen=True, slots=True)
class Stroke:
    shape: Line | Path
    heads: tuple[Head, ...] = ()
    rounded: bool = False
    under_head: bool = False


@dataclass(frozen=True, slots=True)
class Drawing:
    strokes: tuple[Stroke, ...]
    width: float
    frame: BoundingBox
    dash: float | None = None
    filled: bool = False
    equilibrium: bool = False
    outline: BoundingBox | None = None
    rounded: bool = False
    endpoints: Line | None = None
