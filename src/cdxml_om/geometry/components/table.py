"""Project page cells and reconcile their shared borders in parent space."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from cdxml_om._generated.enums import LineType, Side
from cdxml_om._generated.models import Page, Table
from cdxml_om.core.geometry import BoundingBox

from ..coordinates.bindings import BORDER_SIDE
from ..paths import Line
from ..primitives import Vec, bounds, corners, expand, union
from ..style import DrawingStyle


@dataclass(frozen=True, slots=True)
class _Rule:
    width: float
    color: str
    style: LineType = LineType.SOLID
    alpha: float | None = None


def _borders(style: DrawingStyle, page: Page, default: _Rule) -> dict[Side, _Rule]:
    rules: dict[Side, _Rule] = {}
    for border in page.borders:
        with style.reading(border):
            side = style.coords.get(border, BORDER_SIDE)
            if side is None or side == Side.UNDEFINED:
                style.issue(border, "unknown table border side")
                continue
            kind = border.line_type or default.style
            if kind == LineType.WAVY:
                style.issue(border, "wavy table borders are unsupported")
                continue
            width = border.line_width
            if width is None:
                width = (
                    style.bold_width
                    if kind in (LineType.BOLD, LineType.DASHED_BOLD)
                    else default.width
                )
            color = default.color if border.color is None else style.color(border, border.color)
            rules[side] = _Rule(width, color, kind, border.alpha)
    return rules


@dataclass(frozen=True, slots=True)
class Cell:
    page: Page
    origin: Vec
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class TableDrawing:
    edges: tuple[tuple[Line, _Rule], ...]
    frame: BoundingBox
    cells: tuple[Cell, ...]


def table_geometry(
    table: Table, style: DrawingStyle, visit: Callable[[Page], None] | None = None
) -> TableDrawing | None:
    """Visit nested pages in document order, before their shared border strokes."""
    cells: list[Cell] = []
    default = _Rule(table.line_width or style.line_width, style.color(table, table.color))
    edges: dict[tuple[Vec, Vec], _Rule] = {}
    overrides: dict[tuple[Vec, Vec], _Rule] = {}
    extent: list[BoundingBox] = []
    for page in table.pages:
        with style.reading(page):
            placement = style.coords.cell(page)
            if not placement:
                style.issue(page, "table cell has no bounds in parent")
                continue
            # Independent rotations can leave coincident sides a few ulps apart.
            # Reconcile in page space before choosing which border style wins.
            box = bounds(point.cleaned() for point in corners(placement))
            a, c = corners(box)
            w, h = c.x - a.x, c.y - a.y
            if min(w, h) <= 0:
                style.issue(page, "table cell has empty bounds")
                continue
            cells.append(Cell(page, a, w, h))
            if visit:
                visit(page)
            extent.append(box)
            b, d = Vec(c.x, a.y), Vec(a.x, c.y)
            borders = _borders(style, page, default)
            sides = {Side.TOP: (a, b), Side.LEFT: (a, d), Side.RIGHT: (b, c), Side.BOTTOM: (d, c)}
            for side, edge in sides.items():
                edges[edge] = default
                if side in borders:
                    overrides[edge] = borders[side]
    if not extent:
        style.issue(table, "table has no positioned cells")
        return None
    # Shared sides are drawn once. A saved border on either cell wins over the default.
    edges.update(overrides)
    visible = tuple((Line(a, b), rule) for (a, b), rule in edges.items() if rule.width > 0)
    extent.extend(expand(bounds((edge.start, edge.end)), rule.width / 2) for edge, rule in visible)
    return TableDrawing(visible, union(extent), tuple(cells))
